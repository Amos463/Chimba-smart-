import os
DATABASE_URL=os.getenv('DATABASE_URL','sqlite:///./chimbasmart_dev.db')
ENV=os.getenv('ENV','dev')
JWT_SECRET=os.getenv('JWT_SECRET','')
def _weak_secret(value):
    low=value.lower()
    return len(value)<32 or any(token in low for token in ('replace_with','changeme','change-me','dev-only','example','secret-not-for'))
if not JWT_SECRET:
    if ENV=='prod': raise RuntimeError('JWT_SECRET inahitajika kwenye prod')
    JWT_SECRET='dev-only-secret-not-for-production-0123456789'
elif ENV=='prod' and _weak_secret(JWT_SECRET):
    raise RuntimeError('JWT_SECRET kwenye prod lazima iwe na angalau herufi 32 za nasibu na isiwe placeholder (mfano: openssl rand -base64 48)')
JWT_ALGORITHM='HS256'
ACCESS_TOKEN_MINUTES=int(os.getenv('ACCESS_TOKEN_MINUTES','15'))
REFRESH_TOKEN_DAYS=int(os.getenv('REFRESH_TOKEN_DAYS','7'))
MAX_REQUEST_BYTES=int(os.getenv('MAX_REQUEST_BYTES','10485760'))
REDIS_URL=os.getenv('REDIS_URL','')
CORS_ORIGINS=[x.strip() for x in os.getenv('CORS_ORIGINS','').split(',') if x.strip()]
AUTO_CREATE_TABLES=os.getenv('AUTO_CREATE_TABLES','1' if DATABASE_URL.startswith('sqlite') else '0')=='1'
LOGIN_MAX_FAILS=5; LOGIN_IP_MAX_FAILS=30; LOGIN_NAME_MAX_FAILS=20; LOGIN_WINDOW_S=900
PASSWORD_MIN_LENGTH=12
JOB_STALE_MINUTES=int(os.getenv('JOB_STALE_MINUTES','40'))
if ENV=='prod':
    if not os.getenv('DATABASE_URL','').strip():
        raise RuntimeError('DATABASE_URL inahitajika kwenye prod')
    if not DATABASE_URL.startswith(('postgresql://','postgresql+psycopg://')):
        raise RuntimeError('DATABASE_URL kwenye prod lazima itumie PostgreSQL/PostGIS')
    if not REDIS_URL.strip():
        raise RuntimeError('REDIS_URL inahitajika kwenye prod kwa kazi za nyuma na rate limiting')
    if '*' in CORS_ORIGINS:
        raise RuntimeError('CORS_ORIGINS kwenye prod haiwezi kuwa wildcard')
MANAGER_ROLES={'owner','admin','organization_admin'}          # may grant management roles
PRIVILEGED_PROJECT_ROLES={'owner','admin','organization_admin','project_manager'}

PROJECT_ROLES={
    'organization_admin','project_manager','geologist','field_technician',
    'laboratory_reviewer','read_only','owner','member','admin',
}
PROJECT_ROLE_PERMISSIONS={
    'owner':{'manage_project','manage_members','create','update','delete','sync','process','report','review'},
    'project_manager':{'manage_project','manage_members','create','update','delete','sync','process','report','review'},
    'organization_admin':{'manage_project','manage_members','create','update','delete','sync','process','report','review'},
    'geologist':{'create','update','sync','process','report','review'},
    'laboratory_reviewer':{'create','update','sync','process','report','review'},
    'field_technician':{'create','update','sync','report'},
    'read_only':{'report'},
    'member':{'create','update','sync','process','report'},
    'admin':{'manage_project','manage_members','create','update','delete','sync','process','report','review'},
}
