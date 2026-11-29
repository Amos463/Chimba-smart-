from app.csv_import import parse_drillhole_csv


def test_csv_collar_with_elevation_source():
    result = parse_drillhole_csv(b'hole_id,lat,lon,depth_m,elevation_m,elevation_source\nDDH-1,-3.0,35.0,120,1400,dgps\n', 'collar')
    assert result['ok'] is True
    assert result['rows'][0]['elevation_source'] == 'dgps'


def test_csv_rejects_unknown_headers_and_bad_survey():
    result = parse_drillhole_csv(b'hole_id,depth_m,azimuth_deg,dip_deg,extra\nDDH-1,0,361,90,x\n', 'survey')
    assert result['ok'] is False
    assert any('Safu zisizotambulika' in e for e in result['errors'])


def test_csv_assay_and_lithology_interval_overlap_are_rejected():
    assay = parse_drillhole_csv(b'hole_id,from_m,to_m,value_num\nDDH-1,0,2,1.2\nDDH-1,1,3,1.5\n', 'assay')
    lith = parse_drillhole_csv(b'hole_id,from_m,to_m,lithology\nDDH-1,0,2,ORE\nDDH-1,1,3,WASTE\n', 'lithology')
    assert assay['ok'] is False and any('zinagongana' in e for e in assay['errors'])
    assert lith['ok'] is False and any('zinagongana' in e for e in lith['errors'])


def test_csv_utf8_bom_and_empty_lines():
    result = parse_drillhole_csv('\ufeffhole_id,depth_m,azimuth_deg,dip_deg\nDDH-1,0,90,60\n\n'.encode(), 'survey')
    assert result['ok'] is True and result['row_count'] == 1


def test_csv_import_endpoint_persists_typed_drillhole_records_atomically(client):
    import uuid
    from app.main import current_user
    from app.db import SessionLocal
    from app.models import User, Project, ProjectMember, Collar, Survey, Interval
    db = SessionLocal()
    user = User(id=str(uuid.uuid4()), username='csv-owner-'+uuid.uuid4().hex[:8], password_hash='test-hash', role='field_user')
    project = Project(id=str(uuid.uuid4()), name='CSV acceptance', created_by=user.id)
    project_id=project.id; user_id=user.id
    db.add_all([user, project, ProjectMember(project_id=project_id, user_id=user_id, role='owner')]); db.commit(); db.close()
    from types import SimpleNamespace
    principal=SimpleNamespace(id=user_id, role='field_user')
    app = client.app
    app.dependency_overrides[current_user] = lambda: principal
    try:
        base=f'/projects/{project_id}/drillholes/csv-import'
        r=client.post(base, data={'record_type':'collar'}, files={'file':('collars.csv', b'hole_id,lat,lon,depth_m,elevation_m,elevation_source\nDDH-CSV,-3,35,100,1200,dgps\n','text/csv')})
        assert r.status_code == 200, r.text
        r=client.post(base, data={'record_type':'survey'}, files={'file':('survey.csv', b'hole_id,depth_m,azimuth_deg,dip_deg\nDDH-CSV,0,90,60\nDDH-CSV,100,90,60\n','text/csv')})
        assert r.status_code == 200, r.text
        r=client.post(base, data={'record_type':'assay'}, files={'file':('assay.csv', b'hole_id,from_m,to_m,value_num,unit\nDDH-CSV,0,50,1.2,g/t\n','text/csv')})
        assert r.status_code == 200, r.text
        r=client.post(base, data={'record_type':'lithology'}, files={'file':('lith.csv', b'hole_id,from_m,to_m,lithology\nDDH-CSV,0,50,ORE\n','text/csv')})
        assert r.status_code == 200, r.text
        check=SessionLocal()
        collar=check.query(Collar).filter_by(project_id=project_id,hole_id='DDH-CSV').one()
        assert collar.kind == 'hole' and collar.elevation_source == 'dgps'
        assert check.query(Survey).filter_by(project_id=project_id,hole_id='DDH-CSV').count() == 2
        assert check.query(Interval).filter_by(project_id=project_id,hole_id='DDH-CSV').count() == 2
        check.close()
        bad=client.post(base, data={'record_type':'assay'}, files={'file':('bad.csv', b'hole_id,from_m,to_m,value_num\nDDH-CSV,50,70,2\nDDH-CSV,60,80,3\n','text/csv')})
        assert bad.status_code == 422
        check=SessionLocal(); assert check.query(Interval).filter_by(project_id=project_id,hole_id='DDH-CSV').count() == 2; check.close()
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_csv_rejects_nan_inf_and_negative_assay_values():
    for value in ('nan', 'inf', '-inf', '-0.1'):
        result = parse_drillhole_csv(
            f'hole_id,from_m,to_m,value_num\nDDH-1,0,1,{value}\n'.encode(), 'assay')
        assert result['ok'] is False, value
        assert result['rows'] == [], value
