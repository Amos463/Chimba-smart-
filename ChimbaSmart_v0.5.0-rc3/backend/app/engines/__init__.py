"""Engine registry: implemented adapters only; geological outputs remain exploratory."""
import importlib.util as iu
import numpy as np
from .. import geo
from .resource import (estimate_blocks, derive_gempy_contacts, order_surfaces, derive_orientations, resolve_orientations,
                       derive_loop_inputs, nearest_distance_grid, default_mask_distance, mask_grid)

DISCLAIMER = 'Makadirio ya uchunguzi tu; si uthibitisho wa rasilimali wala ripoti ya JORC/NI 43-101.'

def idw_grid(xy,z,xs,ys,power):
    """Vectorised inverse-distance-weighted grid (one numpy pass per row of cells)."""
    out=[]
    for y in ys:
        d=np.hypot(xy[:,0][None,:]-xs[:,None],(xy[:,1]-y)[None,:])
        exact=d<1e-9
        w=1.0/np.maximum(d,1e-9)**power
        values=(w*z[None,:]).sum(axis=1)/w.sum(axis=1)
        has=exact.any(axis=1)
        if has.any(): values[has]=z[np.argmax(exact[has],axis=1)]
        out.append([round(float(v),6) for v in values])
    return out

class Engine:
    name='base'; version='0'; requires=None; adapter_ready=False; warnings=[]
    @property
    def library_installed(self):
        return self.requires is None or iu.find_spec(self.requires) is not None
    def validate(self, ds): return []
    def run(self, ds, params): raise NotImplementedError

def _graded(ds, sample_type=None):
    return [s for s in ds['samples'] if s.get('grade') is not None and s.get('assay_unit')=='g/t' and (sample_type is None or s.get('kind')==sample_type)]

def _blocked_count(ds,sample_type=None):
    counts=ds.get('processing_counts',{})
    if sample_type:
        return counts.get('qa_blocked_sample_counts_by_type',{}).get(sample_type,0)
    return counts.get('qa_blocked_sample_count',0)

def _select_type(ds, sample_type=None):
    rows=_graded(ds)
    types=sorted({r.get('kind') for r in rows if r.get('kind')})
    if sample_type:
        return sample_type, _graded(ds, sample_type), types, False
    if len(types)<=1:
        chosen=types[0] if types else None
        return chosen, _graded(ds, chosen), types, False
    counts={k:len(_graded(ds,k)) for k in types}
    largest=max(counts.values())
    winners=[k for k,v in counts.items() if v==largest]
    if len(winners)!=1:
        return None, [], types, True
    chosen=winners[0]
    return chosen, _graded(ds,chosen), types, False

def quick(ds, sample_type=None):
    chosen, rows, types, ambiguous = _select_type(ds,sample_type)
    if ambiguous:
        tr={'ok':False,'n':0,'msg':'Aina zaidi ya moja zina idadi sawa ya assay; chagua aina ya sampuli kabla ya trend.'}
    else:
        tr=geo.trend([(x['e'],x['n']) for x in rows],[x['grade'] for x in rows])
    tr['sample_type']=chosen
    tr['available_sample_types']=types
    tr['qa_blocked_sample_count']=ds.get('processing_counts',{}).get('qa_blocked_sample_count',0)
    tr['qa_blocked_sample_count_for_type']=_blocked_count(ds,chosen)
    tr['below_detection_imputed_count']=ds.get('processing_counts',{}).get('below_detection_imputed_count',0)
    tr['warnings']=list(ds.get('processing_warnings',[]))
    tr['input_sample_points']=[
        {'sample_id':x['sample_id'],'e':x['e'],'n':x['n'],'grade_gpt':x['grade'],'gps_accuracy_m':x.get('gps_accuracy_m')}
        for x in rows
    ]
    if tr.get('ok'):
        tr['direction']=geo.compass(tr['bearing'])
    if any(x.get('assay_status')=='conflicting_or_multiple_assays' for x in ds['samples']):
        tr['assay_warning']='Sampuli zenye assay nyingi zinazotofautiana zimeondolewa kwenye trend; chagua/idhinisha assay kuu.'
    surveyed=[x for x in ds['orientations'] if x.get('kind')=='surveyed']
    chosen_orientation=surveyed if surveyed else ds['orientations']
    vals=[(x['strike_deg'],x['dip_deg']) for x in chosen_orientation]
    try: plane=geo.mean_orientation(vals) if vals else None
    except ValueError as exc:
        plane=None; tr['orientation_warning']=str(exc)
    if plane: plane['source_kind']='surveyed' if surveyed else 'phone_or_compass_low_confidence'
    return tr,plane

class Trend2D(Engine):
    name='trend2d'; version='1.3'; adapter_ready=True
    def validate(self,ds):
        errors=[]
        chosen,rows,types,ambiguous=_select_type(ds,ds.get('_sample_type'))
        if ambiguous: errors.append('Chagua sample_type; aina kadhaa zina idadi sawa')
        if _blocked_count(ds,chosen) and len(rows)<4:
            errors.append('QA/QC ya batch husika imezuia baadhi ya grades; chagua sampuli zinazostahili au rekebisha QA/QC')
        if len(rows)<4: errors.append('Zinahitajika sampuli huru 4+ za aina moja zenye assay ya g/t')
        elif not ambiguous:
            result=geo.trend([(row['e'],row['n']) for row in rows],[row['grade'] for row in rows])
            if not result.get('ok'): errors.append(result.get('msg','Trend haiwezi kukadiriwa kwa data hii'))
        return errors
    def run(self,ds,p):
        tr=quick(ds,p.get('sample_type'))[0]
        surface=tr.get('trend_surface') or {}
        return {'trend':tr,'x':surface.get('x',[]),'y':surface.get('y',[]),
                'values':surface.get('values',[]),'crs':ds['crs'],'input_hash':ds['input_hash'],
                'scope':'surface_samples_only','processing_counts':ds.get('processing_counts',{}),
                'warnings':list(self.warnings)+ds.get('processing_warnings',[])}

class OrientationMean(Engine):
    name='orientation'; version='1.1'; adapter_ready=True
    def validate(self,ds): return [] if ds['orientations'] else ['Hakuna vipimo vya strike/dip']
    def run(self,ds,p): return {'plane':quick(ds)[1],'warning':'Vipimo vya simu ni vya makadirio; thibitisha kwa kifaa cha kitaalamu.'}

class IDW(Engine):
    name='idw'; version='1.1'; adapter_ready=True
    warnings=['IDW ni interpolation ya uchunguzi; si kriging wala makadirio ya rasilimali.']
    def validate(self,ds):
        errors=[]
        chosen,rows,types,ambiguous=_select_type(ds,ds.get('_sample_type'))
        if ambiguous: errors.append('Chagua sample_type; aina kadhaa zina idadi sawa')
        if _blocked_count(ds,chosen) and len(rows)<3:
            errors.append('QA/QC ya batch husika imezuia baadhi ya grades; chagua sampuli zinazostahili au rekebisha QA/QC')
        if len(rows)<3: errors.append('IDW inahitaji sampuli 3+ za aina moja zenye assay ya g/t')
        if len({(r['e'],r['n']) for r in rows})<3: errors.append('IDW inahitaji maeneo 3 tofauti')
        return errors
    def run(self,ds,p):
        sample_type,pts,_,ambiguous=_select_type(ds,p.get('sample_type'))
        if ambiguous or len(pts)<3 or len({(x['e'],x['n']) for x in pts})<3: raise ValueError('IDW inahitaji pointi 3 tofauti za eneo katika aina moja ya sampuli')
        power=float(p.get('power',2)); size=int(p.get('grid_size',30))
        if not 0.5<=power<=5 or not 5<=size<=100: raise ValueError('power 0.5..5; grid_size 5..100')
        xy=np.array([[x['e'],x['n']] for x in pts],float); z=np.array([x['grade'] for x in pts],float)
        xs=np.linspace(xy[:,0].min(),xy[:,0].max(),size); ys=np.linspace(xy[:,1].min(),xy[:,1].max(),size)
        out=idw_grid(xy,z,xs,ys,power)
        max_d=float(p.get('max_distance_m') or default_mask_distance(xy))
        out,masked=mask_grid(out,nearest_distance_grid(xy,xs,ys),max_d)
        extra=[f'Maeneo yaliyo zaidi ya {max_d:.0f} m kutoka sampuli yoyote ({masked} cells) yameachwa wazi: hayo ni extrapolation, si interpolation.'] if masked else []
        return {'method':'IDW','power':power,'sample_type':sample_type,'crs':ds['crs'],'x':xs.tolist(),'y':ys.tolist(),'values':out,'masked_cells':masked,'max_distance_m':max_d,'sample_count':len(pts),
                'sample_points':[{'sample_id':x['sample_id'],'e':x['e'],'n':x['n'],'grade_gpt':x['grade'],'gps_accuracy_m':x.get('gps_accuracy_m')} for x in pts],
                'input_hash':ds['input_hash'],'processing_counts':ds.get('processing_counts',{}),'warnings':list(self.warnings)+extra+ds.get('processing_warnings',[])}

class DownholeComposite(Engine):
    name='downhole_composite'; version='1.0'; adapter_ready=True
    warnings=['Composites ni maandalizi ya assay intervals; hazifanyi desurveying wala domain estimation.']
    def validate(self,ds):
        a=[i for i in ds['intervals'] if i['kind']=='assay' and i.get('value_num') is not None]
        return [] if a else ['Hakuna assay intervals za downhole za ku-composite']
    def run(self,ds,p):
        length=float(p.get('composite_length_m',1.0)); coverage=float(p.get('minimum_coverage',0.8))
        if not 0.1<=length<=10: raise ValueError('composite_length_m lazima iwe 0.1..10')
        if not 0<=coverage<=1: raise ValueError('minimum_coverage lazima iwe 0..1')
        groups={}
        for item in ds['intervals']:
            if (item['kind']=='assay' and item.get('value_num') is not None
                    and item.get('qa_role','primary')=='primary'
                    and item.get('qa_status')!='blocked'
                    and not item.get('below_detection',False)):
                groups.setdefault(item['hole_id'],[]).append(item)
        out=[]
        for hole,items in groups.items():
            units={x.get('unit','g/t') for x in items}
            if len(units)!=1: raise ValueError(f'Units tofauti ndani ya shimo {hole}; usichanganye bila conversion')
            unit=next(iter(units)); start=min(x['from_m'] for x in items); end=max(x['to_m'] for x in items)
            while start<end-1e-9:
                stop=min(start+length,end); weighted=covered=0.0
                for x in items:
                    overlap=max(0.0,min(stop,x['to_m'])-max(start,x['from_m']))
                    if overlap: weighted+=overlap*x['value_num']; covered+=overlap
                ratio=covered/(stop-start)
                grade=weighted/covered if covered>0 and ratio>=coverage else None
                out.append({'hole_id':hole,'from_m':round(start,4),'to_m':round(stop,4),'length_m':round(stop-start,4),'covered_m':round(covered,4),'coverage':round(ratio,4),'grade':grade,'unit':unit})
                start=stop
        original=[
            {'hole_id':x['hole_id'],'from_m':x['from_m'],'to_m':x['to_m'],'grade':x['value_num'],'unit':x['unit'],
             'qa_status':x.get('qa_status'),'qa_role':x.get('qa_role'),'record_uuid':x.get('record_uuid')}
            for x in ds['intervals'] if x['kind']=='assay'
        ]
        return {'method':'length_weighted_downhole_compositing','composite_length_m':length,'minimum_coverage':coverage,
                'composites':out,'original_intervals':original,'input_hash':ds['input_hash'],'crs':ds['crs'],'warnings':list(ds.get('processing_warnings',[]))}

class PyKrige(Engine):
    name='pykrige'; version='1.1'; requires='pykrige'; adapter_ready=True
    warnings=['Kriging inahitaji uchaguzi na uthibitishaji wa variogram; matokeo si resource estimate.']
    def validate(self,ds):
        errors=[]
        chosen,rows,types,ambiguous=_select_type(ds,ds.get('_sample_type'))
        if ambiguous: errors.append('Chagua sample_type; aina kadhaa zina idadi sawa')
        if _blocked_count(ds,chosen) and len(rows)<5:
            errors.append('QA/QC ya batch husika imezuia baadhi ya grades; chagua sampuli zinazostahili au rekebisha QA/QC')
        if len(rows)<5: errors.append('Ordinary kriging inahitaji sampuli 5+ za aina moja zenye assay ya g/t')
        if len({(r['e'],r['n']) for r in rows})<5: errors.append('Kriging inahitaji maeneo 5 tofauti')
        return errors
    def run(self,ds,p):
        from pykrige.ok import OrdinaryKriging
        sample_type,pts,_,ambiguous=_select_type(ds,p.get('sample_type'))
        if ambiguous or len(pts)<5 or len({(x['e'],x['n']) for x in pts})<5: raise ValueError('Kriging inahitaji pointi 5 tofauti katika aina moja ya sampuli')
        x=[s['e'] for s in pts]; y=[s['n'] for s in pts]; z=[s['grade'] for s in pts]
        model=p.get('variogram_model','spherical')
        if model not in ('linear','power','gaussian','spherical','exponential'): raise ValueError('Variogram model hairuhusiwi')
        size=int(p.get('grid_size',30))
        if not 5<=size<=100: raise ValueError('grid_size 5..100')
        ok=OrdinaryKriging(x,y,z,variogram_model=model,verbose=False,enable_plotting=False)
        gx=np.linspace(min(x),max(x),size); gy=np.linspace(min(y),max(y),size); zgrid,var=ok.execute('grid',gx,gy)
        xy=np.array([[a,b] for a,b in zip(x,y)],float)
        max_d=float(p.get('max_distance_m') or default_mask_distance(xy)); dist=nearest_distance_grid(xy,gx,gy)
        values,masked=mask_grid(np.ma.filled(np.ma.asarray(zgrid,dtype=float),np.nan),dist,max_d)
        variance,_=mask_grid(np.ma.filled(np.ma.asarray(var,dtype=float),np.nan),dist,max_d)
        extra=[]
        if len(pts)<15: extra.append(f'Sampuli {len(pts)} ni chache mno kukadiria variogram kwa uhakika (angalau 15-30 zinapendekezwa); tafsiri kama mwelekeo tu.')
        if masked: extra.append(f'Maeneo yaliyo zaidi ya {max_d:.0f} m kutoka sampuli yoyote ({masked} cells) yameachwa wazi.')
        return {'method':'ordinary_kriging','sample_type':sample_type,'variogram_model':model,'crs':ds['crs'],'x':gx.tolist(),'y':gy.tolist(),'values':values,'variance':variance,'masked_cells':masked,'max_distance_m':max_d,'sample_count':len(pts),
                'sample_points':[{'sample_id':x['sample_id'],'e':x['e'],'n':x['n'],'grade_gpt':x['grade'],'gps_accuracy_m':x.get('gps_accuracy_m')} for x in pts],
                'input_hash':ds['input_hash'],'processing_counts':ds.get('processing_counts',{}),'warnings':list(self.warnings)+extra+ds.get('processing_warnings',[])}

class GemPyModel(Engine):
    name='gempy'; version='2026.0.3'; requires='gempy'; adapter_ready=True
    warnings=['3D implicit model; geological interpretation and competent-person review are required.']
    def validate(self,ds):
        contacts=ds.get('_contacts') or ds.get('contacts') or []
        if len(contacts)<3: return ['GemPy requires at least 3 explicit surface/stratigraphic contacts']
        counts={}
        for contact in contacts:
            name=str(contact.get('name', 'Surface1'))
            counts[name]=counts.get(name,0)+1
        if any(count<3 for count in counts.values()): return ['Kila GemPy surface inahitaji angalau contact points 3']
        extent=ds.get('_gempy_extent') or ds.get('gempy_extent')
        if not (isinstance(extent,list) and len(extent)==6): return ['GemPy requires an explicit 6-value model extent']
        return []
    def run(self,ds,p):
        import gempy as gp
        import numpy as np
        from gempy_engine.core.data.stack_relation_type import StackRelationType
        contacts=p.get('contacts') or ds.get('_contacts') or ds.get('contacts') or []
        extent=p.get('extent') or ds.get('_gempy_extent') or ds.get('gempy_extent')
        resolution=p.get('resolution',[20,20,20])
        if len(contacts)<3 or not (isinstance(extent,list) and len(extent)==6): raise ValueError('GemPy requires contacts and a 6-value extent')
        if not (isinstance(resolution,list) and len(resolution)==3 and all(isinstance(v,int) and 5<=v<=60 for v in resolution)): raise ValueError('GemPy resolution must contain three integers from 5..60')
        contacts=[{**c,'name':str(c.get('name',p.get('surface_name','Surface1'))).strip()} for c in contacts]
        names=np.array([c['name'] for c in contacts])
        surface_names=order_surfaces(contacts,p.get('surface_order'))
        if len(contacts)>5000: raise ValueError('GemPy contacts zimezidi 5,000; gawanya model katika eneo dogo')
        if not surface_names or len(surface_names)>12 or any(not n for n in surface_names):
            raise ValueError('GemPy requires 1..12 named surfaces per structural group')
        orientations=p.get('orientations') or ds.get('_gempy_orientations') or []
        orientations_derived=False; orientation_notes=[]; field_orientation_count=0
        if not orientations:
            orientations,orientation_notes,derived_surfaces=resolve_orientations(contacts,ds.get('orientations',[]),float(p.get('orientation_max_distance_m',250.0)))
            orientations_derived=bool(derived_surfaces); field_orientation_count=sum(1 for o in orientations if o.get('source')=='field')
        palette=['#015482','#c65d32','#4f8b57','#8a62a8','#c49a27','#327f87','#a34b71','#687b42','#6f6f6f','#b56b31','#4462a3','#8c7b65']
        elements=[]
        for index,name in enumerate(surface_names):
            selected=[c for c,n in zip(contacts,names) if n==name]
            if len(selected)<3: raise ValueError(f'GemPy surface {name} needs at least 3 contact points')
            x=np.array([float(c['x']) for c in selected],dtype=float)
            y=np.array([float(c['y']) for c in selected],dtype=float)
            z=np.array([float(c['z']) for c in selected],dtype=float)
            orient=[o for o in orientations if str(o.get('name',surface_names[0] if len(surface_names)==1 else '')).strip()==name]
            if orient:
                ox=np.array([float(o['x']) for o in orient],dtype=float)
                oy=np.array([float(o['y']) for o in orient],dtype=float)
                oz=np.array([float(o['z']) for o in orient],dtype=float)
                gx=np.array([float(o.get('pole_gx',0)) for o in orient],dtype=float)
                gy=np.array([float(o.get('pole_gy',0)) for o in orient],dtype=float)
                gz=np.array([float(o.get('pole_gz',1)) for o in orient],dtype=float)
                orientation_table=gp.data.OrientationsTable.from_arrays(ox,oy,oz,gx,gy,gz,names=name)
            else:
                orientation_table=gp.data.OrientationsTable.initialize_empty()
            elements.append(gp.data.StructuralElement(
                name=name,
                surface_points=gp.data.SurfacePointsTable.from_arrays(x,y,z,names=name),
                orientations=orientation_table,
                color=palette[index],
            ))
        group=gp.data.StructuralGroup(name=p.get('structural_group','StratSeries'),elements=elements,structural_relation=StackRelationType.ERODE)
        frame=gp.data.StructuralFrame([group],gp.data.ColorsGenerator())
        model=gp.create_geomodel(project_name=p.get('project_name','ChimbaSmart'),extent=extent,resolution=resolution,structural_frame=frame)
        model.update_transform(gp.data.GlobalAnisotropy.NONE)
        solutions=gp.compute_model(model)
        meshes=[]
        total_vertices=total_triangles=0
        raw_meshes=getattr(solutions,'dc_meshes',None) or []
        for index,mesh in enumerate(raw_meshes):
            vertices=np.asarray(mesh.vertices,dtype=float)
            triangles=np.asarray(mesh.edges,dtype=int)
            if vertices.ndim!=2 or vertices.shape[1]!=3 or triangles.ndim!=2 or triangles.shape[1]!=3:
                continue
            total_vertices+=len(vertices); total_triangles+=len(triangles)
            if total_vertices>100000 or total_triangles>200000:
                raise ValueError('GemPy surface meshes zimezidi ukubwa wa export; punguza resolution au gawanya model')
            transform=getattr(model,'input_transform',None)
            if transform is not None and hasattr(transform,'apply_inverse'):
                vertices=np.asarray(transform.apply_inverse(vertices),dtype=float)
            meshes.append({'surface_name':surface_names[min(index,len(surface_names)-1)],'vertices':vertices.tolist(),'triangles':triangles.tolist()})
        if not meshes:
            raise RuntimeError('GemPy computation imekamilika lakini haikutoa dual-contouring surface meshes')
        extra_warnings=[]
        extra_warnings.extend(orientation_notes)
        if field_orientation_count:
            extra_warnings.append(f'Vipimo vya strike/dip vya shambani {field_orientation_count} vimetumika kama orientations za mfano (elevation kutoka contacts za karibu).')
        if len(raw_meshes)!=len(surface_names):
            extra_warnings.append(f'Idadi ya meshes ({len(raw_meshes)}) hailingani na surfaces ({len(surface_names)}); majina ya surfaces yanaweza kuwa si sahihi.')
        extra_warnings.append('Mpangilio wa surfaces (juu→chini) umekadiriwa kutoka wastani wa elevation (mfuatano wima usio na mikunjo); tumia surface_order kwa jiolojia tata.')
        return {
            'method':'gempy_implicit_3d_surfaces',
            'engine':'gempy','engine_version':'2026.0.3',
            'surface_name':surface_names[0] if len(surface_names)==1 else None,
            'surface_names':surface_names,'surface_meshes':meshes,
            'surface_mesh_count':len(meshes),'extent':extent,'resolution':resolution,
            'crs':ds['crs'],'input_hash':ds['input_hash'],
            'surface_order':surface_names,'orientations_derived':orientations_derived,'field_orientation_count':field_orientation_count,
            'warnings':list(self.warnings)+extra_warnings+['Mesh vertices zimebadilishwa kurudi kwenye model coordinates; hakiki CRS na vertical datum kabla ya matumizi.'],
        }

class LoopStructuralModel(Engine):
    name='loopstructural'; version='1.12.0'; requires='LoopStructural'; adapter_ready=True
    warnings=['Implicit model; orientation and topology assumptions require geological review.']
    def validate(self,ds):
        constraints=ds.get('_loop_constraints') or ds.get('loop_constraints') or []
        extent=ds.get('_loop_extent') or ds.get('loop_extent')
        if len(constraints)<3: return ['LoopStructural requires at least 3 XYZ orientation/constraint points']
        if not (isinstance(extent,list) and len(extent)==2 and all(isinstance(p,(list,tuple,np.ndarray)) and len(p)==3 for p in extent)): return ['LoopStructural requires origin and maximum 3D bounds']
        return []
    def run(self,ds,p):
        import pandas as pd
        from LoopStructural import GeologicalModel
        constraints=p.get('constraints') or ds.get('_loop_constraints') or ds.get('loop_constraints') or []
        extent=p.get('extent') or ds.get('_loop_extent') or ds.get('loop_extent')
        if len(constraints)<3: raise ValueError('LoopStructural requires at least 3 constraints')
        if not (isinstance(extent,list) and len(extent)==2): raise ValueError('LoopStructural requires origin and maximum bounds')
        rows=[]
        for c in constraints:
            row={'X':float(c['x']),'Y':float(c['y']),'Z':float(c['z']),'feature_name':str(c.get('feature_name','strati'))}
            has_gradient=any(k in c for k in ('nx','ny','nz'))
            if has_gradient or c.get('val') is None:
                row.update({'nx':float(c.get('nx',0)),'ny':float(c.get('ny',0)),'nz':float(c.get('nz',1))})   # legacy: gradient-only constraint
            if c.get('val') is not None: row['val']=float(c['val'])          # value constraint (e.g. a mapped contact)
            rows.append(row)
        df=pd.DataFrame(rows)
        feature_name=p.get('feature_name','strati')
        origin=np.asarray(extent[0],dtype=float); maximum=np.asarray(extent[1],dtype=float)
        model=GeologicalModel(origin,maximum)
        model.set_model_data(df)
        feature=model.create_and_add_foliation(feature_name,data=df,nelements=int(p.get('nelements',10000)))
        if feature is None: raise RuntimeError('LoopStructural did not create the requested geological feature')
        grid_size=int(p.get('grid_size',20))
        if not 5<=grid_size<=50: raise ValueError('LoopStructural grid_size must be 5..50')
        xs=np.linspace(origin[0],maximum[0],grid_size); ys=np.linspace(origin[1],maximum[1],grid_size); zs=np.linspace(origin[2],maximum[2],grid_size)
        xx,yy,zz=np.meshgrid(xs,ys,zs,indexing='ij')
        xyz=np.column_stack((xx.ravel(),yy.ravel(),zz.ravel()))
        values=model.evaluate_feature_value(feature_name,xyz,scale=False)
        values=np.asarray(values,dtype=float).reshape((grid_size,grid_size,grid_size))
        finite=np.isfinite(values)
        if not bool(finite.any()): raise RuntimeError('LoopStructural returned no finite model values')
        surface_meshes=[]
        total_vertices=total_triangles=0
        surface_extractor=getattr(feature,'surfaces',None)
        if callable(surface_extractor):
            levels=sorted({float(c['val']) for c in constraints if c.get('val') is not None})
            if not levels:
                levels=[0.0]
            for level in levels:
                for surface in surface_extractor(value=level) or []:
                    vertices=np.asarray(surface.vertices,dtype=float)
                    triangles=np.asarray(surface.triangles,dtype=int)
                    if vertices.ndim==2 and vertices.shape[1]==3 and triangles.ndim==2 and triangles.shape[1]==3:
                        total_vertices+=len(vertices); total_triangles+=len(triangles)
                        if total_vertices>100000 or total_triangles>200000:
                            raise ValueError('LoopStructural surface meshes zimezidi ukubwa wa export; punguza nelements')
                        surface_meshes.append({
                            'surface_name':feature_name,
                            'isovalue':level,
                            'vertices':vertices.tolist(),
                            'triangles':triangles.tolist(),
                        })
        warnings=list(self.warnings)
        if not surface_meshes:
            warnings.append('LoopStructural scalar field ipo lakini isosurface mesh haikutolewa; viewer haiwezi kuonyesha uso huu kama mesh.')
        return {
            'method':'loopstructural_implicit_foliation','engine':'LoopStructural','engine_version':'1.12.0',
            'feature_name':feature_name,'extent':[origin.tolist(),maximum.tolist()],
            'grid_size':grid_size,'x':xs.tolist(),'y':ys.tolist(),'z':zs.tolist(),
            'crs':ds['crs'],'input_hash':ds['input_hash'],
            'values':[[[float(value) if np.isfinite(value) else None for value in row] for row in plane] for plane in values],
            'surface_meshes':surface_meshes,'surface_mesh_count':len(surface_meshes),
            'finite_value_count':int(finite.sum()),'no_data_value_count':int(values.size-finite.sum()),'warnings':warnings,
        }

class PyGIMLiERT(Engine):
    name='pygimli'; version='1.6.1'; requires='pygimli'; adapter_ready=True
    warnings=['pyGIMLi output requires explicit electrode geometry, measurement provenance and geophysical interpretation.']
    @staticmethod
    def _profile_coordinates(electrodes,spacing_m=None):
        coordinates=np.asarray(electrodes,dtype=float)
        horizontal=coordinates[:,:2]
        direction=horizontal[-1]-horizontal[0]
        length=float(np.linalg.norm(direction))
        if length<=0:
            raise ValueError('ERT electrode profile needs distinct first and last horizontal coordinates')
        direction/=length
        cross_track=np.abs((horizontal-horizontal[0])@np.array([-direction[1],direction[0]]))
        tolerance=max(0.5,0.1*float(spacing_m)) if spacing_m else 0.5
        if np.max(cross_track)>tolerance:
            raise ValueError('2D pyGIMLi inversion requires electrodes on one approximately straight profile; use a 3D ERT engine for non-linear arrays')
        profile=np.column_stack((
            (horizontal-horizontal[0])@direction,
            coordinates[:,2]-float(np.max(coordinates[:,2])),
        ))
        return profile,direction
    def validate(self,ds):
        electrodes=ds.get('_geophysics_electrodes') or ds.get('geophysics_electrodes') or []
        measurements=ds.get('_geophysics_measurements') or ds.get('geophysics_measurements') or []
        errors=[]
        if len(electrodes)<4: errors.append('pyGIMLi ERT requires at least 4 electrodes')
        if len(measurements)<1: errors.append('pyGIMLi ERT requires at least 1 four-point measurement')
        for index,electrode in enumerate(electrodes):
            if not isinstance(electrode,(list,tuple)) or len(electrode)!=3:
                errors.append(f'Electrode {index} must be [easting, northing, elevation]')
                continue
            try: coordinates=np.asarray(electrode,dtype=float)
            except (TypeError,ValueError): errors.append(f'Electrode {index} coordinates must be numeric'); continue
            if not np.isfinite(coordinates).all(): errors.append(f'Electrode {index} coordinates must be finite')
        coordinate_array=None
        if len(electrodes)>=4 and not any('Electrode ' in error for error in errors):
            coordinate_array=np.asarray(electrodes,dtype=float)
        if coordinate_array is not None:
            spacing=(ds.get('ert_survey_metadata') or {}).get('electrode_spacing_m')
            try: self._profile_coordinates(coordinate_array,spacing)
            except ValueError as error: errors.append(str(error))
        seen=set()
        for index,measurement in enumerate(measurements):
            if ds.get('_ert_analysis_type')=='inversion' and measurement.get('quality','good')!='good':
                errors.append(f'Measurement {index} quality must be good before inversion')
            indices=[measurement.get(k) for k in ('a','b','m','n')]
            if any(value is None for value in indices) or len(set(indices))!=4:
                errors.append(f'Measurement {index} requires four distinct A/B/M/N indices')
                continue
            if any(not isinstance(value,int) or value<0 or value>=len(electrodes) for value in indices):
                errors.append(f'Measurement {index} electrode index out of range')
                continue
            if coordinate_array is not None and (
                    np.linalg.norm(coordinate_array[indices[0]]-coordinate_array[indices[1]])<=0
                    or np.linalg.norm(coordinate_array[indices[2]]-coordinate_array[indices[3]])<=0):
                errors.append(f'Measurement {index} current/potential electrode pairs must have non-zero spacing')
            config=tuple(indices)
            if config in seen: errors.append(f'Measurement {index} duplicates an A/B/M/N configuration')
            seen.add(config)
            rhoa=measurement.get('rhoa')
            try: valid_rhoa=rhoa is not None and np.isfinite(float(rhoa)) and float(rhoa)>0
            except (TypeError,ValueError): valid_rhoa=False
            if ds.get('_ert_analysis_type')=='inversion' and not valid_rhoa:
                errors.append(f'Measurement {index} requires positive finite measured apparent resistivity')
            elif rhoa is not None and not valid_rhoa:
                errors.append(f'Measurement {index} apparent resistivity must be positive and finite')
        if ds.get('crs') is None: errors.append('ERT inversion requires a configured projected CRS')
        if ds.get('_ert_analysis_type')=='inversion' and any(
                quality!='good' for quality in ds.get('_ert_electrode_qualities',[])):
            errors.append('ERT inversion requires electrode quality=good for every electrode')
        if ds.get('ert_survey_metadata'):
            metadata=ds['ert_survey_metadata']
            supported_arrays={'wenner','wenner-schlumberger','schlumberger','dipole-dipole','pole-dipole','pole-pole'}
            if str(metadata.get('array_type') or '').strip().lower() not in supported_arrays:
                errors.append('ERT survey array_type must be a supported named array')
            if not metadata.get('electrode_spacing_m') or metadata['electrode_spacing_m']<=0: errors.append('ERT electrode_spacing_m must be positive')
            if not metadata.get('datum') or metadata['datum']=='unknown': errors.append('ERT elevation datum must be declared')
            spacing=float(metadata.get('electrode_spacing_m') or 0)
            if coordinate_array is not None and spacing>0:
                distances=[float(np.linalg.norm(right-left)) for left,right in zip(coordinate_array,coordinate_array[1:])]
                if any(not np.isfinite(distance) or distance<=0 or abs(distance-spacing)>max(0.05,spacing*0.1)
                       for distance in distances):
                    errors.append('ERT electrode coordinates must follow electrode_spacing_m within 10%')
        return errors
    def run(self,ds,p):
        import pygimli as pg
        from pygimli.physics import ert
        import pygimli.meshtools as mt
        electrodes=p.get('electrodes') or ds.get('_geophysics_electrodes') or ds.get('geophysics_electrodes') or []
        measurements=p.get('measurements') or ds.get('_geophysics_measurements') or ds.get('geophysics_measurements') or []
        if len(electrodes)<4 or len(measurements)<1: raise ValueError('pyGIMLi requires electrodes and measurements')
        metadata=ds.get('ert_survey_metadata') or {}
        profile,direction=self._profile_coordinates(
            electrodes,p.get('electrode_spacing_m') or metadata.get('electrode_spacing_m'))
        coordinates=np.asarray(electrodes,dtype=float)
        origin=coordinates[0]
        top_elevation=float(np.max(coordinates[:,2]))

        def to_projected(points):
            points=np.asarray(points,dtype=float)
            return np.column_stack((
                origin[0]+direction[0]*points[:,0],
                origin[1]+direction[1]*points[:,0],
                top_elevation+points[:,1],
            ))

        scheme=pg.DataContainerERT()
        for electrode in profile:
            scheme.createSensor(tuple(float(v) for v in electrode))
        scheme.resize(len(measurements))
        for field in ('a', 'b', 'm', 'n'):
            values = []
            for measurement in measurements:
                index = int(measurement[field])
                if index < 0 or index >= len(electrodes):
                    raise ValueError(f'{field} electrode index out of range')
                values.append(index)
            scheme.set(field, values)

        profile_width=float(np.max(profile[:,0])-np.min(profile[:,0]))
        padding=max(50.0,profile_width*0.5)
        depth=max(50.0,profile_width)
        world_start=p.get('world_start',[float(np.min(profile[:,0])-padding),float(np.max(profile[:,1]))])
        world_end=p.get('world_end',[float(np.max(profile[:,0])+padding),float(np.min(profile[:,1])-depth)])
        world=mt.createWorld(start=world_start,end=world_end,layers=p.get('layers',[-1,-5]),worldMarker=True)
        for sensor in scheme.sensorPositions(): world.createNode(sensor)
        mesh=mt.createMesh(world,quality=int(p.get('mesh_quality',34)))
        res=p.get('initial_resistivities',[[1,100],[2,100],[3,60]])
        measured_rhoa=[m.get('rhoa') for m in measurements]
        analysis_type=p.get('analysis_type','forward')
        if analysis_type not in ('forward','inversion'):
            raise ValueError('analysis_type lazima iwe forward au inversion')
        if analysis_type=='inversion':
            if any(v is None for v in measured_rhoa):
                raise ValueError('Measured-data inversion requires apparent_resistivity_ohm_m/rhoa for every measurement')
            if any(m.get('quality','good')!='good' for m in measurements):
                raise ValueError('Measured-data inversion uses only measurement quality=good; review or exclude other records explicitly')
            measured=np.asarray(measured_rhoa,dtype=float)
            if not np.isfinite(measured).all() or np.any(measured<=0):
                raise ValueError('Measured apparent resistivity values lazima ziwe finite na zaidi ya sifuri')
            scheme.set('rhoa',measured)
            scheme.set('k',ert.createGeometricFactors(scheme))
            relative_error=float(p.get('relative_error',0.03))
            if not 0 < relative_error <= 0.5:
                raise ValueError('relative_error lazima iwe 0 < error <= 0.5')
            scheme.set('err',np.ones(len(measured),dtype=float)*relative_error)
            manager=ert.ERTManager(scheme,sr=False,verbose=False)
            model=manager.invert(scheme,mesh=mesh,verbose=False,
                                 lam=float(p.get('lambda',20)),
                                 maxIter=int(p.get('max_iterations',10)))
            model_values=np.asarray(model,dtype=float).reshape(-1)
            if not np.isfinite(model_values).all():
                raise RuntimeError('pyGIMLi measured-data inversion returned non-finite model values')
            chi2=float(manager.inv.chi2()) if callable(getattr(manager.inv,'chi2',None)) else None
            relrms=float(manager.inv.relrms()) if callable(getattr(manager.inv,'relrms',None)) else None
            absrms=float(manager.inv.absrms()) if callable(getattr(manager.inv,'absrms',None)) else None
            result_mesh=manager.paraDomain
            nodes=np.asarray(result_mesh.positions(),dtype=float).tolist()
            cell_centres=np.asarray(result_mesh.cellCenters(),dtype=float).tolist()
            return {
                'method':'pygimli_ert_measured_data_inversion','analysis_type':'measured_data_inversion',
                'inversion_supported':True,'engine':'pygimli','engine_version':'1.6.1',
                'electrode_count':len(electrodes),'measurement_count':len(measurements),
                'model_resistivity_ohm_m':model_values.tolist(),
                'mesh_nodes':nodes,'mesh_nodes_projected':to_projected(nodes),
                'mesh_cell_centres':cell_centres,'mesh_cell_centres_projected':to_projected(cell_centres),
                'mesh_cell_count':int(result_mesh.cellCount()),
                'electrode_positions':coordinates.tolist(),'electrode_profile_positions':profile.tolist(),
                'profile_direction_east_north':direction.tolist(),
                'quadrupoles':[{key:m[key] for key in ('a','b','m','n')} for m in measurements],
                'chi2':chi2,'relative_rms_percent':relrms,'absolute_rms_ohm_m':absrms,
                'relative_error':relative_error,'lambda':float(p.get('lambda',20)),
                'measured_rhoa':measured.tolist(),'crs':ds['crs'],'input_hash':ds['input_hash'],
                'warnings':list(self.warnings)+[
                    'Measured-data inversion depends on explicit electrode geometry and error model.',
                    'Review convergence, residuals and geology before interpreting resistivity sections.',
                ],
            }
        forward=ert.simulate(mesh,res=res,scheme=scheme,verbose=False)
        rhoa=np.asarray(forward.get('rhoa').array(),dtype=float)
        if rhoa.size!=len(measurements): raise RuntimeError('pyGIMLi returned an unexpected measurement count')
        return {
            'method':'pygimli_ert_forward_simulation_only','analysis_type':'forward_simulation_only','inversion_supported':False,'engine':'pygimli','engine_version':'1.6.1',
            'electrode_count':len(electrodes),'measurement_count':len(measurements),
            'rhoa':rhoa.tolist(),'electrode_positions':coordinates.tolist(),'electrode_profile_positions':profile.tolist(),
            'quadrupoles':[{key:m[key] for key in ('a','b','m','n')} for m in measurements],
            'crs':ds['crs'],'input_hash':ds['input_hash'],
            'initial_resistivities':res,
            'warnings':list(self.warnings)+['Synthetic forward simulation only; this output is not measured data or an inversion.'],
        }

class ResourceBlockModel(Engine):
    name='resource_block_model'; version='0.1.0'; adapter_ready=True
    warnings=['Exploratory 3D IDW block model; si Mineral Resource/Reserve estimate.']
    def validate(self,ds):
        errors=[]
        holes=[c for c in ds.get('collars',[]) if c.get('kind')=='hole']
        if not holes: errors.append('Resource block model inahitaji drillhole collars (kind=hole)')
        if not ds.get('surveys'): errors.append('Resource block model inahitaji downhole survey stations')
        if not any(i.get('kind')=='assay' and i.get('value_num') is not None for i in ds.get('intervals',[])):
            errors.append('Resource block model inahitaji downhole assay intervals')
        if any(c.get('elevation_m') is None for c in holes):
            errors.append('Collar elevation_m inahitajika kwa 3D desurveying')
        return errors
    def run(self,ds,p):
        return estimate_blocks(ds,p)

class UnavailableAdapter(Engine):
    def __init__(self,name,requires,reason,version='0'): self.name=name; self.requires=requires; self.reason=reason; self.version=version; self.warnings=[reason]
    def validate(self,ds): return [self.reason]

ENGINES={e.name:e for e in (Trend2D(),OrientationMean(),IDW(),DownholeComposite(),PyKrige(),ResourceBlockModel(),GemPyModel(),LoopStructuralModel(),UnavailableAdapter('pygslib','pygslib','Official OpenGeoStat Conda package is Python 3.8-era and its Linux native runtime failed import validation; source build is incompatible with Python 3.12. See docs/SERVER_ENGINE_DEPLOYMENT_REPORT.md.','0.0.0.7.1.1'),PyGIMLiERT())}
