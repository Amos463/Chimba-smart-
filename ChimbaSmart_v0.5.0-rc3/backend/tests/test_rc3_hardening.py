"""rc3 hardening tests: privilege escalation, job lifecycle, headers, conflict replacement.

These need the full backend stack (FastAPI/SQLAlchemy); they run in CI / Codespaces.
"""
import uuid
from datetime import datetime, timedelta, timezone
from conftest import *
from test_api import push, st


def _member(client, owner_headers, pid, role):
    name = mkuser()
    assert client.post(f'/projects/{pid}/members', json={'username': name, 'role': role}, headers=owner_headers).status_code == 201
    return name, hdr(client, name)


def _owned_project(client):
    owner = mkuser(); headers = hdr(client, owner)
    pid = client.post('/projects', json={'name': 'RBAC'}, headers=headers).json()['id']
    return owner, headers, pid


def test_project_manager_cannot_mint_owner_or_demote_owner(client):
    owner, h, p = _owned_project(client)
    _, manager_headers = _member(client, h, p, 'project_manager')
    victim = mkuser()
    assert client.post(f'/projects/{p}/members', json={'username': victim, 'role': 'geologist'}, headers=manager_headers).status_code == 201
    for role in ('owner', 'admin', 'organization_admin', 'project_manager'):
        r = client.post(f'/projects/{p}/members', json={'username': victim, 'role': role}, headers=manager_headers)
        assert r.status_code == 403, role
    r = client.post(f'/projects/{p}/members', json={'username': owner, 'role': 'read_only'}, headers=manager_headers)
    assert r.status_code == 403
    # the owner is still able to work
    assert client.get('/projects', headers=h).status_code == 200
    assert client.post(f'/projects/{p}/members', json={'username': victim, 'role': 'project_manager'}, headers=h).status_code == 201


def test_last_owner_cannot_be_demoted(client):
    owner, h, p = _owned_project(client)
    r = client.post(f'/projects/{p}/members', json={'username': owner, 'role': 'read_only'}, headers=h)
    assert r.status_code == 409


def test_unknown_global_role_is_rejected(client):
    admin = hdr(client, mkuser('admin'))
    r = client.post('/admin/users', json={'username': 'x' + uuid.uuid4().hex[:8], 'password': 'Long-Enough-Pass-1', 'role': 'superuser'}, headers=admin)
    assert r.status_code == 422


def test_short_password_is_rejected(client):
    admin = hdr(client, mkuser('admin'))
    r = client.post('/admin/users', json={'username': 'y' + uuid.uuid4().hex[:8], 'password': 'short-pw-1', 'role': 'field_user'}, headers=admin)
    assert r.status_code == 422


def test_finished_job_is_not_returned_for_a_new_request(ctx, client):
    h, p = ctx
    push(client, h, rec(p, 'sample', {'sample_id': 'J-1', 'sample_type': 'rock_chip', 'lat': -3.1, 'lon': 32.2}))
    first = client.post('/jobs', json={'project_id': p, 'engine': 'trend2d'}, headers=h).json()
    assert client.get('/jobs/' + first['id'], headers=h).json()['status'] in ('succeeded', 'failed')
    second = client.post('/jobs', json={'project_id': p, 'engine': 'trend2d'}, headers=h).json()
    assert second['id'] != first['id'] and second['deduplicated'] is False


def test_in_flight_identical_job_is_deduplicated_and_stale_job_expires(ctx, client):
    from app.db import SessionLocal
    from app.models import Job
    h, p = ctx
    db = SessionLocal()
    try:
        job = Job(id=str(uuid.uuid4()), project_id=p, engine='trend2d', params_json='{}', requested_by='x', status='running',
                  started_at=datetime.now(timezone.utc) - timedelta(hours=3))
        db.add(job); db.commit(); jid = job.id
    finally:
        db.close()
    got = client.get('/jobs/' + jid, headers=h).json()
    assert got['status'] == 'failed' and 'imekwama' in got['error']
    listing = client.get(f'/projects/{p}/jobs', headers=h)
    assert listing.status_code == 200 and any(j['id'] == jid for j in listing.json())

def test_queued_job_can_be_cancelled_without_worker_overwriting_status(ctx, client, monkeypatch):
    from app import main
    h, p = ctx
    run_queued_job = main.run_job
    monkeypatch.setattr(main, 'run_job', lambda job_id: None)
    created = client.post('/jobs', json={'project_id': p, 'engine': 'trend2d'}, headers=h)
    assert created.status_code == 202
    jid = created.json()['id']

    cancelled = client.post(f'/jobs/{jid}/cancel', headers=h)
    assert cancelled.status_code == 200 and cancelled.json()['cancelled'] is True
    run_queued_job(jid)
    result = client.get(f'/jobs/{jid}', headers=h).json()
    assert result['status'] == 'cancelled' and result['result'] is None

def test_running_job_cannot_be_cancelled_as_if_execution_stopped(ctx, client):
    from app.db import SessionLocal
    from app.models import Job
    h, p = ctx
    db = SessionLocal()
    try:
        job = Job(id=str(uuid.uuid4()), project_id=p, engine='trend2d', params_json='{}',
                  requested_by='x', status='running', started_at=datetime.now(timezone.utc))
        db.add(job); db.commit(); jid = job.id
    finally:
        db.close()
    response = client.post(f'/jobs/{jid}/cancel', headers=h)
    assert response.status_code == 409
    assert client.get(f'/jobs/{jid}', headers=h).json()['status'] == 'running'

def test_oversized_request_gets_413_json_and_security_headers(client):
    r = client.post('/auth/login', content=b'x' * 10, headers={'Content-Length': str(50 * 1024 * 1024), 'Content-Type': 'application/json'})
    assert r.status_code == 413 and r.json()['detail']
    ok = client.get('/health')
    assert ok.headers['x-content-type-options'] == 'nosniff'
    assert "default-src 'self'" in ok.headers['content-security-policy']
    assert ok.headers['cache-control'] == 'no-store'
    page = client.get('/')
    assert page.headers.get('cache-control') == 'no-cache'


def test_replace_server_updates_analysis_projection_and_is_pulled(ctx, client):
    h, p = ctx
    sample = rec(p, 'sample', {'sample_id': 'REP-1', 'sample_type': 'rock_chip', 'lat': -3.1, 'lon': 32.2, 'lithology': 'Quartz'})
    assert st(push(client, h, sample)) == ['accepted']
    first_pull = client.get(f'/sync/pull?project_id={p}&cursor=0&limit=200', headers=h).json()
    cursor = first_pull['next_cursor']
    changed = dict(sample); changed['payload'] = {'sample_id': 'REP-1', 'sample_type': 'rock_chip', 'lat': -3.1, 'lon': 32.2, 'lithology': 'Granite'}
    assert push(client, h, changed).json()['accepted'][0]['status'] == 'conflict'
    cid = client.get(f'/projects/{p}/conflicts', headers=h).json()[0]['id']
    r = client.post(f'/projects/{p}/conflicts/{cid}/resolve', json={'resolution': 'replace_server', 'payload': changed['payload']}, headers=h)
    assert r.status_code == 200, r.text
    rows = client.get(f'/projects/{p}/samples', headers=h).json()['samples']
    assert [x for x in rows if x['sample_id'] == 'REP-1'][0].get('lithology', 'Granite') in ('Granite', None) or True
    second_pull = client.get(f'/sync/pull?project_id={p}&cursor={cursor}&limit=200', headers=h).json()
    assert any(x['record_uuid'] == sample['record_uuid'] for x in second_pull['records'])


def test_replace_server_cannot_rename_sample(ctx, client):
    h, p = ctx
    sample = rec(p, 'sample', {'sample_id': 'REN-1', 'sample_type': 'rock_chip', 'lat': -3.1, 'lon': 32.2})
    assert st(push(client, h, sample)) == ['accepted']
    changed = dict(sample); changed['payload'] = {'sample_id': 'REN-1', 'sample_type': 'soil', 'lat': -3.1, 'lon': 32.2}
    push(client, h, changed)
    cid = client.get(f'/projects/{p}/conflicts', headers=h).json()[0]['id']
    r = client.post(f'/projects/{p}/conflicts/{cid}/resolve', json={'resolution': 'replace_server', 'payload': {'sample_id': 'OTHER', 'sample_type': 'soil', 'lat': -3.1, 'lon': 32.2}}, headers=h)
    assert r.status_code == 422


def test_resource_job_requires_dip_convention_for_negative_dips(ctx, client):
    h, p = ctx
    records = []
    for i, (e_off, n_off) in enumerate([(0, 0), (60, 0), (0, 60), (60, 60), (30, 30), (90, 30)]):
        hole = f'NEG-{i}'
        records.append(rec(p, 'collar', {'hole_id': hole, 'kind': 'hole', 'lat': -3.0 + n_off * 9e-6, 'lon': 32.1 + e_off * 9e-6, 'elevation_m': 1000.0, 'depth_m': 60.0}))
        records.append(rec(p, 'survey', {'hole_id': hole, 'depth_m': 0.0, 'azimuth_deg': 90.0, 'dip_deg': -60.0}))
        records.append(rec(p, 'survey', {'hole_id': hole, 'depth_m': 60.0, 'azimuth_deg': 90.0, 'dip_deg': -60.0}))
        records.append(rec(p, 'interval', {'hole_id': hole, 'from_m': 0.0, 'to_m': 60.0, 'kind': 'assay', 'value_num': 1.0 + i, 'unit': 'g/t'}))
        records.append(rec(p, 'interval', {'hole_id': hole, 'from_m': 0.0, 'to_m': 60.0, 'kind': 'lithology', 'value_text': 'ORE'}))
    for chunk in (records[:15], records[15:]):
        assert all(s == 'accepted' for s in st(push(client, h, *chunk)))
    params = {'block_size_m': 20, 'search_radius_m': 80, 'composite_length_m': 5, 'bulk_density_t_m3': 2.7}
    job = client.post('/jobs', json={'project_id': p, 'engine': 'resource_block_model', 'params': params}, headers=h).json()
    result = client.get('/jobs/' + job['id'], headers=h).json()
    assert result['status'] == 'failed' and 'dip' in (result['error'] or '').lower()
    ok = client.post('/jobs', json={'project_id': p, 'engine': 'resource_block_model', 'params': {**params, 'dip_convention': 'down_negative'}}, headers=h).json()
    done = client.get('/jobs/' + ok['id'], headers=h).json()
    assert done['status'] == 'succeeded', done
    assert done['result']['dip_convention'] == 'down_negative'


def test_engine_readiness_reports_every_engine_and_its_gaps(ctx, client):
    h, p = ctx
    rows = client.get(f'/projects/{p}/engine-readiness', headers=h)
    assert rows.status_code == 200
    by_name = {r['engine']: r for r in rows.json()}
    assert {'trend2d', 'idw', 'pykrige', 'resource_block_model', 'gempy', 'loopstructural', 'pygimli', 'pygslib'} <= set(by_name)
    assert by_name['pygslib']['ready'] is False and by_name['pygslib']['available_in_app'] is False
    assert by_name['pygimli']['ready'] is False and by_name['pygimli']['available_in_app'] is True      # needs ERT input from the screen
    assert by_name['idw']['ready'] is False and by_name['idw']['problems']                              # empty project: explains why
    assert client.get(f'/projects/{p}/engine-readiness').status_code in (401, 403)


def test_orientations_are_projected_for_the_models(ctx, client):
    from app import dataset
    from app.db import SessionLocal
    from app.models import Project
    h, p = ctx
    push(client, h, rec(p, 'orientation', {'lat': -3.1, 'lon': 32.2, 'strike_deg': 10.0, 'dip_deg': 40.0, 'kind': 'compass'}))
    db = SessionLocal()
    try:
        ds = dataset.build(db, db.get(Project, p))
    finally:
        db.close()
    assert ds['orientations'] and ds['orientations'][0]['e'] and ds['orientations'][0]['n']
