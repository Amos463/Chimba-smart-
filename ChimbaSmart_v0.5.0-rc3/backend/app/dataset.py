"""Build a CRS-explicit, provenance-hashed dataset for processing engines."""
import hashlib,json
from .models import (Collar,Survey,Interval,Orientation,Sample,Assay,QAWaiver,DensityMeasurement,
                     GeologicalStructure,GeophysicalSurvey,ERTElectrode,ERTMeasurement)
from . import geo
def _d(o): return {c.name:getattr(o,c.name) for c in o.__table__.columns if c.name not in ('id','record_uuid','project_id')}

def _batch(value):
 return value.strip().upper() if value and value.strip() else None

def _waives(waivers,control_batch,sample_batches,sample_without_batch):
 return any(
  waiver.batch_id is None
  or (
   not sample_without_batch
   and waiver.batch_id==control_batch
   and control_batch in sample_batches
  )
  for waiver in waivers
 )

def _interval_qaqc(intervals,waivers):
 rows=[dict(row) for row in intervals]
 by_uuid={row['record_uuid']:row for row in rows if row.get('record_uuid')}
 controls=[]; checks=[]
 for row in rows:
  if row.get('kind')!='assay' or row.get('qa_role','primary')=='primary':
   continue
  role=row.get('qa_role')
  status='unresolved'; detail='control fields are incomplete'
  value=row.get('value_num')
  if role=='blank':
   limit=row.get('detection_limit')
   if value is not None and limit is not None:
    status='pass' if value<=limit else 'fail'
    detail=f'blank={value}, detection_limit={limit}'
  elif role=='standard':
   certified=row.get('certified_value')
   if value is not None and certified is not None and certified>0:
    deviation=abs(value-certified)/certified*100
    status='pass' if deviation<=row.get('tolerance_pct',10) else 'fail'
    detail=f'deviation_pct={deviation:.3f}'
  elif role=='duplicate':
   reference=by_uuid.get(row.get('duplicate_of_interval_uuid'))
   if reference and reference.get('qa_role','primary')=='primary' and reference.get('unit')==row.get('unit') and not reference.get('below_detection'):
    reference_value=reference.get('value_num')
    if value is not None and reference_value is not None:
     denominator=(abs(value)+abs(reference_value))/2
     rpd=abs(value-reference_value)/denominator*100 if denominator else 0.0
     status='pass' if rpd<=row.get('tolerance_pct',10) else 'fail'
     detail=f'RPD_pct={rpd:.3f}; reference={reference.get("record_uuid")}'
   else:
    detail='referenced primary assay interval is missing or incompatible'
  check={
   'source':'downhole_interval','record_uuid':row.get('record_uuid'),
   'hole_id':row.get('hole_id'),'role':role,
   'batch_id':_batch(row.get('batch_id')),'status':status,'detail':detail,
  }
  controls.append(check); checks.append(check)
 for row in rows:
  if row.get('kind')!='assay' or row.get('qa_role','primary')!='primary':
   continue
  batch=_batch(row.get('batch_id'))
  relevant=[control for control in controls
            if control['batch_id'] is None or batch is None or control['batch_id']==batch]
  blocking=[control for control in relevant if control['status']!='pass']
  waived=[control for control in blocking if _waives(
   waivers,control['batch_id'],{batch} if batch else set(),batch is None)]
  unwaived=[control for control in blocking if control not in waived]
  if unwaived:
   row['qa_status']='blocked'
  elif waived:
   row['qa_status']='waived'
  elif relevant:
   row['qa_status']='pass'
  else:
   row['qa_status']='not_assessed'
  row['qa_control_record_uuids']=[control['record_uuid'] for control in relevant]
 return rows,checks

def build(db,project):
 pid=project.id; q=lambda M: db.query(M).filter_by(project_id=pid).order_by(M.id).all()
 C,S,I,O,SM,A,D,GS,GE,EE,EM=q(Collar),q(Survey),q(Interval),q(Orientation),q(Sample),q(Assay),q(DensityMeasurement),q(GeologicalStructure),q(GeophysicalSurvey),q(ERTElectrode),q(ERTMeasurement)
 all_waivers=q(QAWaiver)
 active_waivers=[w for w in all_waivers if w.revoked_at is None]
 coords=[(x.lon,x.lat) for x in C]+[(x.lon,x.lat) for x in SM]
 epsg=None
 if coords:
  epsg=f"EPSG:{geo.projected_epsg(sum(x for x,y in coords)/len(coords),sum(y for x,y in coords)/len(coords),project.projected_crs)}"
 elif project.projected_crs and project.projected_crs not in ('auto','arc1960'):
  epsg=project.projected_crs
 def xy(lat,lon): return geo.to_projected(lat,lon,epsg)[:2]
 assays_by={}
 for a in A: assays_by.setdefault(a.sample_id,[]).append(a)
 qa_checks=[]
 for a in A:
  role=a.qa_role or 'primary'
  if role=='primary': continue
  status='not_assessed'; detail=''
  if role=='blank':
   limit=a.detection_limit if a.detection_limit is not None else 0.0
   status='pass' if a.value_num<=limit else 'fail'; detail=f'blank={a.value_num}, limit={limit}'
  elif role=='standard':
   if a.certified_value and a.certified_value>0:
    dev=abs(a.value_num-a.certified_value)/a.certified_value*100
    status='pass' if dev<=a.tolerance_pct else 'fail'; detail=f'deviation_pct={dev:.3f}'
  elif role=='duplicate':
   refs=[x for x in A if x.sample_id==a.duplicate_of_sample_id and (x.qa_role or 'primary')=='primary' and x.unit==a.unit]
   distinct={(x.value_num,x.unit,x.lab_name,x.certificate_ref,x.method) for x in refs}
   if len(distinct)==1 and refs:
    ref=refs[-1]; denom=(abs(a.value_num)+abs(ref.value_num))/2
    rpd=abs(a.value_num-ref.value_num)/denom*100 if denom else 0.0
    status='pass' if rpd<=a.tolerance_pct else 'fail'; detail=f'RPD_pct={rpd:.3f}'
   elif len(distinct)>1: status='not_assessed'; detail='Primary assays nyingi zinapingana; duplicate haiwezi kulinganishwa'
   else: status='pending'; detail='primary assay haijafika'
  qa_checks.append({'sample_id':a.sample_id,'role':role,'batch_id':_batch(a.batch_id),'status':status,'detail':detail,'record_uuid':a.record_uuid})
 interval_rows,interval_qa_checks=_interval_qaqc(
  [{**_d(interval),'record_uuid':interval.record_uuid} for interval in I],active_waivers)
 qa_checks.extend(interval_qa_checks)
 samples=[]
 below_detection_imputed_count=0
 qa_blocked_sample_count=0
 qa_waived_sample_count=0
 for x in SM:
  aa=assays_by.get(x.sample_id,[])
  primary=[a for a in aa if (a.qa_role or 'primary')=='primary']
  valid=[a for a in primary if a.unit=='g/t' and not a.below_detection]
  unique={(a.value_num,a.unit,a.lab_name,a.certificate_ref,a.method) for a in valid}
  latest=valid[-1] if len(unique)==1 and valid and not any(a.below_detection for a in primary) else None
  grade=latest.value_num if latest else None
  grade_basis='reported' if latest else None
  assay_status='no_assay' if not aa else 'qa_control_only' if not primary else 'conflicting_or_multiple_assays'
  if latest:
   assay_status='single_valid'
  elif primary and all(a.below_detection for a in primary):
   if all(a.unit=='g/t' and a.detection_limit is not None for a in primary):
    limits={float(a.detection_limit) for a in primary}
    if len(limits)==1:
     grade=next(iter(limits))/2
     grade_basis='below_detection_half_dl'
     assay_status='below_detection'
     below_detection_imputed_count+=1
    else:
     assay_status='conflicting_detection_limits'
   else:
    assay_status='below_detection_unusable'
  sample_batches={_batch(a.batch_id) for a in primary if _batch(a.batch_id)}
  sample_without_batch=not sample_batches or any(_batch(a.batch_id) is None for a in primary)
  blocking=[]
  for check in qa_checks:
   if check['status']=='pass':
    continue
   control_batch=check['batch_id']
   applies=control_batch is None or sample_without_batch or control_batch in sample_batches
   if applies:
    blocking.append(check)
  unwaived=[check for check in blocking if not _waives(active_waivers,check['batch_id'],sample_batches,sample_without_batch)]
  if unwaived:
   qa_status='blocked'
   qa_blocked_sample_count+=1
   grade=None
   grade_basis=None
  elif blocking:
   qa_status='waived'
   qa_waived_sample_count+=1
  else:
   qa_status='pass' if qa_checks else 'not_assessed'
  e,n=xy(x.lat,x.lon)
  samples.append({
   'sample_id':x.sample_id,'record_uuid':x.record_uuid,'hole_id':x.sample_id,'kind':x.sample_type,
   'lat':x.lat,'lon':x.lon,'e':e,'n':n,'depth':None,'elevation_m':x.elevation_m,
   'gps_accuracy_m':x.gps_accuracy_m,'rock':x.lithology or '', 'description':x.description or '',
   'grade':grade,'grade_basis':grade_basis,'assay_count':len(aa),
   'primary_assay_count':len(primary),'below_detection_count':sum(a.below_detection for a in primary),
   'assay_unit':latest.unit if latest else 'g/t' if grade_basis=='below_detection_half_dl' else None,
   'assay_status':assay_status,'qa_status':qa_status,
   'qa_batch_ids':sorted(sample_batches),
  })
 collars=[]
 for c in C:
  e,n=xy(c.lat,c.lon); collars.append({**_d(c),'e':e,'n':n})
 waiver_rows=[{
  'id':w.id,'batch_id':w.batch_id,'reason':w.reason,'created_by':w.created_by,
  'created_by_username':w.created_by_username,'created_at':w.created_at,
  'revoked_at':w.revoked_at,'revoked_by':w.revoked_by,
 } for w in all_waivers]
 processing_warnings=[]
 if below_detection_imputed_count:
  processing_warnings.append(f'{below_detection_imputed_count} sampuli zenye assays zote chini ya detection limit zimechangiwa kwa DL/2 (sera ya awali; thibitishwa na mwanajiolojia).')
 if qa_blocked_sample_count:
  processing_warnings.append(f'QA/QC imezuia grades za sampuli {qa_blocked_sample_count} kutokana na batch/control zinazohusika.')
 if qa_waived_sample_count:
  processing_warnings.append(f'Waiver ya QA/QC imeruhusu matumizi ya sampuli {qa_waived_sample_count}; angalia sababu na mkaguzi kwenye rekodi za mradi.')
 interval_primaries=[row for row in interval_rows if row.get('kind')=='assay' and row.get('qa_role','primary')=='primary']
 interval_blocked=sum(row.get('qa_status')=='blocked' for row in interval_primaries)
 interval_waived=sum(row.get('qa_status')=='waived' for row in interval_primaries)
 interval_failures=sum(check['status']=='fail' for check in interval_qa_checks)
 interval_unresolved=sum(check['status']=='unresolved' for check in interval_qa_checks)
 if interval_blocked:
  processing_warnings.append(f'QA/QC imezuia {interval_blocked} downhole assay intervals; intervals hizi hazitatumika katika compositing/resource estimation.')
 if interval_waived:
  processing_warnings.append(f'Waiver za QA/QC zimeruhusu {interval_waived} downhole assay intervals; angalia sababu na mkaguzi.')
 if interval_failures or interval_unresolved:
  processing_warnings.append(f'Downhole QA/QC controls: {interval_failures} failed, {interval_unresolved} unresolved; batch zisizotatuliwa zimezuiwa.')
 qa_waivers=[{
  'id':w.id,'batch_id':w.batch_id,'reason':w.reason,'created_by_username':w.created_by_username,
  'created_at':w.created_at,
 } for w in active_waivers]
 orientation_rows=[{**_d(o),'record_uuid':o.record_uuid,'e':xy(o.lat,o.lon)[0],'n':xy(o.lat,o.lon)[1]} for o in O]
 structure_rows=[{
  **_d(structure),'record_uuid':structure.record_uuid,
  'e':xy(structure.lat,structure.lon)[0],'n':xy(structure.lat,structure.lon)[1],
 } for structure in GS]
 engine_orientation_rows=list(orientation_rows)
 for structure in structure_rows:
  if structure.get('strike_deg') is not None and structure.get('dip_deg') is not None:
   engine_orientation_rows.append({
    'lat':structure['lat'],'lon':structure['lon'],'e':structure['e'],'n':structure['n'],
    'strike_deg':structure['strike_deg'],'dip_deg':structure['dip_deg'],
    'kind':'geological_structure','record_uuid':structure['record_uuid'],
    'source_record_uuid':structure['record_uuid'],'source_kind':'structure',
    'structure_kind':structure['kind'],'confidence':structure.get('confidence'),
    'domain':structure.get('domain'),'provenance':structure.get('provenance'),
    'measurement_note':structure.get('measurement_note'),
   })
 raw={
  'crs':epsg,'collars':collars,'surveys':[_d(s) for s in S],'intervals':interval_rows,
  'orientations':engine_orientation_rows,'samples':samples,'assays':[_d(a) for a in A],
  'qa_checks':qa_checks,'qa_waivers':waiver_rows,
  'densities':[_d(density) for density in D],
  'structures':structure_rows,
  'geophysical_surveys':[{**_d(survey),'field_metadata':json.loads(survey.field_metadata_json) if survey.field_metadata_json else None} for survey in GE],
  'ert_electrodes':[_d(electrode) for electrode in EE],
  'ert_measurements':[_d(measurement) for measurement in EM],
  'project_metadata':{
   'project_id':pid,'project_name':project.name,'mine_site_name':project.mine_site_name,
   'country':project.country,'location_name':project.location_name,'projected_crs':project.projected_crs,
   'coordinate_units':project.coordinate_units,'elevation_datum':project.elevation_datum,
   'boundaries':json.loads(project.boundaries_json) if project.boundaries_json else None,
   'geological_metadata':json.loads(project.geological_metadata_json) if project.geological_metadata_json else None,
  },
 }
 h=hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
 counts={
  'sample_count':len(samples),'below_detection_imputed_count':below_detection_imputed_count,
  'qa_blocked_sample_count':qa_blocked_sample_count,'qa_waived_sample_count':qa_waived_sample_count,
  'downhole_assay_interval_count':len(interval_primaries),
  'downhole_assay_interval_blocked_count':interval_blocked,
  'downhole_assay_interval_waived_count':interval_waived,
  'downhole_qaqc_control_failed_count':interval_failures,
  'downhole_qaqc_control_unresolved_count':interval_unresolved,
  'qa_blocked_sample_counts_by_type':{
   kind:sum(1 for sample in samples if sample['kind']==kind and sample['qa_status']=='blocked')
   for kind in sorted({sample['kind'] for sample in samples})
  },
 }
 return {
  **raw,'project_id':pid,'input_hash':h,'processing_warnings':processing_warnings,
  'processing_counts':counts,'active_qa_waivers':qa_waivers,
 }
