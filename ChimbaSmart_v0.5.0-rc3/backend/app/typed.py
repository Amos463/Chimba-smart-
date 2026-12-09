"""Typed geological records and server-side QA validation."""
import json
from typing import Any, Literal
from datetime import datetime
from pydantic import BaseModel,ConfigDict,Field,ValidationError,model_validator
from sqlalchemy import and_
from .models import (Collar,Survey,Interval,Orientation,Sample,Assay,DensityMeasurement,
                     GeologicalStructure,GeophysicalSurvey,ERTMeasurement,ERTElectrode)
class StrictFiniteModel(BaseModel):
 model_config=ConfigDict(allow_inf_nan=False)
class CollarIn(StrictFiniteModel):
 hole_id:str=Field(min_length=1,max_length=40); kind:Literal['hole','pit','trench']='pit'
 lat:float=Field(ge=-90,le=90); lon:float=Field(ge=-180,le=180); elevation_m:float|None=Field(None,ge=-500,le=9000)
 depth_m:float=Field(gt=0,le=3000); gps_accuracy_m:float|None=Field(None,ge=0); elevation_source:Literal['phone_gps','dgps','dem','total_station','unknown']='unknown'; crs:Literal['EPSG:4326']='EPSG:4326'
class SurveyIn(StrictFiniteModel):
 hole_id:str=Field(min_length=1,max_length=40); depth_m:float=Field(ge=0); azimuth_deg:float=Field(ge=0,le=360); dip_deg:float=Field(ge=-90,le=90)
class IntervalIn(StrictFiniteModel):
 hole_id:str=Field(min_length=1,max_length=40); from_m:float=Field(ge=0); to_m:float; kind:Literal['assay','lithology']
 value_num:float|None=Field(None,ge=0); value_text:str|None=Field(None,max_length=200); unit:str='g/t'
 qa_role:Literal['primary','blank','standard','duplicate']='primary'
 batch_id:str|None=Field(None,max_length=100); detection_limit:float|None=Field(None,ge=0)
 below_detection:bool=False; certified_value:float|None=Field(None,gt=0)
 tolerance_pct:float=Field(default=10,gt=0,le=100)
 duplicate_of_interval_uuid:str|None=Field(None,min_length=36,max_length=36)
 @model_validator(mode='after')
 def chk(self):
  if self.to_m<=self.from_m: raise ValueError('to_m lazima izidi from_m')
  if self.kind=='assay' and self.value_num is None: raise ValueError('assay inahitaji value_num')
  if self.kind=='lithology' and not self.value_text: raise ValueError('lithology inahitaji value_text')
  if self.kind=='lithology' and (self.qa_role!='primary' or self.batch_id or self.detection_limit is not None
      or self.below_detection or self.certified_value is not None or self.duplicate_of_interval_uuid):
   raise ValueError('QA/QC fields zinatumika kwenye assay intervals pekee')
  if self.below_detection and (self.detection_limit is None or self.value_num>self.detection_limit):
   raise ValueError('below_detection inahitaji detection_limit na value_num isiyozidi detection_limit')
  if self.qa_role=='blank' and self.detection_limit is None:
   raise ValueError('blank inahitaji detection_limit')
  if self.qa_role=='standard' and self.certified_value is None:
   raise ValueError('standard inahitaji certified_value')
  if self.qa_role=='duplicate' and not self.duplicate_of_interval_uuid:
   raise ValueError('duplicate inahitaji duplicate_of_interval_uuid')
  if self.qa_role!='standard' and self.certified_value is not None:
   raise ValueError('certified_value ni ya standard tu')
  if self.qa_role!='duplicate' and self.duplicate_of_interval_uuid:
   raise ValueError('duplicate_of_interval_uuid ni ya duplicate tu')
  return self
class OrientationIn(StrictFiniteModel):
 lat:float=Field(ge=-90,le=90); lon:float=Field(ge=-180,le=180); strike_deg:float=Field(ge=0,le=360); dip_deg:float=Field(ge=0,le=90)
 kind:Literal['compass','compass_phone','surveyed']='compass'
class SampleIn(StrictFiniteModel):
 sample_id:str=Field(min_length=1,max_length=80); sample_type:Literal['rock_chip','soil','stream_sediment','channel','surface']='rock_chip'
 lat:float=Field(ge=-90,le=90); lon:float=Field(ge=-180,le=180); elevation_m:float|None=None
 gps_accuracy_m:float|None=Field(None,ge=0); lithology:str|None=Field(None,max_length=200)
 description:str|None=Field(None,max_length=2000); location_method:str='phone_gps'
class AssayIn(StrictFiniteModel):
 sample_id:str=Field(min_length=1,max_length=80); value_num:float=Field(ge=0); unit:str=Field(default='g/t',max_length=20)
 lab_name:str|None=Field(None,max_length=160); certificate_ref:str|None=Field(None,max_length=120); method:str|None=Field(None,max_length=120); detection_limit:float|None=Field(None,ge=0)
 qa_role:Literal['primary','blank','standard','duplicate']='primary'
 below_detection:bool=False
 certified_value:float|None=Field(None,gt=0); duplicate_of_sample_id:str|None=Field(None,max_length=80)
 tolerance_pct:float=Field(default=10,gt=0,le=100); batch_id:str|None=Field(None,max_length=100)
 @model_validator(mode='after')
 def qa_fields(self):
  if self.below_detection and self.detection_limit is None: raise ValueError('below_detection inahitaji detection_limit')
  if self.below_detection and self.value_num>self.detection_limit: raise ValueError('Matokeo yaliyowekwa below_detection yanazidi detection_limit')
  if self.qa_role=='standard' and self.certified_value is None: raise ValueError('standard inahitaji certified_value')
  if self.qa_role=='duplicate' and not self.duplicate_of_sample_id: raise ValueError('duplicate inahitaji duplicate_of_sample_id')
  if self.qa_role!='standard' and self.certified_value is not None: raise ValueError('certified_value ni ya standard tu')
  return self

class DensityMeasurementIn(StrictFiniteModel):
    sample_id:str|None=Field(None,max_length=80)
    hole_id:str|None=Field(None,max_length=40)
    lat:float|None=Field(None,ge=-90,le=90)
    lon:float|None=Field(None,ge=-180,le=180)
    depth_m:float|None=Field(None,ge=0)
    density_t_m3:float=Field(gt=0,le=8)
    specific_gravity:float|None=Field(None,gt=0,le=30)
    method:str=Field(min_length=2,max_length=80)
    domain:str|None=Field(None,max_length=200)
    quality:Literal['certified','verified','estimated','unknown']='unknown'
    provenance:str|None=Field(None,max_length=200)


class GeologicalStructureIn(StrictFiniteModel):
    kind:Literal['fault','fold','joint','vein','contact','foliation','alteration','mineralization']
    lat:float=Field(ge=-90,le=90)
    lon:float=Field(ge=-180,le=180)
    elevation_m:float|None=Field(None,ge=-500,le=9000)
    strike_deg:float|None=Field(None,ge=0,le=360)
    dip_deg:float|None=Field(None,ge=0,le=90)
    dip_direction_deg:float|None=Field(None,ge=0,le=360)
    confidence:Literal['high','medium','low','unknown']='unknown'
    domain:str|None=Field(None,max_length=200)
    provenance:str|None=Field(None,max_length=200)
    measurement_note:str|None=Field(None,max_length=2000)
    gps_accuracy_m:float|None=Field(None,ge=0)
    measurement_at_utc:datetime|None=None
    measurement_method:str|None=Field(None,max_length=80)
    @model_validator(mode='after')
    def orientation_fields(self):
        if (self.strike_deg is None) != (self.dip_deg is None):
            raise ValueError('strike_deg and dip_deg lazima zitumike pamoja')
        if self.dip_direction_deg is not None and self.strike_deg is not None:
            expected=(self.strike_deg+90)%360
            if abs(((self.dip_direction_deg-expected+180)%360)-180)>5:
                raise ValueError('dip_direction_deg haikingani na strike right-hand-rule')
        return self


class GeophysicalSurveyIn(StrictFiniteModel):
    survey_id:str=Field(min_length=1,max_length=80)
    method:Literal['ERT']='ERT'
    array_type:str|None=Field(None,max_length=80)
    electrode_spacing_m:float|None=Field(None,gt=0,le=10000)
    lat:float|None=Field(None,ge=-90,le=90)
    lon:float|None=Field(None,ge=-180,le=180)
    datum:str|None=Field(None,max_length=100)
    field_metadata:dict[str,Any]|None=None


class ERTElectrodeIn(StrictFiniteModel):
    survey_id:str=Field(min_length=1,max_length=80)
    electrode_index:int=Field(ge=0)
    electrode_id:str|None=Field(None,max_length=80)
    easting:float
    northing:float
    elevation_m:float|None=Field(None,ge=-500,le=9000)
    quality:Literal['good','suspect','bad','unknown']='unknown'


class ERTMeasurementIn(StrictFiniteModel):
    survey_id:str=Field(min_length=1,max_length=80)
    sequence:int|None=Field(None,ge=0)
    a_index:int|None=Field(None,ge=0)
    b_index:int|None=Field(None,ge=0)
    m_index:int|None=Field(None,ge=0)
    n_index:int|None=Field(None,ge=0)
    electrode_a:str|None=Field(None,max_length=80)
    electrode_b:str|None=Field(None,max_length=80)
    electrode_m:str|None=Field(None,max_length=80)
    electrode_n:str|None=Field(None,max_length=80)
    current_a:float|None=Field(None,gt=0)
    voltage_v:float|None=Field(None)
    apparent_resistivity_ohm_m:float|None=Field(None,gt=0)
    quality:Literal['good','suspect','bad','unknown']='unknown'
    @model_validator(mode='after')
    def four_points(self):
        indices=[self.a_index,self.b_index,self.m_index,self.n_index]
        if any(v is None for v in indices):
            raise ValueError('A/B/M/N electrode indices lazima zitumwe zote')
        if len(set(indices))!=4:
            raise ValueError('A/B/M/N lazima ziwe electrodes tofauti')
        if self.voltage_v==0:
            raise ValueError('voltage_v haiwezi kuwa sifuri')
        if self.apparent_resistivity_ohm_m is None and (self.current_a is None or self.voltage_v is None):
            raise ValueError('Weka apparent_resistivity_ohm_m au current_A + voltage_V')
        return self


SCHEMAS={'collar':CollarIn,'survey':SurveyIn,'interval':IntervalIn,'orientation':OrientationIn,'sample':SampleIn,'assay':AssayIn,
         'density':DensityMeasurementIn,'structure':GeologicalStructureIn,'ert_survey':GeophysicalSurveyIn,
         'ert_electrode':ERTElectrodeIn,'ert_measurement':ERTMeasurementIn}
PRIORITY={'collar':0,'sample':0,'ert_survey':1,'ert_electrode':2,'survey':2,'interval':3,'density':3,'structure':3,'assay':4,'ert_measurement':4,'orientation':4}
def project(db,item):
 M=SCHEMAS.get(item.record_type)
 if not M: return None
 try: d=M.model_validate(item.payload)
 except ValidationError as e: return ('; '.join(f"{'.'.join(map(str,x['loc']))}: {x['msg']}" for x in e.errors()[:3]),False)
 pid,u=item.project_id,item.record_uuid
 if item.record_type=='density':
  if d.sample_id:
   d.sample_id=d.sample_id.strip().upper()
  if d.hole_id:
   d.hole_id=d.hole_id.strip().upper()
  db.add(DensityMeasurement(project_id=pid,record_uuid=u,sample_id=d.sample_id,hole_id=d.hole_id,
      lat=d.lat,lon=d.lon,depth_m=d.depth_m,density_t_m3=d.density_t_m3,
      specific_gravity=d.specific_gravity,method=d.method.strip(),domain=d.domain.strip().upper() if d.domain else None,
      quality=d.quality,provenance=d.provenance)); db.flush(); return None
 if item.record_type=='structure':
  db.add(GeologicalStructure(project_id=pid,record_uuid=u,kind=d.kind,lat=d.lat,lon=d.lon,
      elevation_m=d.elevation_m,strike_deg=d.strike_deg,dip_deg=d.dip_deg,
      dip_direction_deg=d.dip_direction_deg,confidence=d.confidence,
      domain=d.domain.strip().upper() if d.domain else None,provenance=d.provenance,
      measurement_note=d.measurement_note,gps_accuracy_m=d.gps_accuracy_m,
      measurement_at_utc=d.measurement_at_utc,measurement_method=d.measurement_method)); db.flush(); return None
 if item.record_type=='ert_survey':
  sid=d.survey_id.strip().upper()
  if db.query(GeophysicalSurvey).filter_by(project_id=pid,survey_id=sid).first():
   return ('ERT survey_id tayari ipo kwenye mradi',False)
  db.add(GeophysicalSurvey(project_id=pid,record_uuid=u,survey_id=sid,method=d.method,
      array_type=d.array_type,electrode_spacing_m=d.electrode_spacing_m,lat=d.lat,lon=d.lon,
      datum=d.datum,field_metadata_json=json.dumps(d.field_metadata,sort_keys=True) if d.field_metadata else None))
  db.flush(); return None
 if item.record_type=='ert_electrode':
  sid=d.survey_id.strip().upper()
  if not db.query(GeophysicalSurvey).filter_by(project_id=pid,survey_id=sid).first():
   return ('ERT survey haipo bado; tuma ert_survey kwanza',True)
  if db.query(ERTElectrode).filter_by(project_id=pid,survey_id=sid,electrode_index=d.electrode_index).first():
   return ('Electrode index hii tayari ipo kwa survey hii',False)
  db.add(ERTElectrode(project_id=pid,record_uuid=u,survey_id=sid,electrode_index=d.electrode_index,
      electrode_id=d.electrode_id,easting=d.easting,northing=d.northing,elevation_m=d.elevation_m,quality=d.quality))
  db.flush(); return None
 if item.record_type=='ert_measurement':
  sid=d.survey_id.strip().upper()
  if not db.query(GeophysicalSurvey).filter_by(project_id=pid,survey_id=sid).first():
   return ('ERT survey haipo bado; tuma ert_survey kwanza',True)
  electrode_rows=db.query(ERTElectrode).filter_by(project_id=pid,survey_id=sid).all()
  if not electrode_rows:
   return ('ERT electrodes hazijafika bado; tuma electrode records kwanza',True)
  electrode_indexes={row.electrode_index for row in electrode_rows}
  if any(index not in electrode_indexes for index in (d.a_index,d.b_index,d.m_index,d.n_index)):
   return ('A/B/M/N index lazima zilingane na electrode_index zilizohifadhiwa',False)
  duplicate=db.query(ERTMeasurement).filter_by(
      project_id=pid,survey_id=sid,a_index=d.a_index,b_index=d.b_index,
      m_index=d.m_index,n_index=d.n_index).first()
  if duplicate:
   return ('A/B/M/N configuration hii tayari ipo kwenye survey',False)
  if d.sequence is not None and db.query(ERTMeasurement).filter_by(
      project_id=pid,survey_id=sid,sequence=d.sequence).first():
   return ('sequence hii tayari ipo kwenye survey',False)
  db.add(ERTMeasurement(project_id=pid,record_uuid=u,survey_id=sid,sequence=d.sequence,
      a_index=d.a_index,b_index=d.b_index,m_index=d.m_index,n_index=d.n_index,
      electrode_a=d.electrode_a,electrode_b=d.electrode_b,electrode_m=d.electrode_m,electrode_n=d.electrode_n,
      current_a=d.current_a,voltage_v=d.voltage_v,
      apparent_resistivity_ohm_m=d.apparent_resistivity_ohm_m,quality=d.quality))
  db.flush(); return None
 if item.record_type=='orientation':
  db.add(Orientation(project_id=pid,record_uuid=u,lat=d.lat,lon=d.lon,strike_deg=d.strike_deg,dip_deg=d.dip_deg,kind=d.kind)); db.flush(); return None
 if item.record_type=='sample':
  sid=d.sample_id.strip().upper()
  if db.query(Sample).filter_by(project_id=pid,sample_id=sid).first(): return ('Namba ya sampuli tayari ipo kwenye mradi',False)
  db.add(Sample(project_id=pid,record_uuid=u,sample_id=sid,sample_type=d.sample_type,lat=d.lat,lon=d.lon,elevation_m=d.elevation_m,gps_accuracy_m=d.gps_accuracy_m,lithology=d.lithology,description=d.description,location_method=d.location_method)); db.flush(); return None
 if item.record_type=='assay':
  sid=d.sample_id.strip().upper()
  if not db.query(Sample).filter_by(project_id=pid,sample_id=sid).first(): return ('Sampuli haipo bado; tuma sampuli kwanza',True)
  if d.qa_role=='duplicate' and d.duplicate_of_sample_id.strip().upper()==sid: return ('Duplicate haiwezi kujirejelea yenyewe',False)
  if d.qa_role=='duplicate' and not db.query(Sample).filter_by(project_id=pid,sample_id=d.duplicate_of_sample_id.strip().upper()).first():
   return ('Sampuli ya kulinganisha duplicate haipo',True)
  db.add(Assay(project_id=pid,record_uuid=u,sample_id=sid,value_num=d.value_num,unit=d.unit,lab_name=d.lab_name,certificate_ref=d.certificate_ref,method=d.method,detection_limit=d.detection_limit,qa_role=d.qa_role,certified_value=d.certified_value,duplicate_of_sample_id=d.duplicate_of_sample_id.strip().upper() if d.duplicate_of_sample_id else None,tolerance_pct=d.tolerance_pct,batch_id=d.batch_id,below_detection=d.below_detection)); db.flush(); return None
 hid=d.hole_id.strip().upper()
 if item.record_type=='collar':
  if db.query(Collar).filter_by(project_id=pid,hole_id=hid).first(): return ('Namba ya shimo tayari ipo kwenye mradi',False)
  db.add(Collar(project_id=pid,record_uuid=u,hole_id=hid,kind=d.kind,lat=d.lat,lon=d.lon,elevation_m=d.elevation_m,depth_m=d.depth_m,gps_accuracy_m=d.gps_accuracy_m,elevation_source=d.elevation_source)); db.flush(); return None
 c=db.query(Collar).filter_by(project_id=pid,hole_id=hid).first()
 if not c: return ('Collar haipo bado; tuma collar kwanza',True)
 if item.record_type=='survey':
  if d.depth_m>c.depth_m+1e-6: return ('Kina cha survey kinazidi urefu wa shimo',False)
  if db.query(Survey).filter_by(project_id=pid,hole_id=hid,depth_m=d.depth_m).first(): return ('Survey depth hii tayari ipo kwa shimo hili',False)
  db.add(Survey(project_id=pid,record_uuid=u,hole_id=hid,depth_m=d.depth_m,azimuth_deg=d.azimuth_deg,dip_deg=d.dip_deg)); db.flush(); return None
 if d.to_m>c.depth_m+1e-6: return ('Kipande kinazidi urefu wa shimo',False)
 duplicate_of=d.duplicate_of_interval_uuid
 if duplicate_of:
  if duplicate_of==u: return ('Duplicate haiwezi kujirejelea yenyewe',False)
  reference=db.query(Interval).filter_by(project_id=pid,record_uuid=duplicate_of,kind='assay',qa_role='primary').first()
  if not reference: return ('Assay interval ya kulinganisha duplicate haipo bado',True)
  if reference.unit!=d.unit: return ('Duplicate na assay ya kulinganisha lazima zitumie unit moja',False)
  if reference.hole_id!=hid or abs(reference.from_m-d.from_m)>1e-6 or abs(reference.to_m-d.to_m)>1e-6:
   return ('Duplicate lazima irejee assay interval ileile ya shimo/kina',False)
 if d.kind=='lithology' or d.qa_role=='primary':
  overlaps=db.query(Interval).filter(and_(Interval.project_id==pid,Interval.hole_id==hid,
      Interval.kind==d.kind,Interval.from_m<d.to_m,Interval.to_m>d.from_m))
  if d.kind=='assay': overlaps=overlaps.filter(Interval.qa_role=='primary')
  if overlaps.first(): return ('Vipande vya aina moja vinagongana',False)
 db.add(Interval(project_id=pid,record_uuid=u,hole_id=hid,from_m=d.from_m,to_m=d.to_m,kind=d.kind,
     value_num=d.value_num,value_text=d.value_text,unit=d.unit,qa_role=d.qa_role,
     batch_id=d.batch_id.strip().upper() if d.batch_id else None,detection_limit=d.detection_limit,
     below_detection=d.below_detection,certified_value=d.certified_value,tolerance_pct=d.tolerance_pct,
     duplicate_of_interval_uuid=duplicate_of)); db.flush(); return None

TABLES={'collar':Collar,'survey':Survey,'interval':Interval,'orientation':Orientation,'sample':Sample,'assay':Assay,
        'density':DensityMeasurement,'structure':GeologicalStructure,'ert_survey':GeophysicalSurvey,
        'ert_electrode':ERTElectrode,'ert_measurement':ERTMeasurement}
_COPY={
 'sample':('sample_type','lat','lon','elevation_m','gps_accuracy_m','lithology','description','location_method'),
 'assay':('value_num','unit','lab_name','certificate_ref','method','detection_limit','qa_role','certified_value','tolerance_pct','batch_id','below_detection'),
 'collar':('kind','lat','lon','elevation_m','depth_m','gps_accuracy_m','elevation_source'),
 'survey':('depth_m','azimuth_deg','dip_deg'),
 'interval':('from_m','to_m','kind','value_num','value_text','unit','qa_role','batch_id','detection_limit',
             'below_detection','certified_value','tolerance_pct','duplicate_of_interval_uuid'),
 'orientation':('lat','lon','strike_deg','dip_deg','kind'),
 'density':('sample_id','hole_id','lat','lon','depth_m','density_t_m3','specific_gravity','method','domain','quality','provenance'),
 'structure':('kind','lat','lon','elevation_m','strike_deg','dip_deg','dip_direction_deg','confidence','domain','provenance','measurement_note','gps_accuracy_m','measurement_at_utc','measurement_method'),
 'ert_survey':('survey_id','method','array_type','electrode_spacing_m','lat','lon','datum','field_metadata_json'),
 'ert_electrode':('survey_id','electrode_index','electrode_id','easting','northing','elevation_m','quality'),
 'ert_measurement':('survey_id','sequence','a_index','b_index','m_index','n_index','electrode_a','electrode_b','electrode_m','electrode_n','current_a','voltage_v','apparent_resistivity_ohm_m','quality'),
}
def reproject(db,pid,record_type,record_uuid,payload):
 """Apply an accepted replacement payload to the typed table row (what analysis actually reads).

 Returns an error message, or None on success. Identity fields (sample_id / hole_id) cannot change
 because assays, photos, surveys and intervals refer to them by value.
 """
 M=SCHEMAS.get(record_type)
 if not M: return None
 try: d=M.model_validate(payload)
 except ValidationError as e: return 'Payload mpya si halali: '+'; '.join(f"{'.'.join(map(str,x['loc']))}: {x['msg']}" for x in e.errors()[:3])
 row=db.query(TABLES[record_type]).filter_by(project_id=pid,record_uuid=record_uuid).first()
 if row is None: return 'Rekodi hii haina projection ya kuchambuliwa; haiwezi kubadilishwa'
 if record_type=='sample':
  if d.sample_id.strip().upper()!=row.sample_id: return 'Namba ya sampuli haiwezi kubadilishwa; kataa mabadiliko na uunde sampuli mpya'
 elif record_type=='assay':
  sid=d.sample_id.strip().upper()
  if sid!=row.sample_id: return 'Namba ya sampuli ya assay haiwezi kubadilishwa'
  if d.qa_role=='duplicate':
   other=d.duplicate_of_sample_id.strip().upper()
   if other==sid: return 'Duplicate haiwezi kujirejelea yenyewe'
   if not db.query(Sample).filter_by(project_id=pid,sample_id=other).first(): return 'Sampuli ya kulinganisha duplicate haipo'
  row.duplicate_of_sample_id=d.duplicate_of_sample_id.strip().upper() if d.duplicate_of_sample_id else None
 elif record_type=='density':
  d.sample_id=d.sample_id.strip().upper() if d.sample_id else None
  d.hole_id=d.hole_id.strip().upper() if d.hole_id else None
  d.domain=d.domain.strip().upper() if d.domain else None
 elif record_type=='structure':
  d.domain=d.domain.strip().upper() if d.domain else None
 elif record_type=='ert_survey':
  d.survey_id=d.survey_id.strip().upper()
 elif record_type=='ert_electrode':
  d.survey_id=d.survey_id.strip().upper()
 elif record_type=='ert_measurement':
  d.survey_id=d.survey_id.strip().upper()
 elif record_type in ('collar','survey','interval'):
  if d.hole_id.strip().upper()!=row.hole_id: return 'Namba ya shimo haiwezi kubadilishwa; kataa mabadiliko na uunde rekodi mpya'
  if record_type=='collar':
   deepest=max([s.depth_m for s in db.query(Survey).filter_by(project_id=pid,hole_id=row.hole_id)]+[i.to_m for i in db.query(Interval).filter_by(project_id=pid,hole_id=row.hole_id)]+[0.0])
   if d.depth_m+1e-6<deepest: return 'Urefu mpya wa shimo ni mdogo kuliko survey/interval zilizopo'
  else:
   c=db.query(Collar).filter_by(project_id=pid,hole_id=row.hole_id).first()
   if not c: return 'Collar ya shimo haipo'
   end=d.depth_m if record_type=='survey' else d.to_m
   if end>c.depth_m+1e-6: return 'Kina kinazidi urefu wa shimo'
   if record_type=='interval' and (d.kind=='lithology' or d.qa_role=='primary'):
    overlaps=db.query(Interval).filter(and_(Interval.project_id==pid,Interval.hole_id==row.hole_id,
        Interval.kind==d.kind,Interval.id!=row.id,Interval.from_m<d.to_m,Interval.to_m>d.from_m))
    if d.kind=='assay': overlaps=overlaps.filter(Interval.qa_role=='primary')
    if overlaps.first(): return 'Vipande vya aina moja vinagongana'
   if record_type=='interval' and d.duplicate_of_interval_uuid:
    reference=db.query(Interval).filter_by(project_id=pid,record_uuid=d.duplicate_of_interval_uuid,kind='assay',qa_role='primary').first()
    if not reference: return 'Assay interval ya kulinganisha duplicate haipo'
    if reference.unit!=d.unit: return 'Duplicate na assay ya kulinganisha lazima zitumie unit moja'
    if reference.record_uuid==row.record_uuid: return 'Duplicate haiwezi kujirejelea yenyewe'
    if reference.hole_id!=row.hole_id or abs(reference.from_m-d.from_m)>1e-6 or abs(reference.to_m-d.to_m)>1e-6: return 'Duplicate lazima irejee assay interval ileile ya shimo/kina'
   if record_type=='interval':
    d.batch_id=d.batch_id.strip().upper() if d.batch_id else None
 for name in _COPY[record_type]:
  if record_type=='ert_survey' and name=='field_metadata_json':
   setattr(row,name,json.dumps(d.field_metadata,sort_keys=True) if d.field_metadata else None)
  else:
   setattr(row,name,getattr(d,name))
 db.flush(); return None
