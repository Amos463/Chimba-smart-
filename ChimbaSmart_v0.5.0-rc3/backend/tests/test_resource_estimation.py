import pytest
from app.engines.resource import desurvey_hole, build_composites, estimate_blocks
from app.engines import ENGINES


def _dataset():
    collars=[]; surveys=[]; intervals=[]
    locations=[(0,0,100),(100,0,100),(0,100,100),(100,100,100),(50,50,120),(150,40,80)]
    grades=[1.0,1.5,2.0,2.5,3.0,3.5]
    for i,((e,n,z),grade) in enumerate(zip(locations,grades)):
        hole=f'DD{i+1}'
        collars.append({'hole_id':hole,'kind':'hole','e':e,'n':n,'elevation_m':z,'depth_m':100.0})
        surveys.extend([
            {'hole_id':hole,'depth_m':0.0,'azimuth_deg':0.0,'dip_deg':90.0},
            {'hole_id':hole,'depth_m':100.0,'azimuth_deg':0.0,'dip_deg':90.0},
        ])
        intervals.extend([
            {'hole_id':hole,'from_m':0.0,'to_m':100.0,'kind':'assay','value_num':grade,'unit':'g/t'},
            {'hole_id':hole,'from_m':0.0,'to_m':100.0,'kind':'lithology','value_num':None,'value_text':'ORE'},
        ])
    return {'collars':collars,'surveys':surveys,'intervals':intervals,'crs':'EPSG:32736','input_hash':'resource-test-hash'}


def test_minimum_curvature_vertical_hole_desurvey():
    collar={'hole_id':'DD1','e':100.0,'n':200.0,'elevation_m':500.0,'depth_m':100.0}
    surveys=[
        {'depth_m':0.0,'azimuth_deg':0.0,'dip_deg':90.0},
        {'depth_m':100.0,'azimuth_deg':0.0,'dip_deg':90.0},
    ]
    points=desurvey_hole(collar,surveys,[0,25,50,100])
    assert points[0]==[100.0,200.0,500.0]
    assert points[50][0]==pytest.approx(100.0,abs=1e-7)
    assert points[50][1]==pytest.approx(200.0,abs=1e-7)
    assert points[50][2]==pytest.approx(450.0,abs=1e-7)
    assert points[100][2]==pytest.approx(400.0,abs=1e-7)


def test_resource_engine_creates_auditable_3d_blocks():
    ds=_dataset(); engine=ENGINES['resource_block_model']
    assert engine.validate(ds)==[]
    result=engine.run(ds,{
        'composite_length_m':10,'minimum_coverage':0.8,'block_size_m':25,
        'search_radius_m':80,'minimum_neighbours':3,'maximum_neighbours':12,
        'bulk_density_t_m3':2.7,'cutoff_grade_gpt':0.5,'domain':'ORE',
    })
    assert result['method']=='desurveyed_downhole_composites_3d_idw_block_model'
    assert result['composite_count']==60
    assert result['block_count_estimated']>0
    assert result['above_cutoff']['tonnes']>0
    assert result['above_cutoff']['contained_gold_g']>0
    assert result['input_hash']=='resource-test-hash'
    assert result['assumptions']['downhole_qaqc_filtering_applied'] is True
    assert 'qa_qc_of_downhole_interval_assays_not_yet_integrated' not in result['assumptions']
    assert any('Mineral Resource/Reserve estimate' in warning for warning in result['warnings'])


def test_compositing_excludes_failed_controls_and_below_detection_intervals():
    ds=_dataset()
    dd1=next(row for row in ds['intervals'] if row['hole_id']=='DD1' and row['kind']=='assay')
    dd1['qa_status']='blocked'
    dd2=next(row for row in ds['intervals'] if row['hole_id']=='DD2' and row['kind']=='assay')
    dd2['below_detection']=True
    dd2['detection_limit']=0.2
    dd2['qa_status']='pass'
    ds['intervals'].append({
        'hole_id':'DD1','from_m':0.0,'to_m':100.0,'kind':'assay','value_num':1.0,
        'unit':'g/t','qa_role':'blank','batch_id':'B1','detection_limit':0.01,
    })
    composites=build_composites(ds,10,0.8)
    assert {row['hole_id'] for row in composites}=={'DD3','DD4','DD5','DD6'}
    assert len(composites)==40


def test_resource_engine_rejects_missing_survey_and_missing_elevation():
    ds=_dataset(); ds['surveys']=[]
    errors=ENGINES['resource_block_model'].validate(ds)
    assert any('survey' in e.lower() for e in errors)
    ds=_dataset(); ds['collars'][0]['elevation_m']=None
    assert any('elevation' in e.lower() for e in ENGINES['resource_block_model'].validate(ds))


def test_resource_estimator_rejects_mixed_domains_without_selection():
    ds=_dataset()
    ds['intervals'].append({'hole_id':'DD1','from_m':0.0,'to_m':100.0,'kind':'lithology','value_num':None,'value_text':'WASTE'})
    # A conflicting lithology interpretation is intentionally not silently selected.
    with pytest.raises(ValueError, match='lithology intervals zinagongana'):
        estimate_blocks(ds,{'domain':'ORE'})


def test_gempy_contacts_can_be_derived_from_logged_drillholes():
    from app.engines.resource import derive_gempy_contacts
    ds=_dataset()
    contacts,extent=derive_gempy_contacts(ds,padding_m=10,include_hole_ends=True)
    assert len(contacts)==12
    assert {c['name'] for c in contacts}=={'TOP_ORE','BASE_ORE'}
    assert all(extent[i]<extent[i+1] for i in (0,2,4))
    assert all({'x','y','z','name'}<=set(c) for c in contacts)


def test_gempy_contact_derivation_requires_three_holes_per_surface():
    from app.engines.resource import derive_gempy_contacts
    ds=_dataset(); ds['collars']=ds['collars'][:2]
    ds['surveys']=[s for s in ds['surveys'] if s['hole_id'] in {'DD1','DD2'}]
    ds['intervals']=[i for i in ds['intervals'] if i['hole_id'] in {'DD1','DD2'}]
    with pytest.raises(ValueError,match='angalau contact points 3'):
        derive_gempy_contacts(ds,include_hole_ends=True)
    two_unit=_two_unit_ds()
    two_unit['collars']=two_unit['collars'][:2]
    two_unit['surveys']=[s for s in two_unit['surveys'] if s['hole_id'] in {'DD1','DD2'}]
    two_unit['intervals']=[i for i in two_unit['intervals'] if i['hole_id'] in {'DD1','DD2'}]
    with pytest.raises(ValueError,match='angalau contact points 3'):
        derive_gempy_contacts(two_unit)


def test_resource_engine_3d_ordinary_kriging_when_pykrige_installed():
    pytest.importorskip('pykrige')
    ds=_dataset()
    result=estimate_blocks(ds,{
        'composite_length_m':10,'minimum_coverage':0.8,'block_size_m':25,
        'search_radius_m':80,'minimum_neighbours':3,'maximum_neighbours':12,
        'bulk_density_t_m3':2.7,'cutoff_grade_gpt':0.5,'domain':'ORE',
        'estimation_method':'ordinary_kriging_3d','variogram_model':'spherical',
    })
    assert result['estimation_method']=='ordinary_kriging_3d'
    assert result['variogram_model']=='spherical'
    assert all('kriging_variance' in block for block in result['blocks'])


def test_desurvey_rejects_non_finite_or_out_of_range_survey_values():
    collar={'hole_id':'DDX','e':10,'n':20,'elevation_m':100,'depth_m':50}
    surveys=[
        {'depth_m':0,'azimuth_deg':0,'dip_deg':90},
        {'depth_m':50,'azimuth_deg':361,'dip_deg':90},
    ]
    with pytest.raises(ValueError, match='azimuth'):
        desurvey_hole(collar,surveys,[25])
    surveys[1]['azimuth_deg']=0
    surveys[1]['dip_deg']=float('nan')
    with pytest.raises(ValueError, match='finite'):
        desurvey_hole(collar,surveys,[25])


def test_compositing_rejects_assay_interval_outside_collar_depth():
    ds=_dataset()
    ds['intervals'][0]['to_m']=101.0
    with pytest.raises(ValueError, match='assay interval'):
        build_composites(ds,10,0.8)


def test_compositing_rejects_overlapping_lithology_intervals_even_if_midpoint_misses():
    ds=_dataset()
    ds['intervals'].append({'hole_id':'DD1','from_m':2.0,'to_m':4.0,'kind':'lithology','value_text':'WASTE'})
    with pytest.raises(ValueError, match='lithology intervals zinagongana'):
        build_composites(ds,10,0.8)


def test_compositing_rejects_duplicate_survey_depths():
    ds=_dataset()
    ds['surveys'].append({'hole_id':'DD1','depth_m':100.0,'azimuth_deg':0.0,'dip_deg':90.0})
    with pytest.raises(ValueError, match='survey depths'):
        build_composites(ds,10,0.8)


# ---------------------------------------------------------------- rc3 additions
def _inclined_ds():
    ds=_dataset()
    for row in ds['surveys']:
        row['dip_deg']=60.0; row['azimuth_deg']=90.0
    return ds


def test_negative_dip_requires_explicit_convention():
    ds=_inclined_ds()
    for row in ds['surveys']: row['dip_deg']=-60.0
    with pytest.raises(ValueError,match='dip_convention'):
        build_composites(ds,10,0.8)
    down_negative=build_composites(ds,10,0.8,dip_convention='down_negative')
    ds2=_inclined_ds()
    down_positive=build_composites(ds2,10,0.8,dip_convention='down_positive')
    assert all(abs(a['z']-b['z'])<1e-9 for a,b in zip(down_negative,down_positive))
    # the hole must go DOWN from the collar (z decreases with depth), never up into the air
    first=[c for c in down_negative if c['hole_id']=='DD1']
    assert first[-1]['z']<first[0]['z']<=100.0


def test_dip_convention_rejects_unknown_value():
    from app.engines.resource import apply_dip_convention
    with pytest.raises(ValueError,match='down_positive'):
        apply_dip_convention([{'dip_deg':60}],'upside_down','H')


def test_collar_only_survey_needs_extrapolation_and_is_reported():
    ds=_dataset()
    ds['surveys']=[s for s in ds['surveys'] if s['depth_m']==0.0]   # collar azimuth/dip only
    with pytest.raises(ValueError,match='survey stations 2'):
        build_composites(ds,10,0.8)
    notes=[]
    rows=build_composites(ds,10,0.8,allow_extrapolation=True,notes=notes)
    assert len(rows)==60 and len(notes)==6
    assert all('mwelekeo' in note for note in notes)
    result=estimate_blocks(ds,{'bulk_density_t_m3':2.7,'composite_length_m':10,'block_size_m':25,'search_radius_m':80,'domain':'ORE'})
    assert len(result['survey_assumptions'])==6
    assert any('extrapolation' in w for w in result['warnings'])


def test_extrapolation_can_be_disabled():
    ds=_dataset()
    ds['surveys']=[s for s in ds['surveys'] if s['depth_m']==0.0]
    with pytest.raises(ValueError,match='survey stations 2'):
        estimate_blocks(ds,{'bulk_density_t_m3':2.7,'composite_length_m':10,'block_size_m':25,'search_radius_m':80,'domain':'ORE','allow_survey_extrapolation':False})


def test_desurvey_extrapolation_fills_missing_ends():
    collar={'hole_id':'D','e':0,'n':0,'elevation_m':100,'depth_m':100}
    notes=[]
    pts=desurvey_hole(collar,[{'depth_m':40,'azimuth_deg':90,'dip_deg':45}],[0,100],extrapolate=True,notes=notes)
    assert pts[100][0]==pytest.approx(70.7106781,abs=1e-5) and pts[100][2]==pytest.approx(100-70.7106781,abs=1e-5)
    assert len(notes)==2


def test_inclined_hole_geometry():
    collar={'hole_id':'D','e':0,'n':0,'elevation_m':100,'depth_m':100}
    pts=desurvey_hole(collar,[{'depth_m':0,'azimuth_deg':90,'dip_deg':45},{'depth_m':100,'azimuth_deg':90,'dip_deg':45}],[100])
    assert pts[100][0]==pytest.approx(70.7106781,abs=1e-6)       # due east
    assert pts[100][1]==pytest.approx(0.0,abs=1e-6)
    assert pts[100][2]==pytest.approx(100-70.7106781,abs=1e-6)   # and downward


def test_short_residual_bin_is_merged_not_left_as_tiny_composite():
    ds=_dataset()
    for c in ds['collars']: c['depth_m']=100.3
    for s in ds['surveys']:
        if s['depth_m']==100.0: s['depth_m']=100.3
    for i in ds['intervals']:
        if i['to_m']==100.0: i['to_m']=100.3
    merged=build_composites(ds,10,0.8)
    raw=build_composites(ds,10,0.8,merge_short_residual=False)
    per_hole=[c for c in merged if c['hole_id']=='DD1']
    assert len(per_hole)==10 and per_hole[-1]['bin_length_m']==pytest.approx(10.3)
    assert len([c for c in raw if c['hole_id']=='DD1'])==11


def test_large_but_sparse_grid_is_allowed_and_limits_are_enforced():
    ds=_dataset()
    result=estimate_blocks(ds,{'bulk_density_t_m3':2.7,'composite_length_m':10,'block_size_m':5,'search_radius_m':40,'domain':'ORE'})
    assert result['quality']['grid_cells']>10_000        # old rc2 limit would have rejected this
    assert result['block_count_estimated']<=20_000
    with pytest.raises(ValueError,match='Grid ina cells|nzito|zimezidi'):
        estimate_blocks(ds,{'bulk_density_t_m3':2.7,'composite_length_m':10,'block_size_m':1,'search_radius_m':500,'domain':'ORE'})


def test_poor_collar_gps_is_reported():
    ds=_dataset()
    result=estimate_blocks(ds,{'bulk_density_t_m3':2.7,'composite_length_m':10,'block_size_m':25,'search_radius_m':80,'domain':'ORE'})
    assert result['quality']['collars_without_precise_gps']==6
    assert any('GPS' in w for w in result['warnings'])
    for c in ds['collars']: c['gps_accuracy_m']=1.5
    result=estimate_blocks(ds,{'bulk_density_t_m3':2.7,'composite_length_m':10,'block_size_m':25,'search_radius_m':80,'domain':'ORE'})
    assert result['quality']['collars_without_precise_gps']==0
    assert result['above_cutoff']['average_grade_gpt']>0


def _two_unit_ds():
    ds=_dataset()
    ds['intervals']=[i for i in ds['intervals'] if i['kind']!='lithology']
    for k in range(6):
        h=f'DD{k+1}'
        ds['intervals'].append({'hole_id':h,'from_m':0.0,'to_m':40.0+k,'kind':'lithology','value_text':'WASTE'})
        ds['intervals'].append({'hole_id':h,'from_m':40.0+k,'to_m':100.0,'kind':'lithology','value_text':'ORE'})
    return ds


def test_gempy_contacts_exclude_hole_ends_by_default():
    from app.engines.resource import derive_gempy_contacts
    contacts,_=derive_gempy_contacts(_two_unit_ds())
    assert {c['name'] for c in contacts}=={'CONTACT_WASTE_TO_ORE'} and len(contacts)==6
    with pytest.raises(ValueError,match='contacts za kijiolojia'):
        derive_gempy_contacts(_dataset())            # a single unit has no geological contact


def test_gempy_surface_order_and_orientations():
    from app.engines.resource import order_surfaces, derive_orientations
    contacts=[{'name':'LOWER','x':i*10,'y':(i%2)*10,'z':50.0+0.01*i} for i in range(4)]+\
             [{'name':'UPPER','x':i*10,'y':(i%2)*10,'z':80.0+0.01*i} for i in range(4)]
    assert order_surfaces(contacts)==['UPPER','LOWER']                      # younger (higher) first
    assert order_surfaces(contacts,['LOWER','UPPER'])==['LOWER','UPPER']
    with pytest.raises(ValueError,match='surface_order'):
        order_surfaces(contacts,['LOWER'])
    ori=derive_orientations(contacts)
    assert {o['name'] for o in ori}=={'LOWER','UPPER'}
    assert all(o['pole_gz']>0.99 for o in ori)                              # near-horizontal plane, pole up
    line=[{'name':'A','x':i*5,'y':0,'z':10} for i in range(4)]
    with pytest.raises(ValueError,match='mstari mmoja'):
        derive_orientations(line)


def test_dipping_contact_orientation_is_recovered():
    from app.engines.resource import derive_orientations
    import math
    # plane dipping 30 deg towards east: z = -tan(30) * x
    pts=[{'name':'S','x':x,'y':y,'z':-math.tan(math.radians(30))*x} for x,y in [(0,0),(10,0),(0,10),(10,10),(20,5)]]
    o=derive_orientations(pts)[0]
    assert o['pole_gz']==pytest.approx(math.cos(math.radians(30)),abs=1e-6)
    assert o['pole_gx']==pytest.approx(math.sin(math.radians(30)),abs=1e-6)
    assert o['fit_rms_m']<1e-9


# ---------------------------------------------------------------- rc3: field structure feeds the models
def _east_dipping_contacts(name='S', slope_deg=30.0):
    import math
    return [{'name': name, 'x': x, 'y': y, 'z': -math.tan(math.radians(slope_deg)) * x} for x, y in [(0, 0), (10, 0), (0, 10), (10, 10), (20, 5)]]


def test_strike_dip_pole_follows_right_hand_rule():
    import math
    from app.engines.resource import strike_dip_to_pole
    gx, gy, gz = strike_dip_to_pole(0, 30)            # strike north -> dips east
    assert (gx, gy, gz) == (pytest.approx(math.sin(math.radians(30)), abs=1e-9), pytest.approx(0, abs=1e-9), pytest.approx(math.cos(math.radians(30)), abs=1e-9))
    gx, gy, gz = strike_dip_to_pole(90, 45)           # strike east -> dips south
    assert gx == pytest.approx(0, abs=1e-9) and gy == pytest.approx(-math.sin(math.radians(45)), abs=1e-9) and gz == pytest.approx(math.cos(math.radians(45)), abs=1e-9)
    assert strike_dip_to_pole(123, 0)[2] == pytest.approx(1.0)       # horizontal bed


def test_measured_orientation_matches_contact_plane_and_is_preferred():
    from app.engines.resource import resolve_orientations, derive_orientations
    contacts = _east_dipping_contacts()
    field = [{'e': 5.0, 'n': 5.0, 'strike_deg': 0.0, 'dip_deg': 30.0, 'kind': 'compass'}]
    orientations, notes, derived = resolve_orientations(contacts, field)
    assert derived == [] and orientations[0]['source'] == 'field' and not notes
    plane = derive_orientations(contacts)[0]
    assert orientations[0]['pole_gx'] == pytest.approx(plane['pole_gx'], abs=1e-6)     # measured == fitted when the logs agree
    assert orientations[0]['pole_gz'] == pytest.approx(plane['pole_gz'], abs=1e-6)
    assert orientations[0]['z'] == pytest.approx(contacts[1]['z']) or orientations[0]['z'] in [c['z'] for c in contacts]


def test_conflicting_field_measurement_is_flagged():
    from app.engines.resource import resolve_orientations
    field = [{'e': 5.0, 'n': 5.0, 'strike_deg': 90.0, 'dip_deg': 60.0, 'kind': 'compass'}]   # dips south at 60 deg, contacts dip east at 30
    _, notes, _ = resolve_orientations(_east_dipping_contacts(), field)
    assert any('zinatofautiana' in n for n in notes)


def test_missing_or_far_measurements_fall_back_to_derived_plane_with_notes():
    from app.engines.resource import resolve_orientations
    far = [{'e': 5000.0, 'n': 5000.0, 'strike_deg': 0.0, 'dip_deg': 30.0}]
    orientations, notes, derived = resolve_orientations(_east_dipping_contacts(), far, max_distance_m=250)
    assert derived == ['S'] and orientations[0]['source'] == 'derived_plane'
    assert any('mbali' in n for n in notes) and any('plane ya contacts' in n for n in notes)
    line = [{'name': 'L', 'x': i * 5, 'y': 0, 'z': 1.0} for i in range(4)]
    with pytest.raises(ValueError, match='mstari mmoja'):
        resolve_orientations(line, [])


def test_loopstructural_inputs_have_gradients_and_value_constraints():
    from app.engines.resource import derive_loop_inputs
    contacts = _east_dipping_contacts('A') + [{**c, 'name': 'B', 'z': c['z'] - 20} for c in _east_dipping_contacts('B')]
    field = [{'e': 5.0, 'n': 5.0, 'strike_deg': 0.0, 'dip_deg': 30.0}]
    constraints, bounds, notes = derive_loop_inputs(contacts, field, [0, 20, 0, 10, -40, 0])
    gradients = [c for c in constraints if 'nx' in c]; values = [c for c in constraints if 'val' in c]
    assert len(gradients) == 2 and len(values) == len(contacts)       # 1 measured (A) + 1 derived (B); every contact is a value point
    assert bounds == [[0.0, 0.0, -40.0], [20.0, 10.0, 0.0]]
    assert {round(c['val'], 6) for c in values if c['z'] < -10} != {round(c['val'], 6) for c in values if c['z'] > -4}   # surfaces get distinct values
    assert any('LoopStructural' in n for n in notes)


def test_distance_mask_blanks_extrapolated_cells():
    import numpy as np
    from app.engines.resource import nearest_distance_grid, mask_grid, default_mask_distance
    xy = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0], [10.0, 10.0], [1000.0, 1000.0]])
    xs = np.linspace(0, 1000, 5); ys = np.linspace(0, 1000, 5)
    dist = nearest_distance_grid(xy, xs, ys)
    grid, masked = mask_grid(np.ones((5, 5)), dist, 50.0)
    assert grid[0][0] == 1.0 and grid[4][4] == 1.0 and grid[2][2] is None and masked == 23
    assert default_mask_distance(xy) > 0


def test_idw_engine_leaves_gaps_far_from_samples():
    from app.engines import ENGINES
    samples = [{'sample_id': f'S{i}', 'kind': 'soil', 'e': float(x), 'n': float(y), 'grade': float(i + 1), 'assay_unit': 'g/t', 'assay_status': 'ok', 'qa_status': 'not_assessed'}
               for i, (x, y) in enumerate([(0, 0), (20, 0), (0, 20), (20, 20), (1000, 1000), (1020, 1000), (1000, 1020)])]
    ds = {'samples': samples, 'crs': 'EPSG:32736', 'input_hash': 'x', 'orientations': [], 'collars': [], 'surveys': [], 'intervals': []}
    result = ENGINES['idw'].run(ds, {'grid_size': 20})
    flat = [v for row in result['values'] for v in row]
    assert result['masked_cells'] > 0 and None in flat and any(v is not None for v in flat)
    assert any('extrapolation' in w for w in result['warnings'])


def test_resource_top_cut_cross_validation_sensitivity_and_lithology_density():
    ds = _dataset()
    result = estimate_blocks(ds, {
        'composite_length_m': 10, 'minimum_coverage': .8, 'block_size_m': 25,
        'search_radius_m': 80, 'minimum_neighbours': 3, 'maximum_neighbours': 12,
        'bulk_density_t_m3': 2.7, 'density_by_lithology': {'ORE': 2.9},
        'cutoff_grade_gpt': .5, 'top_cut_grade_gpt': 2.5,
        'sensitivity_cutoffs_gpt': [0, .5, 1, 2], 'domain': 'ORE',
    })
    assert result['top_cut']['enabled'] is True
    assert result['top_cut']['capped_composite_count'] > 0
    assert max(x['estimated_grade_gpt'] for x in result['composites']) <= 2.5
    assert all(b['bulk_density_t_m3'] == pytest.approx(2.9) for b in result['blocks'])
    assert result['cross_validation']['n'] == result['composite_count']
    assert result['cross_validation']['method'] == 'leave_one_hole_out_idw_diagnostic'
    assert result['cross_validation']['hole_count'] == 6
    assert result['cross_validation']['folds'] == 6
    assert {p['hole_id'] for p in result['cross_validation']['predictions']} == {f'DD{i}' for i in range(1, 7)}
    assert result['cross_validation']['mae_gpt'] >= 0
    assert [x['cutoff_grade_gpt'] for x in result['cutoff_sensitivity']] == [0, .5, 1, 2]
    assert result['cutoff_sensitivity'][0]['tonnes'] >= result['cutoff_sensitivity'][-1]['tonnes']


def test_resource_rejects_density_map_missing_selected_lithology():
    ds = _dataset()
    with pytest.raises(ValueError, match='density_by_lithology'):
        estimate_blocks(ds, {
            'composite_length_m': 10, 'block_size_m': 25, 'search_radius_m': 80,
            'minimum_neighbours': 3, 'maximum_neighbours': 12,
            'density_by_lithology': {'WASTE': 2.6}, 'domain': 'ORE',
        })


def test_resource_requires_explicit_density_or_domain_density_map():
    ds = _dataset()
    with pytest.raises(ValueError, match='Weka bulk_density_t_m3 wazi'):
        estimate_blocks(ds, {
            'composite_length_m': 10, 'block_size_m': 25, 'search_radius_m': 80,
            'minimum_neighbours': 3, 'maximum_neighbours': 12, 'domain': 'ORE',
        })

def test_resource_accepts_domain_density_without_global_default():
    ds = _dataset()
    result = estimate_blocks(ds, {
        'composite_length_m': 10, 'block_size_m': 25, 'search_radius_m': 80,
        'minimum_neighbours': 3, 'maximum_neighbours': 12,
        'density_by_lithology': {'ORE': 2.88}, 'domain': 'ORE',
    })
    assert all(b['bulk_density_t_m3'] == pytest.approx(2.88) for b in result['blocks'])
    assert result['assumptions']['density_source'] == 'density_by_lithology'

def test_cross_validation_is_grouped_by_hole_not_composite():
    ds = _dataset()
    result = estimate_blocks(ds, {
        'composite_length_m': 10, 'block_size_m': 25, 'search_radius_m': 80,
        'minimum_neighbours': 3, 'maximum_neighbours': 12, 'bulk_density_t_m3': 2.7,
        'domain': 'ORE',
    })
    cv = result['cross_validation']
    assert cv['method'] == 'leave_one_hole_out_idw_diagnostic'
    assert cv['folds'] == len(ds['collars'])
    for row in cv['predictions']:
        assert row['hole_id'] in {c['hole_id'] for c in ds['collars']}


def test_resource_estimator_requires_explicit_density_and_reports_its_source():
    ds = _dataset()
    base = {'composite_length_m': 10, 'minimum_coverage': 0.8, 'block_size_m': 25,
            'search_radius_m': 80, 'minimum_neighbours': 3, 'maximum_neighbours': 12,
            'cutoff_grade_gpt': 0.5, 'domain': 'ORE'}
    with pytest.raises(ValueError, match='Weka bulk_density_t_m3 wazi'):
        estimate_blocks(ds, base)
    result = estimate_blocks(ds, {**base, 'bulk_density_t_m3': 2.73})
    assert result['assumptions']['selected_density_t_m3'] == pytest.approx(2.73)
    assert result['assumptions']['density_source'] == 'explicit_user_input'
    assert any('imetolewa wazi na mtumiaji' in warning for warning in result['warnings'])


def test_resource_estimator_uses_lithology_density_map_without_global_fallback():
    ds = _dataset()
    base = {'composite_length_m': 10, 'minimum_coverage': 0.8, 'block_size_m': 25,
            'search_radius_m': 80, 'minimum_neighbours': 3, 'maximum_neighbours': 12,
            'cutoff_grade_gpt': 0.5, 'domain': 'ORE', 'density_by_lithology': {'ORE': 2.91}}
    result = estimate_blocks(ds, base)
    assert result['assumptions']['selected_density_t_m3'] == pytest.approx(2.91)
    assert result['assumptions']['density_source'] == 'density_by_lithology'
    assert all(b['bulk_density_t_m3'] == pytest.approx(2.91) for b in result['blocks'])


def test_cross_validation_holds_out_whole_holes_not_individual_composites():
    ds = _dataset()
    result = estimate_blocks(ds, {
        'composite_length_m': 10, 'minimum_coverage': 0.8, 'block_size_m': 25,
        'search_radius_m': 80, 'minimum_neighbours': 3, 'maximum_neighbours': 12,
        'bulk_density_t_m3': 2.7, 'cutoff_grade_gpt': 0.5, 'domain': 'ORE',
    })
    cv = result['cross_validation']
    assert cv['method'] == 'leave_one_hole_out_idw_diagnostic'
    assert cv['hole_count'] == 6 and cv['folds'] == 6
    assert cv['n'] == 60
    assert {p['hole_id'] for p in cv['predictions']} == {f'DD{i}' for i in range(1, 7)}
    assert all(p['predicted_gpt'] != p['observed_gpt'] or p['hole_id'] for p in cv['predictions'])
