import hashlib,json,uuid,os,time,collections,mimetypes,secrets,io,logging,smtplib
from types import SimpleNamespace
from datetime import datetime,timedelta,timezone
from email.message import EmailMessage
from fastapi import FastAPI,Depends,HTTPException,BackgroundTasks,Response,UploadFile,File,Form,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse,JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy import update
import jwt
from . import config,dataset,typed,report
from .engines import ENGINES,DISCLAIMER,quick
from .engines.resource import derive_gempy_contacts,derive_loop_inputs
from .csv_import import parse_drillhole_csv, MAX_BYTES
from .db import Base,engine,get_db,SessionLocal
from .models import (User,Project,ProjectMember,Record,SyncConflict,Job,Attachment,Sample,Assay,QAWaiver,
                     RefreshSession,PasswordResetToken,AuditEvent,utcnow,DensityMeasurement,GeologicalStructure,
                     GeophysicalSurvey,ERTElectrode,ERTMeasurement)
from .schemas import *

logger=logging.getLogger("chimbasmart.security")
from .security import verify_password,hash_password,create_token,decode_token
_PROD=config.ENV=='prod'
app=FastAPI(title='ChimbaSmart API',version='0.5.0-rc3',description='Offline-first geological field data API',
    docs_url=None if _PROD else '/docs',redoc_url=None if _PROD else '/redoc',openapi_url=None if _PROD else '/openapi.json')
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=['GET','POST','PUT','PATCH','DELETE','OPTIONS'],
    allow_headers=['Authorization','Content-Type','X-Request-ID'],
)
bearer=HTTPBearer(auto_error=False)
if config.AUTO_CREATE_TABLES: Base.metadata.create_all(bind=engine)  # prod: tumia alembic
canon=lambda p: json.dumps(p,sort_keys=True,separators=(',',':'),ensure_ascii=False)
sha=lambda p: hashlib.sha256(canon(p).encode()).hexdigest()
def attachments_dir():
    return os.getenv('ATTACHMENTS_DIR',os.path.join(os.path.dirname(__file__),'..','data','attachments'))
def current_user(creds:HTTPAuthorizationCredentials|None=Depends(bearer),db:Session=Depends(get_db)):
    if not creds: raise HTTPException(401,'Ingia kwanza')
    try: claims=decode_token(creds.credentials); uid=claims['sub']
    except jwt.PyJWTError: raise HTTPException(401,'Kipindi kimeisha, ingia tena')
    except (KeyError,TypeError): raise HTTPException(401,'Kipindi kimeisha, ingia tena')
    u=db.get(User,uid)
    if not u: raise HTTPException(401,'Mtumiaji hajulikani')
    if claims.get('ver',0)!=u.auth_version:
        raise HTTPException(401,'Kipindi kimeisha, ingia tena')
    session_id=claims.get('sid')
    if session_id:
        session=db.get(RefreshSession,session_id)
        now=datetime.now(timezone.utc)
        if (not session or session.user_id!=u.id or utc_aware(session.revoked_at)
                or utc_aware(session.expires_at)<=now):
            raise HTTPException(401,'Kipindi kimeisha, ingia tena')
    return u
def need_member(db,user,pid,owner=False):
    p=db.get(Project,pid)
    if not p: raise HTTPException(404,'Mradi haupo')
    if user.role=='admin': return p
    m=db.get(ProjectMember,(pid,user.id))
    if not m or (owner and m.role!='owner'): raise HTTPException(403,'Huna ruhusa ya mradi huu')
    return p


def require_permission(db,user,pid,permission):
    p=need_member(db,user,pid)
    if user.role=='admin':
        return p
    m=db.get(ProjectMember,(pid,user.id))
    role=m.role if m else ''
    if permission not in config.PROJECT_ROLE_PERMISSIONS.get(role,set()):
        raise HTTPException(403,'Huna ruhusa ya hatua hii')
    return p


def require_qa_admin(db,user,pid):
    project=need_member(db,user,pid)
    if user.role=='admin':
        return project
    member=db.get(ProjectMember,(pid,user.id))
    if not member or member.role!='owner':
        raise HTTPException(403,'Mmiliki wa mradi au msimamizi tu ndiye anayeweza kusimamia waiver za QA/QC')
    return project


def redis_client():
    if not config.REDIS_URL:
        return None
    try:
        import redis
        return redis.Redis.from_url(config.REDIS_URL,decode_responses=True,socket_connect_timeout=2)
    except Exception:
        return None


def engine_worker_status():
    """Read capabilities advertised by the isolated scientific engine worker."""
    client = redis_client()
    if client is None:
        return None
    try:
        workers = []
        for key in client.scan_iter(match="chimbasmart:engine-worker:*"):
            raw = client.get(key)
            if raw:
                record = json.loads(raw)
                if record.get("status") == "online":
                    workers.append(record)
        return max(workers, key=lambda x: x.get("heartbeat", 0)) if workers else None
    except Exception:
        logger.exception("Engine worker heartbeat lookup failed")
        return None


def distributed_check_failure_limit(key,limit,window_s):
    """Check failed-login count without consuming an attempt on successful login."""
    client=redis_client()
    if client is None:
        if config.ENV=='prod': raise HTTPException(503,'Huduma ya usalama wa login haipatikani; jaribu tena baadaye.')
        return
    try:
        now=int(time.time()); bucket=f'rate:{key}:{now//window_s}'
        if int(client.get(bucket) or 0)>=limit:
            raise HTTPException(429,'Majaribio mengi. Subiri kisha jaribu tena.')
    except HTTPException:
        raise
    except Exception as exc:
        if config.ENV=='prod': raise HTTPException(503,'Huduma ya usalama wa login haipatikani; jaribu tena baadaye.') from exc


def distributed_record_failure(key,limit,window_s):
    client=redis_client()
    if client is None:
        if config.ENV=='prod': raise HTTPException(503,'Huduma ya usalama wa login haipatikani; jaribu tena baadaye.')
        return
    try:
        now=int(time.time()); bucket=f'rate:{key}:{now//window_s}'
        count=client.incr(bucket)
        if count==1: client.expire(bucket,window_s)
        if count>limit: raise HTTPException(429,'Majaribio mengi. Subiri kisha jaribu tena.')
    except HTTPException:
        raise
    except Exception as exc:
        if config.ENV=='prod': raise HTTPException(503,'Huduma ya usalama wa login haipatikani; jaribu tena baadaye.') from exc


def distributed_throttle(key,limit,window_s):
    """Redis-backed login limiter. Production fails closed if Redis is unavailable."""
    client=redis_client()
    if client is None:
        if config.ENV=='prod':
            raise HTTPException(503,'Huduma ya usalama wa login haipatikani; jaribu tena baadaye.')
        return
    try:
        now=int(time.time()); bucket=f'rate:{key}:{now//window_s}'
        count=client.incr(bucket)
        if count==1:
            client.expire(bucket,window_s)
        if count>limit:
            raise HTTPException(429,'Majaribio mengi. Subiri kisha jaribu tena.')
    except HTTPException:
        raise
    except Exception as exc:
        if config.ENV=='prod':
            raise HTTPException(503,'Huduma ya usalama wa login haipatikani; jaribu tena baadaye.') from exc


DUMMY_PASSWORD_HASH=hash_password('chimbasmart-timing-equaliser-not-a-real-password')
FAILS=collections.defaultdict(list)  # development pekee; production hutumia Redis ya lazima


def audit(db:Session, request:Request|None, action:str, *, actor_id:str|None=None, project_id:str|None=None,
          resource_type:str|None=None, resource_id:str|None=None, outcome:str='success', details:dict|None=None):
    db.add(AuditEvent(
        actor_id=actor_id, project_id=project_id, action=action, resource_type=resource_type,
        resource_id=resource_id, outcome=outcome,
        ip_address=request.client.host if request and request.client else None,
        request_id=request.headers.get('x-request-id') if request else None,
        details_json=canon(details) if details else None,
    ))


def utc_aware(value:datetime|None)->datetime|None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


STATIC_PATHS={'/','/index.html','/app.js','/field-workflows.js','/capacitor-bridge.js','/style.css','/manifest.json','/icon.svg','/sw.js','/icon-192.png','/icon-512.png','/icon-maskable-512.png'}
CSP=("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
     "connect-src 'self' https:; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
@app.middleware('http')
async def security_middleware(request:Request, call_next):
    request_id=request.headers.get('x-request-id') or str(uuid.uuid4())
    content_length=request.headers.get('content-length')
    if content_length:
        try:
            too_big=int(content_length)>config.MAX_REQUEST_BYTES
        except ValueError:
            return JSONResponse({'detail':'Content-Length si sahihi'},status_code=400,headers={'X-Request-ID':request_id})
        if too_big:
            return JSONResponse({'detail':'Request imezidi ukubwa unaoruhusiwa'},status_code=413,headers={'X-Request-ID':request_id})
    response=await call_next(request)
    path=request.url.path
    response.headers['X-Request-ID']=request_id
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='strict-origin-when-cross-origin'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Permissions-Policy']='geolocation=(self), camera=(self), microphone=(), payment=(), usb=()'
    # Static PWA shell may be revalidated (the service worker handles offline); API data is never cached.
    response.headers.setdefault('Cache-Control','no-cache' if request.method=='GET' and path in STATIC_PATHS else 'no-store')
    if not path.startswith(('/docs','/redoc','/openapi.json')):
        response.headers.setdefault('Content-Security-Policy',CSP)
    if _PROD and (request.url.scheme=='https' or request.headers.get('x-forwarded-proto')=='https'):
        response.headers.setdefault('Strict-Transport-Security','max-age=31536000; includeSubDomains')
    return response
def throttle(k,limit=None):
    now=time.time(); FAILS[k]=[t for t in FAILS[k] if now-t<config.LOGIN_WINDOW_S]
    if len(FAILS[k])>=(limit or config.LOGIN_MAX_FAILS): raise HTTPException(429,'Majaribio mengi. Subiri dakika 15.')
@app.get('/health')
def health(): return {'status':'ok','time_utc':datetime.now(timezone.utc).isoformat()}
@app.get('/ready')
def readiness(db:Session=Depends(get_db)):
    try:
        db.execute(__import__('sqlalchemy').text('SELECT 1'))
    except Exception:
        raise HTTPException(503,'Database haipatikani')
    checks={'database':'ok'}
    if _PROD:
        client=redis_client()
        try:
            if client is None or not client.ping(): raise RuntimeError('redis')
            checks['redis']='ok'
        except Exception:
            raise HTTPException(503,'Redis haipatikani')
        base=attachments_dir()
        try:
            os.makedirs(base,exist_ok=True)
            if not os.access(base,os.W_OK): raise OSError('read-only')
            checks['attachments']='ok'
        except OSError:
            raise HTTPException(503,'Hifadhi ya picha haiwezi kuandikwa')
    return {'status':'ready',**checks,'time_utc':datetime.now(timezone.utc).isoformat()}
@app.post('/auth/login',response_model=TokenOut)
def login(b:LoginIn,request:Request,db:Session=Depends(get_db)):
    username=b.username.lower()
    ip=request.client.host if request.client else 'unknown'
    user_key=f'user:{username}:ip:{ip}'
    ip_key=f'ip:{ip}'
    # Do not apply a username-only lockout: a remote attacker could deny service to
    # a victim account by submitting wrong passwords from unrelated IP addresses.
    limits=((user_key,config.LOGIN_MAX_FAILS),(ip_key,config.LOGIN_IP_MAX_FAILS))
    for key,limit in limits:
        if config.ENV=='prod': distributed_check_failure_limit(key,limit,config.LOGIN_WINDOW_S)
        else: throttle(key,limit)
    u=db.query(User).filter(User.username==username).first()
    # Always spend one bcrypt verification so response time does not reveal whether the account exists.
    password_ok=verify_password(b.password,u.password_hash if u else DUMMY_PASSWORD_HASH)
    if not u or not password_ok:
        for key,limit in limits:
            if config.ENV=='prod': distributed_record_failure(key,limit,config.LOGIN_WINDOW_S)
            else: FAILS[key].append(time.time())
        raise HTTPException(401,'Jina au nenosiri si sahihi')
    for key,_ in limits: FAILS.pop(key,None)
    raw_refresh=secrets.token_urlsafe(48)
    session=RefreshSession(
        id=str(uuid.uuid4()), user_id=u.id,
        token_hash=hashlib.sha256(raw_refresh.encode()).hexdigest(),
        expires_at=datetime.now(timezone.utc)+__import__('datetime').timedelta(days=config.REFRESH_TOKEN_DAYS),
    )
    db.add(session); audit(db,request,'auth.login',actor_id=u.id,outcome='success'); db.commit()
    return TokenOut(access_token=create_token(u.id,session.id,u.auth_version),refresh_token=raw_refresh)

@app.post('/auth/refresh',response_model=TokenOut)
def refresh(b:RefreshIn,request:Request,db:Session=Depends(get_db)):
    token_hash=hashlib.sha256(b.refresh_token.encode()).hexdigest()
    session=db.query(RefreshSession).filter_by(token_hash=token_hash).first()
    now=datetime.now(timezone.utc)
    if not session or utc_aware(session.revoked_at) or utc_aware(session.expires_at)<=now:
        audit(db,request,'auth.refresh',outcome='denied')
        db.commit()
        raise HTTPException(401,'Refresh token si halali')
    user=db.get(User,session.user_id)
    if not user:
        audit(db,request,'auth.refresh',outcome='denied')
        db.commit()
        raise HTTPException(401,'Refresh token si halali')
    raw_refresh=secrets.token_urlsafe(48)
    replacement=RefreshSession(
        id=str(uuid.uuid4()), user_id=session.user_id,
        token_hash=hashlib.sha256(raw_refresh.encode()).hexdigest(),
        expires_at=now+__import__('datetime').timedelta(days=config.REFRESH_TOKEN_DAYS),
    )
    session.revoked_at=now
    session.replaced_by=replacement.id
    db.add(replacement); audit(db,request,'auth.refresh',actor_id=session.user_id,outcome='success')
    db.commit()
    return TokenOut(access_token=create_token(user.id,replacement.id,user.auth_version),refresh_token=raw_refresh)

@app.post('/auth/logout')
def logout(b:LogoutIn,user:User=Depends(current_user),creds:HTTPAuthorizationCredentials|None=Depends(bearer),request:Request=None,db:Session=Depends(get_db)):
    now=datetime.now(timezone.utc)
    claims=decode_token(creds.credentials)
    session_id=claims.get('sid')
    if session_id:
        session=db.get(RefreshSession,session_id)
        if session and session.user_id==user.id and not utc_aware(session.revoked_at):
            session.revoked_at=now
    else:
        user.auth_version+=1
        for session in db.query(RefreshSession).filter_by(user_id=user.id,revoked_at=None).all():
            session.revoked_at=now
    if b.refresh_token:
        token_hash=hashlib.sha256(b.refresh_token.encode()).hexdigest()
        session=db.query(RefreshSession).filter_by(token_hash=token_hash,user_id=user.id).first()
        if session and not session.revoked_at:
            session.revoked_at=now
    audit(db,request,'auth.logout',actor_id=user.id,outcome='success')
    db.commit()
    return {'ok':True}


def send_password_reset_email(to_email:str,raw_token:str):
    host=os.getenv('SMTP_HOST','').strip()
    sender=os.getenv('SMTP_FROM','').strip()
    if not host or not sender:
        logger.error('Password reset email delivery is not configured')
        return
    port=int(os.getenv('SMTP_PORT','587'))
    username=os.getenv('SMTP_USERNAME','').strip()
    password=os.getenv('SMTP_PASSWORD','')
    use_tls=os.getenv('SMTP_USE_TLS','true').lower()=='true'
    message=EmailMessage()
    message['Subject']='ChimbaSmart — Urejeshaji wa nenosiri'
    message['From']=sender
    message['To']=to_email
    message.set_content(
        'Umeomba kubadilisha nenosiri la akaunti yako ya ChimbaSmart.\n\n'
        f'Token yako ya muda mmoja ni: {raw_token}\n\n'
        'Fungua ChimbaSmart, chagua Nimesahau nenosiri, kisha weka token hii na nenosiri jipya. '
        'Token itaisha baada ya dakika 30. Kama hukuomba mabadiliko haya, puuza ujumbe huu.'
    )
    with smtplib.SMTP(host,port,timeout=15) as smtp:
        if use_tls: smtp.starttls()
        if username: smtp.login(username,password)
        smtp.send_message(message)


@app.post('/auth/password-reset/request')
def password_reset_request(b:PasswordResetRequestIn,background:BackgroundTasks,request:Request,db:Session=Depends(get_db)):
    ip=request.client.host if request.client else 'unknown'
    distributed_throttle(f'password-reset-ip:{ip}',5,900)
    u=db.query(User).filter_by(username=b.username.lower()).first()
    smtp_ready=bool(os.getenv('SMTP_HOST','').strip() and os.getenv('SMTP_FROM','').strip())
    if u and u.email and smtp_ready:
        now=datetime.now(timezone.utc)
        for previous in db.query(PasswordResetToken).filter_by(user_id=u.id,used_at=None).all(): previous.used_at=now
        raw=secrets.token_urlsafe(48)
        row=PasswordResetToken(
            id=str(uuid.uuid4()),user_id=u.id,
            token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=now+timedelta(minutes=30),
        )
        db.add(row)
        audit(db,request,'auth.password_reset_requested',actor_id=u.id,outcome='queued')
        db.commit()
        background.add_task(send_password_reset_email,u.email,raw)
    else:
        audit(db,request,'auth.password_reset_requested',actor_id=u.id if u else None,
              outcome='delivery_unavailable' if u else 'not_found')
        db.commit()
    # Same response for unknown accounts, missing email and missing SMTP to prevent account enumeration.
    return {'ok':True,'detail':'Ikiwa akaunti ina barua pepe iliyothibitishwa na huduma ya barua pepe imewekwa, token itatumwa.'}

@app.post('/auth/password-reset/confirm')
def password_reset_confirm(b:PasswordResetConfirmIn,request:Request,db:Session=Depends(get_db)):
    token_hash=hashlib.sha256(b.token.encode()).hexdigest()
    row=db.query(PasswordResetToken).filter_by(token_hash=token_hash).first()
    now=datetime.now(timezone.utc)
    if not row or utc_aware(row.used_at) or utc_aware(row.expires_at)<=now:
        audit(db,request,'auth.password_reset_confirm',outcome='denied')
        db.commit()
        raise HTTPException(400,'Reset token si halali au imeisha muda')
    u=db.get(User,row.user_id)
    if not u:
        raise HTTPException(400,'Reset token si halali')
    u.password_hash=hash_password(b.password)
    u.auth_version+=1
    row.used_at=now
    for other in db.query(PasswordResetToken).filter(PasswordResetToken.user_id==u.id,PasswordResetToken.used_at==None).all(): other.used_at=now
    for session in db.query(RefreshSession).filter_by(user_id=u.id,revoked_at=None).all():
        session.revoked_at=now
    audit(db,request,'auth.password_reset_confirm',actor_id=u.id,outcome='success')
    db.commit()
    return {'ok':True}
@app.post('/admin/users',status_code=201)
def create_user(b:UserIn,admin:User=Depends(current_user),db:Session=Depends(get_db)):
    if admin.role!='admin': raise HTTPException(403,'Msimamizi tu')
    n=b.username.lower()
    if db.query(User).filter_by(username=n).first(): raise HTTPException(409,'Jina limeshatumika')
    if b.email and db.query(User).filter_by(email=b.email).first(): raise HTTPException(409,'Barua pepe tayari inatumika')
    u=User(id=str(uuid.uuid4()),username=n,password_hash=hash_password(b.password),role=b.role,email=b.email); db.add(u); db.commit(); return {'id':u.id,'username':n,'email':u.email}
@app.patch('/admin/users/{user_id}/email')
def update_user_email(user_id:str,b:UserEmailIn,admin:User=Depends(current_user),db:Session=Depends(get_db)):
    if admin.role!='admin': raise HTTPException(403,'Msimamizi tu')
    user=db.get(User,user_id)
    if not user: raise HTTPException(404,'Mtumiaji hajapatikana')
    existing=db.query(User).filter(User.email==b.email,User.id!=user_id).first()
    if existing: raise HTTPException(409,'Barua pepe tayari inatumika')
    user.email=b.email
    db.commit()
    return {'id':user.id,'username':user.username,'email':user.email}

@app.post('/projects',status_code=201)
def new_project(b:ProjectIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=Project(id=str(uuid.uuid4()),name=b.name,projected_crs=b.projected_crs,
              mine_site_name=b.mine_site_name,country=b.country,location_name=b.location_name,
              coordinate_units=b.coordinate_units,elevation_datum=b.elevation_datum,
              boundaries_json=canon(b.boundaries) if b.boundaries is not None else None,
              geological_metadata_json=canon(b.geological_metadata) if b.geological_metadata is not None else None,
              created_by=user.id)
    db.add(p); db.add(ProjectMember(project_id=p.id,user_id=user.id,role='owner')); db.commit()
    return {'id':p.id,'name':p.name,'projected_crs':p.projected_crs,'mine_site_name':p.mine_site_name,
            'country':p.country,'location_name':p.location_name,'coordinate_units':p.coordinate_units,
            'elevation_datum':p.elevation_datum,'boundaries':json.loads(p.boundaries_json) if p.boundaries_json else None,
            'geological_metadata':json.loads(p.geological_metadata_json) if p.geological_metadata_json else None}

@app.patch('/projects/{pid}/metadata')
def update_project_metadata(pid:str,b:ProjectMetadataPatch,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    project=require_permission(db,user,pid,'manage_project')
    before={
        'projected_crs':project.projected_crs,
        'coordinate_units':project.coordinate_units,
        'elevation_datum':project.elevation_datum,
    }
    values=b.model_dump(exclude_unset=True)
    if 'projected_crs' in values: project.projected_crs=values['projected_crs']
    if 'coordinate_units' in values: project.coordinate_units=values['coordinate_units']
    if 'elevation_datum' in values: project.elevation_datum=values['elevation_datum']
    audit(db,request,'project.metadata_updated',actor_id=user.id,project_id=pid,
          resource_type='project',resource_id=pid,details={'before':before,'after':values})
    db.commit()
    return {
        'id':project.id,'name':project.name,'projected_crs':project.projected_crs,
        'coordinate_units':project.coordinate_units,'elevation_datum':project.elevation_datum,
    }

@app.get('/projects')
def my_projects(user:User=Depends(current_user),db:Session=Depends(get_db)):
    q=db.query(Project) if user.role=='admin' else db.query(Project).join(ProjectMember,ProjectMember.project_id==Project.id).filter(ProjectMember.user_id==user.id)
    return [{'id':p.id,'name':p.name,'projected_crs':p.projected_crs,'mine_site_name':p.mine_site_name,
             'country':p.country,'location_name':p.location_name,'coordinate_units':p.coordinate_units,
             'elevation_datum':p.elevation_datum} for p in q.all()]
@app.post('/projects/{pid}/members',status_code=201)
def add_member(pid:str,b:MemberIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(db,user,pid,'manage_members')
    if b.role not in config.PROJECT_ROLES:
        raise HTTPException(400,'Nafasi ya mradi haijulikani')
    u=db.query(User).filter_by(username=b.username.lower()).first()
    if not u: raise HTTPException(404,'Mtumiaji hayupo')
    caller=db.get(ProjectMember,(pid,user.id))
    can_manage=user.role=='admin' or (caller is not None and caller.role in config.MANAGER_ROLES)
    existing=db.get(ProjectMember,(pid,u.id))
    # A project_manager may place people in working roles, but must not mint managers/owners or
    # demote/replace one (otherwise any manager could take over a project).
    if b.role in config.PRIVILEGED_PROJECT_ROLES and not can_manage:
        raise HTTPException(403,'Mmiliki au msimamizi tu ndiye anaweza kutoa nafasi ya usimamizi')
    if existing and existing.role in config.PRIVILEGED_PROJECT_ROLES and not can_manage:
        raise HTTPException(403,'Huwezi kubadilisha nafasi ya mwanachama mwenye cheo cha usimamizi')
    if existing and existing.role=='owner' and b.role!='owner':
        owners=db.query(ProjectMember).filter_by(project_id=pid,role='owner').count()
        if owners<=1: raise HTTPException(409,'Mradi lazima uwe na angalau mmiliki mmoja')
    db.merge(ProjectMember(project_id=pid,user_id=u.id,role=b.role))
    audit(db,request,'project.member_set',actor_id=user.id,project_id=pid,resource_type='user',resource_id=u.id,details={'role':b.role,'previous':existing.role if existing else None})
    db.commit(); return {'ok':True}
@app.post('/sync/push',response_model=PushResponse)
def push(body:PushRequest,user:User=Depends(current_user),db:Session=Depends(get_db)):
    for pid in {r.project_id for r in body.records}: require_permission(db,user,pid,'sync')
    acks=[]
    for it in sorted(body.records,key=lambda r:typed.PRIORITY.get(r.record_type,9)):
        h=sha(it.payload)
        old=db.query(Record).filter_by(project_id=it.project_id,record_uuid=it.record_uuid).first()
        if old:
            if old.content_hash==h: acks.append(PushAck(record_uuid=it.record_uuid,status='duplicate',server_version=old.server_version)); continue
            c=SyncConflict(project_id=it.project_id,record_uuid=it.record_uuid,device_id=it.device_id,incoming_json=canon(it.payload),existing_json=old.payload_json)
            db.add(c); db.flush(); acks.append(PushAck(record_uuid=it.record_uuid,status='conflict',server_version=old.server_version,conflict_id=c.id,detail='Maudhui tofauti na yaliyo kwenye seva')); continue
        err=typed.project(db,it)
        if err: acks.append(PushAck(record_uuid=it.record_uuid,status='invalid',detail=err[0],retry=err[1])); continue
        db.add(Record(project_id=it.project_id,record_uuid=it.record_uuid,record_type=it.record_type,payload_json=canon(it.payload),created_at_utc=it.created_at_utc,
            updated_at_utc=it.updated_at_utc,created_by=user.id,device_id=it.device_id,source_method=it.source_method,crs=it.crs,content_hash=h,client_hash=it.content_hash))
        db.flush(); acks.append(PushAck(record_uuid=it.record_uuid,status='accepted',server_version=1))
    db.commit(); return PushResponse(accepted=acks,server_time_utc=datetime.now(timezone.utc))
@app.get('/sync/pull',response_model=PullResponse)
def pull(project_id:str,cursor:int=0,limit:int=200,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if limit<1 or limit>500: raise HTTPException(400,'limit iwe 1..500')
    require_permission(db,user,project_id,'sync')
    rows=db.query(Record).filter(Record.project_id==project_id,Record.id>cursor).order_by(Record.id).limit(limit).all()
    return PullResponse(records=[{'record_uuid':r.record_uuid,'project_id':r.project_id,'record_type':r.record_type,'payload':json.loads(r.payload_json),
        'created_at_utc':r.created_at_utc.isoformat(),'updated_at_utc':r.updated_at_utc.isoformat(),'server_version':r.server_version,'crs':r.crs,
        'deleted_at_utc':r.deleted_at_utc.isoformat() if r.deleted_at_utc else None} for r in rows],
        next_cursor=rows[-1].id if rows else cursor)


@app.post('/projects/{pid}/geology/csv-import')
async def import_geological_csv(pid:str,request:Request,record_type:str=Form(...),file:UploadFile=File(...),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(db,user,pid,'sync')
    allowed={'density','structure','ert_survey','ert_electrode','ert_measurement'}
    if record_type not in allowed:
        raise HTTPException(400,'Aina ya CSV ya jiolojia si sahihi')
    raw=await file.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise HTTPException(413,'CSV imezidi 10 MB')
    parsed=parse_drillhole_csv(raw,record_type)
    if not parsed['ok']:
        raise HTTPException(422,detail={'message':'CSV ina makosa; hakuna rekodi iliyoingizwa.','row_count':parsed['row_count'],'errors':parsed['errors']})
    now=datetime.now(timezone.utc); imported=[]
    try:
        for payload in parsed['rows']:
            record_uuid=str(uuid.uuid4())
            item=SimpleNamespace(project_id=pid,record_uuid=record_uuid,record_type=record_type,payload=payload)
            problem=typed.project(db,item)
            if problem:
                raise ValueError(problem[0])
            db.add(Record(project_id=pid,record_uuid=record_uuid,record_type=record_type,payload_json=canon(payload),
                created_at_utc=now,updated_at_utc=now,created_by=user.id,device_id='csv-import',
                source_method='csv_import',crs=payload.get('crs','EPSG:4326'),content_hash=sha(payload),
                client_hash=None,server_version=1))
            imported.append(record_uuid)
        audit(db,request,'geology.csv_import',actor_id=user.id,project_id=pid,
              resource_type='geological_csv',resource_id=record_type,
              details={'record_type':record_type,'rows':len(imported),'filename':(file.filename or '')[:255]})
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,detail={'message':'Import imesitishwa; hakuna rekodi iliyohifadhiwa.','error':str(exc)[:500]}) from exc
    return {'ok':True,'record_type':record_type,'imported':len(imported),'record_uuids':imported}


@app.post('/projects/{pid}/drillholes/csv-import')
async def import_drillhole_csv(pid:str,request:Request,record_type:str=Form(...),file:UploadFile=File(...),user:User=Depends(current_user),db:Session=Depends(get_db)):
    """Validate and atomically import one drillhole CSV (collar, survey, assay or lithology)."""
    require_permission(db,user,pid,'sync')
    if record_type not in ('collar','survey','assay','lithology'):
        raise HTTPException(400,'Aina ya CSV lazima iwe collar, survey, assay au lithology')
    raw=await file.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise HTTPException(413,'CSV imezidi 10 MB')
    parsed=parse_drillhole_csv(raw,record_type)
    if not parsed['ok']:
        raise HTTPException(422,detail={'message':'CSV ina makosa; hakuna rekodi iliyoingizwa.','row_count':parsed['row_count'],'errors':parsed['errors']})
    now=datetime.now(timezone.utc); imported=[]
    try:
        for payload in parsed['rows']:
            record_uuid=str(uuid.uuid4())
            logical_type='collar' if record_type=='collar' else 'survey' if record_type=='survey' else 'interval'
            item=SimpleNamespace(project_id=pid,record_uuid=record_uuid,record_type=logical_type,payload=payload)
            problem=typed.project(db,item)
            if problem:
                raise ValueError(f"{payload.get('hole_id','?')}: {problem[0]}")
            db.add(Record(project_id=pid,record_uuid=record_uuid,record_type=logical_type,payload_json=canon(payload),
                created_at_utc=now,updated_at_utc=now,created_by=user.id,device_id='csv-import',source_method='csv_import',
                crs=payload.get('crs','EPSG:4326'),content_hash=sha(payload),client_hash=None,server_version=1))
            imported.append(record_uuid)
        audit(db,request,'drillhole.csv_import',actor_id=user.id,project_id=pid,resource_type='drillhole_csv',
              resource_id=record_type,details={'record_type':record_type,'rows':len(imported),'filename':(file.filename or '')[:255]})
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(422,detail={'message':'Import imesitishwa; hakuna rekodi iliyohifadhiwa. Hakiki CSV na utegemezi wa collar.', 'error':str(exc)[:500]}) from exc
    return {'ok':True,'record_type':record_type,'imported':len(imported),'record_uuids':imported,
            'detail':'CSV imeingizwa kwa transaction moja. Rekodi zimeongezwa kwenye historia ya mradi.'}

@app.get('/projects/{pid}/geology-data')
def geology_data(pid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    project=need_member(db,user,pid)
    ds=dataset.build(db,project)
    return {
        'project':ds['project_metadata'],
        'densities':ds['densities'],
        'structures':ds['structures'],
        'geophysical_surveys':ds['geophysical_surveys'],
        'ert_electrodes':ds['ert_electrodes'],
        'ert_measurements':ds['ert_measurements'],
        'input_hash':ds['input_hash'],
    }


@app.get('/projects/{pid}/samples')
def list_project_samples(pid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    project=require_permission(db,user,pid,'report')
    samples=db.query(Sample).filter_by(project_id=pid).order_by(Sample.sample_id).all()
    if not samples:
        return {'project_id':pid,'samples':[]}
    sample_ids={sample.sample_id for sample in samples}
    latest_assays={}
    for assay in db.query(Assay).filter(Assay.project_id==pid,Assay.sample_id.in_(sample_ids)).order_by(Assay.id):
        latest_assays[assay.sample_id]=assay
    attachments=collections.Counter(
        row.sample_id for row in db.query(Attachment).filter(
            Attachment.project_id==pid,Attachment.sample_id.in_(sample_ids)
        ).all()
    )
    records={
        row.record_uuid:row for row in db.query(Record).filter(
            Record.project_id==pid,Record.record_type=='sample',
            Record.record_uuid.in_([sample.record_uuid for sample in samples])
        ).all()
    }
    dataset_samples={
        sample['sample_id']:sample
        for sample in dataset.build(db,project)['samples']
    }
    result=[]
    for sample in samples:
        assay=latest_assays.get(sample.sample_id)
        record=records.get(sample.record_uuid)
        result.append({
            'sample_id':sample.sample_id,'record_uuid':sample.record_uuid,'sample_type':sample.sample_type,
            'lat':sample.lat,'lon':sample.lon,'elevation_m':sample.elevation_m,
            'gps_accuracy_m':sample.gps_accuracy_m,'lithology':sample.lithology,'description':sample.description,
            'latest_assay':{
                'value_num':assay.value_num,'unit':assay.unit,'lab_name':assay.lab_name,
                'certificate_ref':assay.certificate_ref,'method':assay.method,
                'detection_limit':assay.detection_limit,'below_detection':assay.below_detection,
                'qa_role':assay.qa_role or 'primary','batch_id':assay.batch_id,
            } if assay else None,
            'qa_status':dataset_samples.get(sample.sample_id,{}).get('qa_status','not_assessed'),
            'assay_status':dataset_samples.get(sample.sample_id,{}).get('assay_status','no_assay'),
            'grade':dataset_samples.get(sample.sample_id,{}).get('grade'),
            'grade_basis':dataset_samples.get(sample.sample_id,{}).get('grade_basis'),
            'attachment_count':attachments.get(sample.sample_id,0),
            'sync_status':'synced' if record else 'missing_sync_record',
            'server_version':record.server_version if record else None,
            'updated_at_utc':record.updated_at_utc.isoformat() if record else None,
            'deleted_at_utc':record.deleted_at_utc.isoformat() if record and record.deleted_at_utc else None,
        })
    return {'project_id':pid,'samples':result}


@app.post('/projects/{pid}/qa/waivers',status_code=201)
def create_qa_waiver(pid:str,b:QAWaiverIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_qa_admin(db,user,pid)
    waiver=QAWaiver(
        id=str(uuid.uuid4()),project_id=pid,batch_id=b.batch_id,reason=b.reason,
        created_by=user.id,created_by_username=user.username,created_at=utcnow(),
    )
    db.add(waiver)
    audit(db,request,'qa.waiver_created',actor_id=user.id,project_id=pid,resource_type='qa_waiver',
          resource_id=waiver.id,details={'batch_id':waiver.batch_id,'reason':waiver.reason})
    db.commit()
    return {
        'id':waiver.id,'project_id':pid,'batch_id':waiver.batch_id,'reason':waiver.reason,
        'created_by_username':waiver.created_by_username,'created_at':waiver.created_at,
        'revoked_at':None,
    }


@app.delete('/projects/{pid}/qa/waivers/{waiver_id}')
def revoke_qa_waiver(pid:str,waiver_id:str,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_qa_admin(db,user,pid)
    waiver=db.query(QAWaiver).filter_by(id=waiver_id,project_id=pid).first()
    if not waiver:
        raise HTTPException(404,'Waiver haipo')
    if waiver.revoked_at is not None:
        raise HTTPException(409,'Waiver tayari imebatilishwa')
    waiver.revoked_at=utcnow()
    waiver.revoked_by=user.id
    audit(db,request,'qa.waiver_revoked',actor_id=user.id,project_id=pid,resource_type='qa_waiver',
          resource_id=waiver.id,details={'batch_id':waiver.batch_id,'reason':waiver.reason})
    db.commit()
    return {'id':waiver.id,'revoked_at':waiver.revoked_at,'revoked_by_username':user.username}


@app.get('/projects/{pid}/analysis')
def analysis(pid:str,sample_type:str|None=None,user:User=Depends(current_user),db:Session=Depends(get_db)):
    ds=dataset.build(db,need_member(db,user,pid))
    allowed={'rock_chip','soil','stream_sediment','channel','surface'}
    if sample_type and sample_type not in allowed: raise HTTPException(400,'Aina ya sampuli haijulikani')
    tr,pl=quick(ds,sample_type)
    map_type=sample_type or tr.get('sample_type')
    rows=[x for x in ds['samples'] if not map_type or x.get('kind')==map_type]
    warnings=[DISCLAIMER,'Trend hutumia aina moja ya sampuli kwa wakati mmoja.','Mwelekeo wa 2D hutumia sampuli huru pekee; assay za downhole hazihamishwi hadi collar bila desurveying.']
    if not ds.get('qa_checks'): warnings.append('Hakuna QA/QC controls zilizowasilishwa; matokeo hayajathibitishwa kwa controls.')
    warnings.extend(ds.get('processing_warnings',[]))
    return {'samples':rows,'collars':ds['collars'],'trend':tr,'plane':pl,'crs':ds['crs'],'input_hash':ds['input_hash'],'qa_checks':ds.get('qa_checks',[]),'processing_counts':ds.get('processing_counts',{}),'selected_sample_type':map_type,'warnings':list(dict.fromkeys(warnings))}

@app.get('/projects/{pid}/report.pdf')
def pdf(pid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    ds=dataset.build(db,need_member(db,user,pid)); tr,pl=quick(ds)
    try:
        data,mt=report.to_pdf(report.build_html(user.username,ds['samples'],tr,pl,ds.get('qa_checks',[]),ds.get('input_hash'),report.drill_summary(ds)))
    except RuntimeError as exc:
        raise HTTPException(503,str(exc)) from exc
    if mt!='application/pdf': raise HTTPException(503,'PDF haipatikani; wasiliana na msimamizi.')
    return Response(data,media_type='application/pdf',headers={'Content-Disposition':'inline; filename=ripoti.pdf'})
@app.post('/attachments',status_code=201)
async def upload_attachment(project_id:str=Form(...),sample_id:str=Form(...),sample_record_uuid:str=Form(...),file:UploadFile=File(...),user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(db,user,project_id,'update')
    sid=sample_id.strip().upper()
    if not db.query(Sample).filter_by(project_id=project_id,sample_id=sid,record_uuid=sample_record_uuid).first():
        raise HTTPException(404,'Rekodi husika ya sampuli haijafika kwenye seva bado')
    allowed={'image/jpeg':'JPEG','image/png':'PNG','image/webp':'WEBP'}
    if file.content_type not in allowed: raise HTTPException(415,'Picha lazima iwe JPEG, PNG au WEBP')
    raw=await file.read(10*1024*1024+1)
    if not raw or len(raw)>10*1024*1024: raise HTTPException(413,'Picha isiwe zaidi ya MB 10')
    try:
        from PIL import Image,ImageOps
        Image.MAX_IMAGE_PIXELS=25_000_000
        with Image.open(io.BytesIO(raw)) as source:
            if source.format != allowed[file.content_type]: raise HTTPException(415,'Aina ya picha haifanani na maudhui ya faili')
            source.verify()
        with Image.open(io.BytesIO(raw)) as source:
            clean=ImageOps.exif_transpose(source)
            clean.thumbnail((4096,4096))
            if clean.mode not in ('RGB','RGBA'): clean=clean.convert('RGBA' if 'A' in clean.getbands() else 'RGB')
            fmt=allowed[file.content_type]
            if fmt=='JPEG' and clean.mode=='RGBA': clean=clean.convert('RGB')
            buf=io.BytesIO()
            opts={'quality':88,'optimize':True} if fmt=='JPEG' else {'optimize':True}
            clean.save(buf,format=fmt,**opts)
            data=buf.getvalue()
    except HTTPException: raise
    except ImportError as exc: raise HTTPException(503,'Image sanitizer haijasakinishwa; picha haijahifadhiwa.') from exc
    except Exception as exc: raise HTTPException(415,'Picha imeharibika au haiwezi kusafishwa.') from exc
    if not data or len(data)>10*1024*1024: raise HTTPException(413,'Picha iliyosafishwa imezidi MB 10')
    digest=hashlib.sha256(data).hexdigest()
    duplicate=db.query(Attachment).filter_by(project_id=project_id,sample_id=sid,sha256=digest).first()
    if duplicate:
        return {'id':duplicate.id,'sample_id':sid,'filename':duplicate.filename,'sha256':duplicate.sha256,'size_bytes':duplicate.size_bytes,'duplicate':True}
    ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[allowed[file.content_type]]
    storage_key=secrets.token_hex(24)+ext
    base=attachments_dir()
    os.makedirs(base,exist_ok=True)
    final_path=os.path.join(base,storage_key); tmp_path=final_path+'.tmp'
    with open(tmp_path,'wb') as out: out.write(data)
    os.replace(tmp_path,final_path)
    row=Attachment(project_id=project_id,sample_id=sid,sample_record_uuid=sample_record_uuid,storage_key=storage_key,
        filename=os.path.basename(file.filename or 'picha'),media_type=file.content_type,sha256=digest,size_bytes=len(data),uploaded_by=user.id)
    try:
        db.add(row); db.commit(); db.refresh(row)
    except Exception:
        db.rollback()
        try: os.remove(final_path)
        except OSError: pass
        raise
    return {'id':row.id,'sample_id':sid,'filename':row.filename,'sha256':row.sha256,'size_bytes':row.size_bytes,'duplicate':False}
@app.get('/projects/{pid}/samples/{sample_id}/attachments')
def list_attachments(pid:str,sample_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    need_member(db,user,pid); rows=db.query(Attachment).filter_by(project_id=pid,sample_id=sample_id.strip().upper()).order_by(Attachment.id).all()
    return [{'id':a.id,'filename':a.filename,'media_type':a.media_type,'sha256':a.sha256,'size_bytes':a.size_bytes} for a in rows]
@app.get('/projects/{pid}/attachments/{attachment_id}')
def get_attachment(pid:str,attachment_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    need_member(db,user,pid); a=db.query(Attachment).filter_by(project_id=pid,id=attachment_id).first()
    if not a: raise HTTPException(404,'Picha haipo')
    base=attachments_dir(); path=os.path.join(base,a.storage_key)
    if not os.path.isfile(path): raise HTTPException(404,'Faili halipo kwenye hifadhi')
    return FileResponse(path,media_type=a.media_type,filename=a.filename)


@app.get('/projects/{pid}/conflicts')
def list_conflicts(pid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(db,user,pid,'review')
    rows=db.query(SyncConflict).filter_by(project_id=pid,resolution='unresolved').order_by(SyncConflict.created_at_utc).all()
    return [{'id':r.id,'record_uuid':r.record_uuid,'device_id':r.device_id,
             'incoming_json':json.loads(r.incoming_json),'existing_json':json.loads(r.existing_json),
             'created_at_utc':r.created_at_utc,'resolution':r.resolution} for r in rows]


@app.post('/projects/{pid}/conflicts/{conflict_id}/resolve')
def resolve_conflict(pid:str,conflict_id:int,b:ConflictResolveIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(db,user,pid,'review')
    conflict=db.query(SyncConflict).filter_by(id=conflict_id,project_id=pid).first()
    if not conflict:
        raise HTTPException(404,'Conflict haipo')
    if conflict.resolution!='unresolved':
        raise HTTPException(409,'Conflict tayari imeshughulikiwa')
    record=db.query(Record).filter_by(project_id=pid,record_uuid=conflict.record_uuid).first()
    if b.resolution=='keep_server':
        conflict.resolution='keep_server'
    elif b.resolution=='rejected':
        conflict.resolution='rejected'
    elif b.resolution=='replace_server':
        if not b.payload:
            raise HTTPException(400,'payload inahitajika wakati wa replace_server')
        if not record:
            raise HTTPException(409,'Rekodi ya seva haipo')
        payload=b.payload
        problem=typed.reproject(db,pid,record.record_type,record.record_uuid,payload)
        if problem:
            db.rollback()
            raise HTTPException(422,problem)
        h=sha(payload)
        # The pull cursor is the immutable row id, so an in-place edit would never reach other devices.
        # Re-issue the row (same record_uuid, higher id, version+1) so every device pulls the replacement.
        original_uuid=record.record_uuid
        replacement=Record(project_id=pid,record_uuid=original_uuid,record_type=record.record_type,payload_json=canon(payload),
            created_at_utc=record.created_at_utc,updated_at_utc=datetime.now(timezone.utc),created_by=record.created_by,
            device_id=record.device_id,source_method=record.source_method,crs=record.crs,content_hash=h,
            client_hash=record.client_hash,server_version=(record.server_version or 1)+1,deleted_at_utc=record.deleted_at_utc)
        record.record_uuid=str(uuid.uuid4()); db.flush()
        db.add(replacement); db.flush()
        db.delete(record); db.flush()
        conflict.resolution='replace_server'
    audit(db,None,'sync.conflict_resolved',actor_id=user.id,project_id=pid,
          resource_type='sync_conflict',resource_id=str(conflict.id),details={'resolution':conflict.resolution})
    db.commit()
    return {'id':conflict.id,'record_uuid':conflict.record_uuid,'resolution':conflict.resolution}
@app.get('/engines')
def engines(user:User=Depends(current_user)):
    return [{'name':e.name,'version':e.version,'requires':e.requires,'library_installed':e.library_installed,'adapter_ready':e.adapter_ready,'warnings':e.warnings} for e in ENGINES.values()]
def run_job(job_id):
    db=SessionLocal(); j=db.get(Job,job_id)
    try:
        if j is None:
            db.close()
            return {'job_id':job_id,'status':'missing'}
        claimed=db.execute(update(Job).where(Job.id==job_id,Job.status=='queued').values(status='running',started_at=utcnow()))
        db.commit()
        if claimed.rowcount!=1:
            j=db.get(Job,job_id)
            final_status=j.status if j else 'missing'
            db.close()
            return {'job_id':job_id,'status':final_status}
        j=db.get(Job,job_id)
        e=ENGINES[j.engine]; ds=dataset.build(db,db.get(Project,j.project_id)); params=json.loads(j.params_json); ds['_sample_type']=params.get('sample_type')
        if j.engine=='gempy':
            if params.get('derive_from_drillholes'):
                padding=float(params.get('extent_padding_m',10.0))
                notes=[]
                contacts,extent=derive_gempy_contacts(ds,padding,dip_convention=params.get('dip_convention') or None,
                    include_hole_ends=bool(params.get('include_hole_ends',False)),
                    allow_extrapolation=bool(params.get('allow_survey_extrapolation',True)),notes=notes)
                ds['_contacts']=contacts
                ds['_gempy_extent']=params.get('extent') or extent
                ds['processing_warnings']=list(ds.get('processing_warnings',[]))+[f'Survey: {n}' for n in notes]
            else:
                ds['_contacts']=params.get('contacts')
                ds['_gempy_extent']=params.get('extent')
        elif j.engine=='loopstructural':
            if params.get('derive_from_drillholes'):
                notes=[]
                contacts,extent=derive_gempy_contacts(ds,float(params.get('extent_padding_m',10.0)),dip_convention=params.get('dip_convention') or None,
                    include_hole_ends=bool(params.get('include_hole_ends',False)),
                    allow_extrapolation=bool(params.get('allow_survey_extrapolation',True)),notes=notes)
                constraints,bounds,loop_notes=derive_loop_inputs(contacts,ds.get('orientations',[]),params.get('extent') and [params['extent'][0][0],params['extent'][1][0],params['extent'][0][1],params['extent'][1][1],params['extent'][0][2],params['extent'][1][2]] or extent,float(params.get('orientation_max_distance_m',250.0)))
                ds['_loop_constraints']=constraints; ds['_loop_extent']=bounds
                params['constraints']=constraints; params['extent']=bounds
                ds['processing_warnings']=list(ds.get('processing_warnings',[]))+[f'Survey: {n}' for n in notes]+loop_notes
            else:
                ds['_loop_constraints']=params.get('constraints')
                ds['_loop_extent']=params.get('extent')
        elif j.engine=='pygimli':
            survey_id=params.get('survey_id')
            ds['_ert_analysis_type']=params.get('analysis_type','forward')
            electrodes=params.get('electrodes')
            measurements=params.get('measurements')
            if survey_id:
                survey=next((r for r in ds.get('geophysical_surveys',[])
                    if str(r.get('survey_id','')).upper()==str(survey_id).upper()),None)
                if survey:
                    ds['ert_survey_metadata']={
                        'survey_id':survey['survey_id'],'array_type':survey.get('array_type'),
                        'electrode_spacing_m':survey.get('electrode_spacing_m'),
                        'datum':survey.get('datum'),
                        'projected_crs':ds.get('project_metadata',{}).get('projected_crs'),
                        'coordinate_units':ds.get('project_metadata',{}).get('coordinate_units'),
                        'elevation_datum':ds.get('project_metadata',{}).get('elevation_datum'),
                    }
                electrodes=[
                    [float(r['easting']),float(r['northing']),
                     float(r['elevation_m']) if r.get('elevation_m') is not None else None]
                    for r in sorted(ds.get('ert_electrodes',[]),key=lambda row:row['electrode_index'])
                    if str(r.get('survey_id','')).upper()==str(survey_id).upper()
                ]
                ds['_ert_electrode_qualities']=[
                    r.get('quality','unknown') for r in sorted(ds.get('ert_electrodes',[]),key=lambda row:row['electrode_index'])
                    if str(r.get('survey_id','')).upper()==str(survey_id).upper()
                ]
                measurements=[
                    {k:r[k] for k in ('a_index','b_index','m_index','n_index','apparent_resistivity_ohm_m','current_a','voltage_v','quality') if r.get(k) is not None}
                    for r in ds.get('ert_measurements',[]) if str(r.get('survey_id','')).upper()==str(survey_id).upper()
                ]
                measurements=[{
                    'a':r.get('a_index'),'b':r.get('b_index'),'m':r.get('m_index'),'n':r.get('n_index'),
                    'rhoa':r.get('apparent_resistivity_ohm_m'),
                    'quality':r.get('quality','unknown'),
                } for r in measurements]
            ds['_geophysics_electrodes']=electrodes
            ds['_geophysics_measurements']=[
                {'a':r['a'],'b':r['b'],'m':r['m'],'n':r['n']} |
                ({'rhoa':r['rhoa']} if r.get('rhoa') is not None else {})
                | {'quality':r.get('quality','unknown')}
                for r in (measurements or [])
                if all(r.get(k) is not None for k in ('a','b','m','n'))
            ]
        j.input_hash=ds['input_hash']; j.engine_version=e.version
        j.input_snapshot_json=json.dumps(ds,ensure_ascii=False,sort_keys=True,default=str,allow_nan=False)
        j.params_json=canon(params)
        warnings=list(dict.fromkeys([DISCLAIMER]+e.warnings+ds.get('processing_warnings',[])))
        j.warnings_json=json.dumps(warnings)
        errs=e.validate(ds)+([] if e.adapter_ready else ['Adapter ya engine hii bado haijaandikwa'])+([] if e.library_installed else [f'Maktaba {e.requires} haijasakinishwa'])
        j.validation_report_json=json.dumps({
            'valid':not errs,'engine':j.engine,'engine_version':e.version,
            'adapter_ready':e.adapter_ready,'library_installed':e.library_installed,
            'errors':errs,'input_hash':ds['input_hash'],
            'processing_counts':ds.get('processing_counts',{}),
            'warnings':ds.get('processing_warnings',[]),
        },ensure_ascii=False,default=str)
        if errs: j.status='rejected'; j.error='; '.join(errs)
        else:
            if j.engine=='pygimli' and params.get('analysis_type')=='inversion':
                metadata=ds.get('ert_survey_metadata')
                if metadata:
                    if not metadata.get('array_type'): raise ValueError('ERT inversion inahitaji array_type kwenye survey metadata')
                    if not metadata.get('electrode_spacing_m') or metadata['electrode_spacing_m']<=0:
                        raise ValueError('ERT inversion inahitaji electrode_spacing_m chanya')
                    if not metadata.get('datum') or metadata['datum']=='unknown':
                        raise ValueError('ERT inversion inahitaji elevation datum ya survey')
                    if not metadata.get('projected_crs') or metadata['projected_crs'] in ('auto','arc1960'):
                        raise ValueError('ERT inversion inahitaji project projected_crs iliyo wazi (EPSG)')
                    if metadata.get('coordinate_units')!='metres':
                        raise ValueError('ERT inversion inahitaji project coordinates in metres')
                    if not metadata.get('elevation_datum') or metadata['elevation_datum']=='unknown':
                        raise ValueError('ERT inversion inahitaji elevation_datum ya project')
                if any(point[2] is None for point in (ds.get('_geophysics_electrodes') or [])):
                    raise ValueError('ERT inversion inahitaji elevation ya kila electrode; hakuna zero elevation ya kubashiriwa')
            result=e.run(ds,params)
            if isinstance(result,dict):
                result.setdefault('input_hash',ds['input_hash'])
                result['processing_counts']=ds.get('processing_counts',{})
                result_warnings=result.get('warnings',[])
                if not isinstance(result_warnings,list):
                    result_warnings=[str(result_warnings)]
                result['warnings']=list(dict.fromkeys(result_warnings+warnings))
            j.result_json=json.dumps(result,default=str,allow_nan=False); j.status='done'
    except Exception as ex:
        db.rollback(); j=db.get(Job,job_id)
        if j is None: db.close(); return {'job_id':job_id,'status':'missing'}
        if j.status=='cancelled':
            db.close()
            return {'job_id':job_id,'status':'cancelled'}
        j.status='failed'; j.error=str(ex)[:500]
        j.validation_report_json=json.dumps({
            'valid':False,'stage':'dataset_preparation_or_execution',
            'engine':j.engine,'engine_version':j.engine_version,
            'input_hash':j.input_hash,'error':j.error,
        },ensure_ascii=False)
    j.finished_at=utcnow(); db.commit()
    final_status=j.status
    db.close()
    return {'job_id':job_id,'status':final_status}
ENGINE_LABELS={'trend2d':'Mwelekeo wa sampuli (trend)','orientation':'Wastani wa strike/dip','downhole_composite':'Composites za assay za mashimo','idw':'IDW 2D (ramani ya grade)',
 'pykrige':'Kriging 2D','resource_block_model':'3D block model (IDW/kriging)','gempy':'GemPy (surfaces za 3D)','loopstructural':'LoopStructural (implicit 3D)','pygimli':'pyGIMLi ERT (jiofizikia)','pygslib':'pygslib'}
UI_ENGINES={'trend2d','orientation','downhole_composite','idw','pykrige','resource_block_model','gempy','loopstructural','pygimli'}
@app.get('/projects/{pid}/engine-readiness')
def engine_readiness(pid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    """For every engine: is the data collected so far enough, is its library installed, and can it be run from the app?"""
    need_member(db,user,pid)
    isolated_engines={'gempy','loopstructural','pygimli','pykrige','resource_block_model'}
    worker_status=engine_worker_status() if config.ENV=='prod' else {}
    isolated_engines={'gempy','loopstructural','pygimli','pykrige','resource_block_model'}
    worker_status=engine_worker_status() if config.ENV=='prod' else {}
    ds=dataset.build(db,db.get(Project,pid)); ds['_sample_type']=None
    drill_error=None; contacts=None; extent=None
    try:
        contacts,extent=derive_gempy_contacts(ds,10.0,allow_extrapolation=True)
    except ValueError as exc:
        drill_error=str(exc)
    rows=[]
    for name,e in ENGINES.items():
        local=dict(ds); problems=[]
        if name in ('gempy','loopstructural'):
            if contacts is None: problems.append(drill_error or 'Hakuna contacts za kijiolojia')
            elif name=='gempy': local['_contacts']=contacts; local['_gempy_extent']=extent
            else:
                try:
                    constraints,bounds,_=derive_loop_inputs(contacts,ds.get('orientations',[]),extent)
                    local['_loop_constraints']=constraints; local['_loop_extent']=bounds
                except ValueError as exc: problems.append(str(exc))
        if name=='pygimli':
            local['_geophysics_electrodes']=[
                [float(r['easting']),float(r['northing']),float(r.get('elevation_m') or 0)]
                for r in ds.get('ert_electrodes',[])
            ]
            local['_geophysics_measurements']=[
                {'a':r['a_index'],'b':r['b_index'],'m':r['m_index'],'n':r['n_index']}
                for r in ds.get('ert_measurements',[])
                if all(r.get(k) is not None for k in ('a_index','b_index','m_index','n_index'))
            ]
        if not problems:
            try: problems.extend(e.validate(local))
            except Exception as exc: problems.append(f'Uthibitishaji umeshindwa: {exc}')
        if not e.adapter_ready: problems.append('Adapter ya engine hii haijaandikwa / haipatikani')
        if name in isolated_engines and config.ENV=='prod':
            if worker_status is None:
                problems.append('Engine worker haipo au heartbeat haipatikani')
            elif e.requires and e.requires not in worker_status.get('libraries', []):
                problems.append(f'Maktaba {e.requires} haipo kwenye engine-worker')
        elif not e.library_installed:
            problems.append(f'Maktaba {e.requires} haijasakinishwa kwenye runtime hii')
        rows.append({
            'engine':name,
            'label':ENGINE_LABELS.get(name,name),
            'ready':not problems,
            'problems':problems,
            'available_in_app':name in UI_ENGINES,
            'runtime':'isolated-engine-worker' if name in isolated_engines else 'api-worker',
            'worker_online':bool(worker_status) if name in isolated_engines and config.ENV=='prod' else None
        })
    return rows
@app.post('/jobs',status_code=202)
def new_job(b:JobIn,bg:BackgroundTasks,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_permission(db,user,b.project_id,'process')
    if b.engine not in ENGINES: raise HTTPException(400,'Engine haijulikani')
    params_json=canon(b.params)
    # Only an identical job that is still in flight is reused. A finished job is never returned for a new
    # request: the project data may have changed since (new samples, assays, surveys).
    window_start=utcnow()-timedelta(minutes=config.JOB_STALE_MINUTES)
    existing=db.query(Job).filter(Job.project_id==b.project_id,Job.engine==b.engine,Job.requested_by==user.id,
        Job.params_json==params_json,Job.status.in_(('queued','running')),Job.created_at>window_start).first()
    if existing:
        return {'id':existing.id,'status':existing.status,'deduplicated':True,'input_hash':existing.input_hash}
    j=Job(id=str(uuid.uuid4()),project_id=b.project_id,engine=b.engine,params_json=params_json,requested_by=user.id); db.add(j); db.commit()
    if config.REDIS_URL and config.ENV=='prod':
        try:
            from redis import Redis
            from rq import Queue
            isolated_engines={'gempy','loopstructural','pygimli','pykrige','resource_block_model'}
            queue_name='chimbasmart-engines' if j.engine in isolated_engines else 'chimbasmart'
            queue=Queue(queue_name,connection=Redis.from_url(config.REDIS_URL))
            queue.enqueue('app.worker.execute_job',j.id,job_timeout='30m',failure_ttl=86400,job_id=j.id)
            audit(db,None,'job.queued',actor_id=user.id,project_id=j.project_id,resource_type='job',resource_id=j.id)
            db.commit()
        except Exception as exc:
            j.status='failed'; j.error='Durable queue unavailable'; j.finished_at=utcnow(); db.commit()
            audit(db,None,'job.queue_failed',actor_id=user.id,project_id=j.project_id,resource_type='job',resource_id=j.id,outcome='failed',details={'error':'queue unavailable'})
            db.commit()
            raise HTTPException(503,'Mfumo wa kazi haupatikani') from exc
    else:
        bg.add_task(run_job,j.id)
    return {'id':j.id,'status':'queued','deduplicated':False}
def expire_stale_job(db,j):
    """A worker that crashed or was killed leaves a job 'running' forever; fail it so the user can retry."""
    if j.status in ('queued','running'):
        started=utc_aware(j.started_at or j.created_at)
        if started and datetime.now(timezone.utc)-started>timedelta(minutes=config.JOB_STALE_MINUTES):
            j.status='failed'; j.error='Kazi imekwama (worker haikujibu ndani ya muda); jaribu tena.'; j.finished_at=utcnow(); db.commit()
@app.get('/jobs/{jid}')
def get_job(jid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    j=db.get(Job,jid)
    if not j: raise HTTPException(404,'Kazi haipo')
    project=need_member(db,user,j.project_id)
    expire_stale_job(db,j)
    raw_status=j.status
    status={'done':'succeeded','rejected':'failed','failed':'failed','running':'running','queued':'queued','cancelled':'cancelled'}.get(raw_status,raw_status)
    result=json.loads(j.result_json) if j.result_json else None
    execution_ms=None
    if j.started_at and j.finished_at:
        execution_ms=int(max(0,(utc_aware(j.finished_at)-utc_aware(j.started_at)).total_seconds()*1000))
    validation_report=json.loads(j.validation_report_json) if j.validation_report_json else {
        'valid':False if status in ('failed','cancelled') else None,
        'error':j.error,'input_hash':j.input_hash,
    }
    output_metadata={
        'available':isinstance(result,dict),
        'result_keys':sorted(result.keys()) if isinstance(result,dict) else [],
        'result_reference':f'/jobs/{j.id}/result.json' if result is not None else None,
    }
    input_reference=f'/jobs/{j.id}/input.json' if j.input_snapshot_json else None
    return {'id':j.id,'engine':j.engine,'engine_version':j.engine_version,'status':status,'raw_status':raw_status,
        'project_context':{'project_id':j.project_id,'project_name':project.name,'mine_site_name':project.mine_site_name,'projected_crs':project.projected_crs,'elevation_datum':project.elevation_datum},
        'input_hash':j.input_hash,'input_dataset_reference':input_reference,'params':json.loads(j.params_json),
        'validation_report':validation_report,'execution_ms':execution_ms,'output_metadata':output_metadata,
        'result_reference':output_metadata['result_reference'],'reproducibility':{'engine':j.engine,'engine_version':j.engine_version,'input_hash':j.input_hash,'params':json.loads(j.params_json)},
        'result':json.loads(j.result_json) if j.result_json else None,'warnings':json.loads(j.warnings_json or '[]'),'error':j.error,'review_state':j.review_state,
        'created_at':j.created_at,'started_at':j.started_at,'finished_at':j.finished_at}

@app.get('/jobs/{jid}/input.json')
def get_job_input_json(jid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    j=db.get(Job,jid)
    if not j: raise HTTPException(404,'Kazi haipo')
    need_member(db,user,j.project_id)
    if not j.input_snapshot_json:
        raise HTTPException(409,'Snapshot ya dataset haijahifadhiwa kwa kazi hii.')
    return Response(content=j.input_snapshot_json,media_type='application/json',
                    headers={'Content-Disposition':f'attachment; filename=chimbasmart-job-{j.id}-input.json'})

@app.post('/jobs/{jid}/cancel')
def cancel_job(jid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    j=db.get(Job,jid)
    if not j: raise HTTPException(404,'Kazi haipo')
    require_permission(db,user,j.project_id,'process')
    if j.status=='cancelled':
        return {'id':j.id,'status':'cancelled','cancelled':True}
    if j.status!='queued':
        raise HTTPException(409,'Kazi inaweza kughairiwa ikiwa bado iko kwenye foleni pekee.')
    changed=db.execute(update(Job).where(Job.id==jid,Job.status=='queued').values(
        status='cancelled',finished_at=utcnow(),error='Kazi ilighairishwa na mtumiaji.'))
    if changed.rowcount!=1:
        db.rollback()
        raise HTTPException(409,'Kazi imeanza au hali yake imebadilika; haiwezi kughairiwa sasa.')
    db.commit()
    audit(db,None,'job.cancelled',actor_id=user.id,project_id=j.project_id,
          resource_type='job',resource_id=j.id,outcome='cancelled')
    db.commit()
    return {'id':j.id,'status':'cancelled','cancelled':True}

@app.get('/jobs/{jid}/result.json')
def get_job_result_json(jid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    j=db.get(Job,jid)
    if not j: raise HTTPException(404,'Kazi haipo')
    need_member(db,user,j.project_id)
    expire_stale_job(db,j)
    if j.status!='done' or not j.result_json:
        raise HTTPException(409,'Matokeo hayajakamilika au hayahifadhiwa.')
    payload=json.loads(j.result_json)
    return Response(content=json.dumps(payload,ensure_ascii=False,sort_keys=True,default=str),
                    media_type='application/json',
                    headers={'Content-Disposition':f'attachment; filename=chimbasmart-job-{j.id}.json'})
@app.get('/jobs/{jid}/report.pdf')
def job_report_pdf(jid:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    job=db.get(Job,jid)
    if not job: raise HTTPException(404,'Kazi haipo')
    project=need_member(db,user,job.project_id)
    ds=dataset.build(db,project)
    try:
        content,media_type=report.to_pdf(report.build_job_html(
            user.username,ds['project_metadata'],ds,job))
    except RuntimeError as exc:
        raise HTTPException(503,str(exc)) from exc
    if media_type!='application/pdf': raise HTTPException(503,'PDF haipatikani; wasiliana na msimamizi.')
    return Response(content,media_type=media_type,headers={
        'Content-Disposition':f'attachment; filename=chimbasmart-job-{job.id}.pdf'})
@app.get('/projects/{pid}/jobs')
def list_jobs(pid:str,limit:int=20,user:User=Depends(current_user),db:Session=Depends(get_db)):
    """Recent jobs (without heavy results) so a user can reopen a result after closing the screen."""
    if limit<1 or limit>100: raise HTTPException(400,'limit iwe 1..100')
    need_member(db,user,pid)
    rows=db.query(Job).filter_by(project_id=pid).order_by(Job.created_at.desc()).limit(limit).all()
    for j in rows: expire_stale_job(db,j)
    return [{'id':j.id,'engine':j.engine,
             'status':{'done':'succeeded','rejected':'failed'}.get(j.status,j.status),
             'raw_status':j.status,'input_hash':j.input_hash,'error':j.error,
             'created_at':j.created_at,'finished_at':j.finished_at,'review_state':j.review_state} for j in rows]
_F=os.getenv('FRONTEND_DIR') or next((p for p in (os.path.join(os.path.dirname(__file__),'..','..','frontend'),'frontend') if os.path.isdir(p)),None)
if _F: app.mount('/',StaticFiles(directory=_F,html=True))
