from pydantic import BaseModel,Field,field_validator
from typing import Any
import re
from datetime import datetime
class RecordIn(BaseModel):
    record_uuid:str=Field(min_length=36,max_length=36); project_id:str; record_type:str; payload:dict[str,Any]
    created_at_utc:datetime; updated_at_utc:datetime
    device_id:str=Field(min_length=1,max_length=100); source_method:str='mobile'
    crs:str|None=None; content_hash:str|None=Field(None,max_length=64)  # ushauri; seva hukokotoa yake
class PushRequest(BaseModel): records:list[RecordIn]=Field(max_length=500)
class PushAck(BaseModel):
    record_uuid:str; status:str; server_version:int|None=None; conflict_id:int|None=None; detail:str|None=None; retry:bool=False
class PushResponse(BaseModel): accepted:list[PushAck]; server_time_utc:datetime
class PullResponse(BaseModel): records:list[dict]; next_cursor:int|None
class LoginIn(BaseModel): username:str=Field(max_length=100); password:str=Field(max_length=200)
class TokenOut(BaseModel):
    access_token:str
    refresh_token:str|None=None
    token_type:str='bearer'
class UserIn(BaseModel):
    # Global roles: 'admin' (system administrator) or 'field_user' (everything else is a per-project role).
    username:str=Field(min_length=3,max_length=100)
    password:str=Field(min_length=12,max_length=200)
    role:str='field_user'
    email:str|None=Field(None,max_length=254)
    @field_validator('role')
    @classmethod
    def validate_role(cls,value):
        if value not in ('admin','field_user'): raise ValueError("Nafasi ya kimataifa lazima iwe 'admin' au 'field_user'")
        return value
    @field_validator('email')
    @classmethod
    def validate_email(cls,value):
        if value is None: return None
        value=value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",value): raise ValueError('Barua pepe si sahihi')
        return value
class UserEmailIn(BaseModel):
    email:str=Field(min_length=5,max_length=254)
    @field_validator('email')
    @classmethod
    def validate_email(cls,value):
        value=value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",value): raise ValueError('Barua pepe si sahihi')
        return value
class ProjectIn(BaseModel):
    name:str=Field(min_length=1,max_length=200)
    projected_crs:str='auto'
    mine_site_name:str|None=Field(None,max_length=200)
    country:str|None=Field(None,max_length=100)
    location_name:str|None=Field(None,max_length=200)
    coordinate_units:str='metres'
    elevation_datum:str='unknown'
    boundaries:list[dict[str,Any]]|None=None
    geological_metadata:dict[str,Any]|None=None
class MemberIn(BaseModel):
    username:str=Field(min_length=3,max_length=100)
    role:str='member'
class JobIn(BaseModel): project_id:str; engine:str; params:dict[str,Any]={}
class RefreshIn(BaseModel): refresh_token:str=Field(min_length=32,max_length=512)
class LogoutIn(BaseModel): refresh_token:str|None=Field(None,min_length=32,max_length=512)
class PasswordResetRequestIn(BaseModel): username:str=Field(min_length=3,max_length=100)
class PasswordResetConfirmIn(BaseModel): token:str=Field(min_length=32,max_length=512); password:str=Field(min_length=12,max_length=200)
class ConflictResolveIn(BaseModel):
    resolution:str=Field(pattern='^(keep_server|replace_server|rejected)$')
    payload:dict[str,Any]|None=None
class QAWaiverIn(BaseModel):
    batch_id:str|None=Field(None,min_length=1,max_length=100)
    reason:str=Field(min_length=10,max_length=2000)
    @field_validator('batch_id')
    @classmethod
    def normalize_batch(cls,value):
        if value is None:
            return None
        value=value.strip().upper()
        if not value:
            raise ValueError('batch_id haiwezi kuwa tupu')
        return value
    @field_validator('reason')
    @classmethod
    def validate_reason(cls,value):
        value=value.strip()
        if len(value)<10:
            raise ValueError('Sababu ya waiver lazima iwe na angalau herufi 10')
        return value
