"""Minimal API stub (Flask) so the real PWA can be exercised in a real Chromium without the FastAPI stack."""
import json, sys, time, uuid, threading
from flask import Flask, request, jsonify, send_from_directory, make_response
FRONT = sys.argv[1]; PORT = int(sys.argv[2])
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "connect-src 'self' https:; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
app = Flask(__name__)
STATE = {'access': set(), 'refresh': {}, 'records': [], 'refresh_calls': 0, 'slow_geology_once': False, 'jobs': {}, 'force_401': 0, 'log': []}
LOCK = threading.Lock()
def tok(): return uuid.uuid4().hex
def issue():
    a, r = tok(), tok()
    STATE['access'].add(a); STATE['refresh'][r] = True
    return {'access_token': a, 'refresh_token': r, 'token_type': 'bearer'}
@app.after_request
def headers(resp):
    resp.headers['Content-Security-Policy'] = CSP
    resp.headers['Cache-Control'] = 'no-cache' if request.path in ('/', '/app.js', '/sw.js', '/field-workflows.js', '/style.css', '/manifest.json') else 'no-store'
    return resp
def authed():
    h = request.headers.get('Authorization', '')
    with LOCK:
        if STATE['force_401'] > 0:
            STATE['force_401'] -= 1; return False
        return h.startswith('Bearer ') and h[7:] in STATE['access']
def deny(): return jsonify(detail='Kipindi kimeisha, ingia tena'), 401
@app.get('/')
def index(): return send_from_directory(FRONT, 'index.html')
@app.get('/<path:p>')
def static_files(p):
    if p.startswith(('projects', 'sync', 'jobs', 'auth', 'admin')): return jsonify(detail='nf'), 404
    return send_from_directory(FRONT, p)
@app.post('/auth/login')
def login(): return jsonify(issue())
@app.post('/auth/refresh')
def refresh():
    body = request.get_json(force=True)
    with LOCK:
        STATE['refresh_calls'] += 1
        ok = STATE['refresh'].pop(body.get('refresh_token'), None)   # rotation: a refresh token works once
    time.sleep(0.15)
    if not ok: return jsonify(detail='Kipindi kimeisha'), 401
    return jsonify(issue())
@app.post('/auth/logout')
def logout(): return jsonify(ok=True)
@app.get('/projects')
def projects():
    if not authed(): return deny()
    return jsonify([{'id': 'p1', 'name': 'Mradi wa majaribio'}])
@app.post('/sync/push')
def push():
    if not authed(): return deny()
    out = []
    for r in request.get_json()['records']:
        r = dict(r); r['id'] = len(STATE['records']) + 1; STATE['records'].append(r)
        out.append({'record_uuid': r['record_uuid'], 'status': 'accepted'})
    return jsonify(accepted=out)
@app.get('/sync/pull')
def pull():
    if not authed(): return deny()
    cur = int(request.args.get('cursor', 0)); rows = [r for r in STATE['records'] if r['id'] > cur][:200]
    return jsonify(records=rows, next_cursor=rows[-1]['id'] if rows else cur)
@app.get('/projects/<pid>/samples')
def samples(pid):
    if not authed(): return deny()
    rows = [{'sample_id': r['payload']['sample_id'], 'record_uuid': r['record_uuid'], 'sample_type': r['payload'].get('sample_type'), 'lat': r['payload'].get('lat'), 'lon': r['payload'].get('lon'),
             'latest_assay': None, 'qa_status': 'not_assessed', 'attachment_count': 0, 'sync_status': 'synced'} for r in STATE['records'] if r['record_type'] == 'sample']
    return jsonify(samples=rows)
@app.get('/projects/<pid>/analysis')
def analysis(pid):
    if not authed(): return deny()
    return jsonify(samples=[], trend={'ok': False, 'msg': 'stub', 'available_sample_types': ['soil']}, plane=None, warnings=[])
@app.get('/projects/<pid>/geology-data')
def geology_data(pid):
    if not authed(): return deny()
    with LOCK:
        delay = STATE['slow_geology_once']
        STATE['slow_geology_once'] = False
    if delay: time.sleep(0.7)
    return jsonify(geophysical_surveys=[{
        'survey_id': 'ERT-SMOKE-1', 'array_type': 'Wenner', 'electrode_spacing_m': 5,
    }])
@app.post('/__slow_geology_once')
def slow_geology_once():
    STATE['slow_geology_once'] = True
    return jsonify(ok=True)
@app.get('/projects/<pid>/conflicts')
def conflicts(pid):
    if not authed(): return deny()
    return jsonify([])
@app.get('/projects/<pid>/jobs')
def jobs(pid):
    if not authed(): return deny()
    return jsonify([{'id': j['id'], 'engine': j['engine'], 'status': j['status'], 'created_at': '2026-11-28T10:00:00Z', 'error': None} for j in STATE['jobs'].values()])
@app.get('/projects/<pid>/engine-readiness')
def readiness(pid):
    if not authed(): return deny()
    return jsonify([
        {'engine': 'idw', 'label': 'IDW 2D (ramani ya grade)', 'ready': True, 'problems': [], 'available_in_app': True},
        {'engine': 'pykrige', 'label': 'Kriging 2D', 'ready': False, 'problems': ['Ordinary kriging inahitaji sampuli 5+ za aina moja zenye assay ya g/t'], 'available_in_app': True},
        {'engine': 'pygimli', 'label': 'pyGIMLi ERT (jiofizikia)', 'ready': False, 'problems': ['Inahitaji data ya ERT unayoiingiza kwenye skrini ya Uchambuzi'], 'available_in_app': True},
        {'engine': 'pygslib', 'label': 'pygslib', 'ready': False, 'problems': ['Haiendani na Python 3.12'], 'available_in_app': False}])
@app.post('/jobs')
def new_job():
    if not authed(): return deny()
    b = request.get_json(); jid = uuid.uuid4().hex; eng = b['engine']
    base = {'id': jid, 'engine': eng, 'status': 'done', 'params': b['params'], 'input_hash': 'h', 'warnings': ['Onyo la majaribio']}
    if eng == 'pygimli': base['result'] = {'rhoa': [101.5, 98.2], 'electrode_count': len(b['params']['electrodes']), 'measurement_count': len(b['params']['measurements'])}
    elif eng == 'idw': base['result'] = {'method': 'IDW', 'power': 2, 'crs': 'EPSG:32736',
                 'x': [0, 5, 10], 'y': [0, 5, 10],
                 'values': [[1.0, None, 3.0], [None, 2.0, None], [4.0, None, 5.0]],
                 'sample_count': 3, 'sample_points': [{'sample_id': 'A', 'e': 0, 'n': 0, 'grade_gpt': 1.0}],
                 'masked_cells': 4}
    elif eng in ('gempy', 'loopstructural'):
        base['result'] = {'surface_meshes': [{'vertices': [[0, 0, 0], [10, 0, 0], [0, 10, 0], [10, 10, 5]], 'triangles': [[0, 1, 2], [1, 2, 3]]}], 'surface_names': ['S1'], 'crs': 'EPSG:32736'}
        if eng == 'loopstructural':
            base['result'].update({'values': [[[1.0, 2.0], [3.0, 4.0]], [[5.0, 6.0], [7.0, None]]],
                                   'x': [0, 10], 'y': [0, 10], 'z': [0, 5], 'grid_size': 2,
                                   'finite_value_count': 7, 'no_data_value_count': 1})
    else:
        base['result'] = {'estimation_method': 'idw', 'domain': 'ORE', 'composite_count': 12, 'block_count_estimated': 2, 'block_count_unestimated': 1,
                   'above_cutoff': {'tonnes': 1234.5, 'contained_gold_kg': 3.2, 'average_grade_gpt': 2.6}, 'dip_convention': b['params'].get('dip_convention'), 'crs': 'EPSG:32736',
                   'survey_assumptions': ['H1: survey ya mwisho imeendelezwa'],
                   'blocks': [{'x': 0, 'y': 0, 'z': 0, 'block_size_m': 10, 'grade_gpt': 1.0}, {'x': 10, 'y': 0, 'z': 0, 'block_size_m': 10, 'grade_gpt': 3.0}]}
    STATE['jobs'][jid] = base
    return jsonify(id=jid, status='queued')
@app.get('/jobs/<jid>')
def get_job(jid):
    if not authed(): return deny()
    return jsonify(STATE['jobs'][jid])
@app.get('/__state')
def state(): return jsonify(refresh_calls=STATE['refresh_calls'], records=len(STATE['records']), types=[r['record_type'] for r in STATE['records']])
@app.post('/__expire')
def expire(): STATE['access'].clear(); return jsonify(ok=True)
@app.post('/__force401')
def force(): STATE['force_401'] = int(request.args.get('n', 0)); return jsonify(ok=True)
if __name__ == '__main__': app.run(port=PORT, threaded=True)
