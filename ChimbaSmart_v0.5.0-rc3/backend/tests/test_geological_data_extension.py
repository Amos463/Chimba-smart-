import uuid
from conftest import rec


def test_project_and_geological_extension_records_sync(ctx, client):
    h, p = ctx
    project = client.get('/projects', headers=h).json()
    own = next(row for row in project if row['id'] == p)
    assert own['coordinate_units'] == 'metres'
    assert own['elevation_datum'] == 'unknown'

    records = [
        rec(p, 'density', {
            'density_t_m3': 2.65, 'specific_gravity': 2.65,
            'method': 'pycnometer', 'domain': 'ORE', 'quality': 'verified',
            'sample_id': 'DENS-1', 'provenance': 'lab-1',
        }),
        rec(p, 'structure', {
            'kind': 'fault', 'lat': -3.1, 'lon': 32.2,
            'strike_deg': 10.0, 'dip_deg': 45.0, 'dip_direction_deg': 100.0,
            'confidence': 'high', 'domain': 'ORE', 'provenance': 'field-map',
            'gps_accuracy_m': 4.5, 'measurement_at_utc': '2026-11-23T10:00:00Z',
            'measurement_method': 'phone_compass',
        }),
        rec(p, 'ert_survey', {
            'survey_id': 'ERT-1', 'method': 'ERT', 'array_type': 'Wenner',
            'electrode_spacing_m': 5.0, 'lat': -3.1, 'lon': 32.2,
            'datum': 'MSL', 'field_metadata': {'instrument': 'test'},
        }),
        *[
            rec(p, 'ert_electrode', {
                'survey_id': 'ERT-1', 'electrode_index': i, 'electrode_id': f'E{i+1}',
                'easting': 100.0 + i * 5, 'northing': 200.0, 'elevation_m': 500.0,
                'quality': 'good',
            })
            for i in range(4)
        ],
        rec(p, 'ert_measurement', {
            'survey_id': 'ERT-1', 'sequence': 1, 'a_index': 0, 'b_index': 1,
            'm_index': 2, 'n_index': 3, 'apparent_resistivity_ohm_m': 42.0,
            'quality': 'good',
        }),
    ]
    response = client.post('/sync/push', json={'records': records}, headers=h)
    assert response.status_code == 200
    assert [row['status'] for row in response.json()['accepted']] == ['accepted'] * len(records)

    from app.db import SessionLocal
    from app.models import Project
    from app.dataset import build
    db = SessionLocal()
    try:
        ds = build(db, db.get(Project, p))
    finally:
        db.close()
    assert ds['densities'][0]['density_t_m3'] == 2.65
    assert ds['structures'][0]['kind'] == 'fault'
    assert ds['structures'][0]['gps_accuracy_m'] == 4.5
    assert ds['structures'][0]['measurement_method'] == 'phone_compass'
    assert ds['geophysical_surveys'][0]['survey_id'] == 'ERT-1'
    assert ds['ert_electrodes'][0]['easting'] == 100.0
    assert ds['ert_measurements'][0]['apparent_resistivity_ohm_m'] == 42.0


def test_geological_structure_is_traceably_added_to_engine_orientations(ctx, client):
    h, p = ctx
    structure = rec(p, 'structure', {
        'kind': 'foliation', 'lat': -3.101, 'lon': 32.201,
        'elevation_m': 510.0, 'strike_deg': 45.0, 'dip_deg': 60.0,
        'dip_direction_deg': 135.0, 'confidence': 'high',
        'domain': 'ORE', 'provenance': 'field_compass',
        'measurement_note': 'Traceability regression fixture',
    })
    assert [row['status'] for row in client.post(
        '/sync/push', json={'records': [structure]}, headers=h,
    ).json()['accepted']] == ['accepted']

    from app.db import SessionLocal
    from app.models import Project
    from app.dataset import build
    db = SessionLocal()
    try:
        ds = build(db, db.get(Project, p))
    finally:
        db.close()

    preserved = next(row for row in ds['structures'] if row['record_uuid'] == structure['record_uuid'])
    transformed = next(row for row in ds['orientations'] if row.get('source_record_uuid') == structure['record_uuid'])
    assert preserved['kind'] == 'foliation'
    assert preserved['measurement_note'] == 'Traceability regression fixture'
    assert transformed['kind'] == 'geological_structure'
    assert transformed['source_kind'] == 'structure'
    assert transformed['strike_deg'] == 45.0
    assert transformed['dip_deg'] == 60.0


def test_project_metadata_is_persisted(ctx, client):
    h, _ = ctx
    r = client.post('/projects', json={
        'name': 'Geological metadata project',
        'projected_crs': 'EPSG:32736',
        'mine_site_name': 'Test Mine',
        'country': 'Tanzania',
        'location_name': 'Dodoma',
        'coordinate_units': 'metres',
        'elevation_datum': 'MSL',
        'boundaries': [{'lat': -3.0, 'lon': 32.0}],
        'geological_metadata': {'domain_model': 'preliminary'},
    }, headers=h)
    assert r.status_code == 201
    created = r.json()
    assert created['mine_site_name'] == 'Test Mine'
    assert created['elevation_datum'] == 'MSL'
    assert created['geological_metadata']['domain_model'] == 'preliminary'
    updated=client.patch(f"/projects/{created['id']}/metadata",json={
        'projected_crs':'EPSG:32736','coordinate_units':'metres','elevation_datum':'Local benchmark 2026',
    },headers=h)
    assert updated.status_code==200
    assert updated.json()['projected_crs']=='EPSG:32736'
    assert updated.json()['elevation_datum']=='Local benchmark 2026'
    from app.db import SessionLocal
    from app.models import AuditEvent
    db=SessionLocal()
    try:
        event=db.query(AuditEvent).filter_by(
            project_id=created['id'],action='project.metadata_updated'
        ).one()
        import json
        assert json.loads(event.details_json)['after']['elevation_datum']=='Local benchmark 2026'
    finally:
        db.close()
    assert client.patch(f"/projects/{created['id']}/metadata",json={
        'projected_crs':'EPSG:4326',
    },headers=h).status_code==422


def test_density_structure_and_ert_csv_templates_parse():
    from app.csv_import import parse_drillhole_csv

    density = parse_drillhole_csv(
        b"density_t_m3,specific_gravity,method,domain,quality,sample_id,provenance\n"
        b"2.65,2.65,pycnometer,ORE,verified,DENS-1,lab-1\n",
        "density",
    )
    assert density["ok"] is True
    assert density["rows"][0]["domain"] == "ORE"

    structure = parse_drillhole_csv(
        b"kind,lat,lon,strike_deg,dip_deg,dip_direction_deg,confidence,domain\n"
        b"fault,-3.1,32.2,10,45,100,high,ORE\n",
        "structure",
    )
    assert structure["ok"] is True

    electrode = parse_drillhole_csv(
        b"survey_id,electrode_index,easting,northing,elevation_m,quality\n"
        b"ERT-1,0,100,200,500,good\n",
        "ert_electrode",
    )
    assert electrode["ok"] is True


def test_ert_measurements_reject_missing_electrodes_and_duplicate_configurations(ctx,client):
    h,p=ctx
    records=[
        rec(p,'ert_survey',{
            'survey_id':'ERT-QA','method':'ERT','array_type':'Wenner',
            'electrode_spacing_m':5.0,'datum':'MSL',
        }),
        *[
            rec(p,'ert_electrode',{
                'survey_id':'ERT-QA','electrode_index':i,
                'easting':float(i*5),'northing':0.0,'elevation_m':500.0,'quality':'good',
            })
            for i in range(4)
        ],
        rec(p,'ert_measurement',{
            'survey_id':'ERT-QA','sequence':1,'a_index':0,'b_index':1,
            'm_index':2,'n_index':3,'apparent_resistivity_ohm_m':42.0,'quality':'good',
        }),
    ]
    response=client.post('/sync/push',json={'records':records},headers=h)
    assert response.status_code==200
    assert [row['status'] for row in response.json()['accepted']]==['accepted']*len(records)

    duplicate=rec(p,'ert_measurement',{
        'survey_id':'ERT-QA','sequence':2,'a_index':0,'b_index':1,
        'm_index':2,'n_index':3,'apparent_resistivity_ohm_m':43.0,'quality':'good',
    })
    missing=rec(p,'ert_measurement',{
        'survey_id':'ERT-QA','sequence':3,'a_index':0,'b_index':1,
        'm_index':2,'n_index':8,'apparent_resistivity_ohm_m':43.0,'quality':'good',
    })
    zero_voltage=rec(p,'ert_measurement',{
        'survey_id':'ERT-QA','sequence':4,'a_index':0,'b_index':1,
        'm_index':3,'n_index':2,'voltage_v':0.0,'current_a':1.0,
    })
    invalid=client.post('/sync/push',json={'records':[duplicate,missing,zero_voltage]},headers=h)
    assert invalid.status_code==200
    acks=invalid.json()['accepted']
    assert [row['status'] for row in acks]==['invalid']*3
    assert 'configuration' in acks[0]['detail']
    assert 'electrode_index' in acks[1]['detail']
    assert acks[2]['retry'] is False
