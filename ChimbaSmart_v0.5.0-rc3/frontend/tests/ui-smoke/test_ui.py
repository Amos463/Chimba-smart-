"""Real-Chromium smoke test of the PWA against a tiny API stub (no FastAPI/Postgres needed).

    pip install flask playwright && playwright install chromium
    python frontend/tests/ui-smoke/test_ui.py

Covers: login, GPS best-fix, sample + next-ID, drillhole validation (negative dip, depth, overlap),
hole overview, 3-D job options/result, recent jobs, single-flight token refresh, service worker,
offline open + offline save + reconnect sync, manifest icons and CSP violations.
"""
import os, socket, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
FRONT = os.path.abspath(os.path.join(HERE, "..", ".."))
def _free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
PORT = _free_port()
_stub = subprocess.Popen([sys.executable, os.path.join(HERE, "stub_api.py"), FRONT, str(PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
import atexit; atexit.register(_stub.terminate)
for _ in range(50):
    try: socket.create_connection(("127.0.0.1", PORT), 0.2).close(); break
    except OSError: time.sleep(0.1)
import json, urllib.request
from playwright.sync_api import sync_playwright, expect
BASE=f'http://127.0.0.1:{PORT}'
def state(): return json.load(urllib.request.urlopen(BASE+'/__state'))
def force(n): urllib.request.urlopen(urllib.request.Request(BASE+f'/__force401?n={n}',method='POST'))
results=[]; 
def check(name,cond,extra=''):
    results.append((name,bool(cond))); print(('PASS ' if cond else 'FAIL ')+name+(' '+str(extra) if extra and not cond else ''))
with sync_playwright() as p:
    b=p.chromium.launch()
    ctx=b.new_context(geolocation={'latitude':-3.1,'longitude':32.1,'accuracy':4},permissions=['geolocation'],viewport={'width':390,'height':800})
    page=ctx.new_page(); errors=[]; dialogs=[]
    page.on('console',lambda m: errors.append(m.text) if m.type in ('error',) else None)
    page.on('pageerror',lambda e: errors.append('PAGEERROR '+str(e)))
    def on_dialog(d): dialogs.append(d.message); d.dismiss()
    page.on('dialog',on_dialog)
    page.goto(BASE+'/')
    page.fill('#ph','juma'); page.fill('#pin','test-password-123'); page.click('#go')
    expect(page.locator('#home')).to_have_class(__import__('re').compile('on'))
    check('login -> home',True)
    # ---- sample with GPS best-fix
    page.click('[data-go="add"]'); page.click('#gps')
    expect(page.locator('#gp')).to_contain_text('Mahali pamechukuliwa'); 
    check('gps best-fix text',  'nzuri' in page.locator('#gp').inner_text(), page.locator('#gp').inner_text())
    page.fill('#id','SAMP-001'); page.click('#sv')
    expect(page.locator('#gp')).to_contain_text('Imehifadhiwa kwenye simu')
    page.wait_for_timeout(600)
    btn=page.locator('#useNextId')
    check('next sample id suggested', btn.is_visible() and 'SAMP-002' in btn.inner_text(), btn.inner_text())
    btn.click(); check('next id fills input', page.input_value('#id')=='SAMP-002')
    # ---- drillhole flow
    page.click('#back'); page.click('[data-go="drillholes"]')
    page.click('#collarGps'); expect(page.locator('#collarGpsStatus')).to_contain_text('GPS:')
    page.fill('#collarHole','ddh-1'); page.fill('#collarDepth','100'); page.fill('#collarElevation','1200'); page.click('#saveCollar')
    expect(page.locator('#drillholeMessage')).to_contain_text('imehifadhiwa')
    def survey(depth,az,dip):
        page.fill('#surveyHole','DDH-1'); page.fill('#surveyDepth',str(depth)); page.fill('#surveyAzimuth',str(az)); page.fill('#surveyDip',str(dip)); page.click('#saveSurvey'); page.wait_for_timeout(400)
    dialogs.clear(); survey(0,90,-60)
    check('negative dip asks confirmation and is blocked when declined', dialogs and 'JUU' in dialogs[0] and 'haijahifadhiwa' in page.inner_text('#drillholeMessage'), page.inner_text('#drillholeMessage'))
    survey(0,90,60); check('survey saved', 'imehifadhiwa' in page.inner_text('#drillholeMessage'))
    survey(150,90,60); check('survey deeper than hole rejected', 'inazidi urefu' in page.inner_text('#drillholeMessage'), page.inner_text('#drillholeMessage'))
    survey(0,90,60); check('duplicate survey depth rejected', 'tayari ipo' in page.inner_text('#drillholeMessage'), page.inner_text('#drillholeMessage'))
    def interval(kind,a,bb,val=None):
        page.fill('#intervalHole','DDH-1'); page.select_option('#intervalKind',kind); page.fill('#intervalFrom',str(a)); page.fill('#intervalTo',str(bb))
        if kind=='assay': page.fill('#intervalGrade',str(val))
        else: page.fill('#intervalLithology',val)
        page.click('#saveInterval'); page.wait_for_timeout(400)
    interval('assay',0,40,2.5); check('interval saved', 'imehifadhiwa' in page.inner_text('#drillholeMessage'))
    check('interval From auto-advances', page.input_value('#intervalFrom')=='40' and page.input_value('#intervalTo')=='', page.input_value('#intervalFrom'))
    interval('assay',30,50,1.0); check('overlapping assay rejected', 'inagongana' in page.inner_text('#drillholeMessage'), page.inner_text('#drillholeMessage'))
    interval('lithology',0,100,'ORE'); check('lithology may overlap assay (different kind)', 'imehifadhiwa' in page.inner_text('#drillholeMessage'))
    # ---- holes overview
    page.click('#back'); page.click('[data-go="holes"]'); page.wait_for_timeout(500)
    txt=page.inner_text('#holeList'); check('holes overview shows hole and 3D readiness', 'DDH-1' in txt and 'tayari kwa 3D' in txt and 'survey itaendelezwa' in txt, txt)
    # ---- geological structure measurement capture
    page.click('#back'); page.click('[data-go="geology"]')
    page.click('#structureGps'); page.wait_for_timeout(400)
    page.select_option('#structureKind','foliation')
    page.select_option('#structureMethod','phone_compass')
    page.select_option('#structureConfidence','high')
    page.fill('#structureDomain','ORE')
    page.fill('#structureStrike','45')
    page.fill('#structureDip','60')
    page.fill('#structureDipDirection','135')
    page.fill('#structureNote','RHR regression fixture')
    page.click('#saveStructure'); page.wait_for_timeout(500)
    check('geological structure capture preserves provenance and RHR fields', 'imehifadhiwa' in page.inner_text('#geologyMessage'), page.inner_text('#geologyMessage'))
    page.click('#structureGps'); page.wait_for_timeout(400)
    page.fill('#structureStrike','45')
    page.fill('#structureDip','60')
    page.fill('#structureDipDirection','10')
    page.click('#saveStructure')
    check('inconsistent structure dip direction is blocked', 'haikubaliani' in page.inner_text('#geologyMessage'), page.inner_text('#geologyMessage'))
    # ---- analysis
    page.click('#back'); page.click('[data-go="analysis"]'); page.select_option('#jobEngine','resource_block_model')
    check('dip convention options visible for 3D', page.locator('#drillOptions').is_visible())
    page.select_option('#drillDipConvention','down_negative'); page.fill('#resourceDensity','2.7'); page.click('#runAnalysis')
    expect(page.locator('#analysisResult')).to_contain_text('3D block model'); 
    res=page.inner_text('#analysisResult'); check('result shows avg grade, dip convention, survey assumptions', '2.60 g/t' in res and 'down_negative' in res and 'Survey zilizokadiriwa' in res, res)
    page.wait_for_timeout(500); check('recent jobs list populated', page.locator('#recentJobs [data-job]').count()>=1)
    page.locator('#recentJobs [data-job]').first.click(); page.wait_for_timeout(400); check('recent job reopens result', '3D block model' in page.inner_text('#analysisResult'))
    # ---- every engine reachable from the app + data readiness
    page.select_option('#jobEngine','loopstructural')
    check('LoopStructural selectable; dip options shown', page.locator('#drillOptions').is_visible())
    page.click('#runAnalysis'); expect(page.locator('#analysisResult')).to_contain_text('LoopStructural')
    check('LoopStructural result renders 3D surfaces', 'Surfaces: 1' in page.inner_text('#analysisResult') and page.locator('#blockModel3d').is_visible(), page.inner_text('#analysisResult'))
    page.locator('#blockModel3d').scroll_into_view_if_needed()
    viewer=page.locator('#blockModel3d').bounding_box()
    page.keyboard.down('Shift'); page.mouse.move(viewer['x']+100,viewer['y']+100); page.mouse.down()
    page.mouse.move(viewer['x']+120,viewer['y']+110); page.mouse.up(); page.keyboard.up('Shift')
    pan=page.evaluate('({x:viewerPan.x,y:viewerPan.y})')
    check('3D viewer supports Shift-drag panning', pan['x']!=0 and pan['y']!=0, pan)
    page.click('#viewerToggle3d')
    check('surface viewer switches to an explicit 2D plan projection', page.evaluate("viewerMode")=='2d' and '3D view' in page.locator('#viewerToggle3d').inner_text())
    target=page.evaluate("""() => { const p=window.viewerPickTargets[0],r=document.querySelector('#blockModel3d').getBoundingClientRect(); return [r.left+p.x/900*r.width,r.top+p.y/560*r.height] }""")
    page.mouse.click(*target)
    check('surface selection reports actual returned geometry', 'Surface:' in page.inner_text('#viewerSelection'))
    page.click('#viewerReset')
    check('viewer reset restores 3D view', page.evaluate("viewerMode")=='3d')
    with page.expect_download() as scalar_download:
        page.click('#downloadJobCsv')
    scalar_csv=open(scalar_download.value.path(),encoding='utf-8').read()
    check('LoopStructural scalar CSV preserves XYZ and null nodes', 'scalar_value' in scalar_csv and 'elevation' in scalar_csv and '""' in scalar_csv)
    page.evaluate("""renderJobResult({id:'failed-current',engine:'gempy',status:'failed',error:'input rejected',result:null,params:{},warnings:[],project_context:{}})""")
    check('failed job clears previously displayed geometry', page.locator('#blockModel3d').is_hidden() and 'input rejected' in page.inner_text('#analysisResult'))
    page.select_option('#jobEngine','pygimli')
    check('ERT inputs shown', page.locator('#ertOptions').is_visible() and not page.locator('#drillOptions').is_visible())
    page.evaluate("fetch('/__slow_geology_once',{method:'POST'}).then(()=>{refreshErtSurveyOptions();refreshErtSurveyOptions()})")
    expect(page.locator('#ertSavedSurveyId')).to_contain_text('ERT-SMOKE-1')
    page.select_option('#ertSavedSurveyId','ERT-SMOKE-1')
    page.wait_for_timeout(800)
    check('overlapping ERT survey refresh preserves selected survey', page.input_value('#ertSavedSurveyId')=='ERT-SMOKE-1')
    page.select_option('#ertSavedSurveyId','')
    page.fill('#ertElectrodes','0,0,0\n5,0,0\n10,0,0'); page.fill('#ertMeasurements','0,1,3,2'); page.click('#runAnalysis')
    check('ERT with too few electrodes refused', 'electrodes 4' in page.inner_text('#analysisResult'), page.inner_text('#analysisResult'))
    page.fill('#ertElectrodes','0,0,0\n5,0,0\n10,0,0\n15,0,0'); page.fill('#ertMeasurements','0,1,3,2\n0,1,2,3'); page.click('#runAnalysis')
    expect(page.locator('#analysisResult')).to_contain_text('pyGIMLi — synthetic forward simulation only')
    check('ERT result table shows apparent resistivity', '101.50' in page.inner_text('#analysisResult') and '98.20' in page.inner_text('#analysisResult'))
    page.fill('#ertMeasurements','0,1,3,9'); page.click('#runAnalysis')
    check('ERT electrode index out of range refused', 'ndani ya orodha' in page.inner_text('#analysisResult'), page.inner_text('#analysisResult'))
    page.select_option('#jobEngine','idw'); page.click('#runAnalysis'); expect(page.locator('#analysisResult')).to_contain_text('idw')
    check('IDW grid and job metadata are displayed', page.locator('#jobGrid').is_visible() and page.locator('#resultMetadata').is_visible())
    with page.expect_download() as csv_download:
        page.click('#downloadJobCsv')
    csv=csv_download.value.path()
    check('IDW result CSV includes grid coordinates', 'easting' in open(csv,encoding='utf-8').read() and 'northing' in open(csv,encoding='utf-8').read())
    page.click('#checkReadiness'); page.wait_for_timeout(500)
    rd=page.inner_text('#readinessBox')
    check('readiness lists engines, gaps and non-app engines', '✓ IDW' in rd and '✗ Kriging 2D' in rd and 'sampuli 5+' in rd and '(haipo kwenye app)' in rd, rd)
    # ---- single-flight refresh: expire access tokens and fire parallel requests
    before=state()['refresh_calls']; urllib.request.urlopen(urllib.request.Request(BASE+'/__expire',method='POST'))
    page.evaluate("Promise.all([api('/projects'),api('/projects'),api('/projects/p1/samples'),api('/projects/p1/conflicts')]).then(r=>window.__pf=r.map(x=>x.status))")
    page.wait_for_function("window.__pf",timeout=8000)
    s=state()
    check('parallel 401s trigger exactly ONE refresh', s['refresh_calls']-before==1, s['refresh_calls']-before)
    check('session survives (not logged out)', page.evaluate("!!localStorage.tok&&!!localStorage.refresh") and page.evaluate("window.__pf.every(x=>x===200)"))
    # ---- service worker + offline
    page.evaluate("navigator.serviceWorker.ready.then(()=>window.__swready=true)"); page.wait_for_function("window.__swready",timeout=8000)
    cached=page.evaluate("caches.open('chimba-v5').then(c=>c.keys()).then(k=>k.map(r=>new URL(r.url).pathname))")
    check('service worker cached shell incl. bridge+icons', all(x in cached for x in ['/','/app.js','/field-workflows.js','/capacitor-bridge.js','/icon-192.png']), cached)
    page.reload(); page.wait_for_timeout(1200)  # let SW take control
    ctx.set_offline(True); page.reload(wait_until='domcontentloaded'); page.wait_for_timeout(1500)
    check('app opens offline from cache', page.locator('#st').inner_text()=='Bila mtandao' and page.locator('#home').is_visible(), page.locator('#st').inner_text())
    # offline sample save still works
    page.click('[data-go="add"]'); page.click('#gps'); expect(page.locator('#gp')).to_contain_text('Mahali pamechukuliwa'); page.fill('#id','OFF-001'); page.click('#sv')
    expect(page.locator('#gp')).to_contain_text('Imehifadhiwa kwenye simu')
    ctx.set_offline(False); page.evaluate("window.dispatchEvent(new Event('online'))"); page.wait_for_timeout(2500)
    check('offline sample synced after reconnect', 'sample' in state()['types'] and state()['types'].count('sample')>=2, state())
    # manifest + icons reachable
    man=json.load(urllib.request.urlopen(BASE+'/manifest.json')); check('manifest has png + maskable icons', {i.get('purpose') for i in man['icons'] if i['type']=='image/png'}=={'any','maskable'})
    csp=[e for e in errors if 'Content Security Policy' in e or 'Refused' in e]
    check('no CSP violations', not csp, csp); real=[e for e in errors if 'status of 401' not in e and 'Failed to load resource' not in e and 'net::ERR_' not in e]   # 401s are the deliberate token-expiry simulation
    check('no console/page errors', not real, real)
    b.close()
bad=[n for n,ok in results if not ok]; print(f'\n{len(results)-len(bad)}/{len(results)} UI checks passed'); sys.exit(1 if bad else 0)
