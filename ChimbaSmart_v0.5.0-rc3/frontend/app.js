const $=s=>document.querySelector(s),S=localStorage;let pos=null,hist=["home"];
let refreshing=null;
/* Single-flight: parallel requests that all hit 401 share ONE refresh. Refresh tokens rotate, so a second
   concurrent refresh would be rejected and wrongly log the technician out in the field. */
function refreshTokens(){if(refreshing)return refreshing;refreshing=(async()=>{try{const r=await fetch('/auth/refresh',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({refresh_token:S.refresh})});if(r.ok){const t=await r.json();S.tok=t.access_token;S.refresh=t.refresh_token;return true}if(r.status===401){delete S.tok;delete S.refresh}return false}catch(e){return false}finally{setTimeout(()=>{refreshing=null},0)}})();return refreshing}
const api=async(p,o={},retried=false)=>{const r=await fetch(p,{...o,headers:{...(o.body instanceof FormData?{}:{"Content-Type":"application/json"}),Authorization:"Bearer "+S.tok,...o.headers}});if(r.status===401&&S.tok&&S.refresh&&!retried){if(await refreshTokens())return api(p,o,true)}if(r.status===401&&S.tok){throw new Error("Kipindi cha mtandao kimeisha. Data za simu zimehifadhiwa; ingia tena mtandao ukipatikana.")}if(!r.ok){let m="Hitilafu";try{const j=await r.json();if(typeof j.detail==="string")m=j.detail;else if(j.detail?.errors)m=j.detail.message+"\n"+j.detail.errors.join("\n");else if(j.detail?.error)m=j.detail.message+"\n"+j.detail.error;else if(j.detail?.message)m=j.detail.message}catch(e){}const err=new Error(m);err.status=r.status;throw err}return r};
function show(n,back){document.querySelectorAll("section").forEach(s=>s.classList.toggle("on",s.id===(n==="map"?"mapv":n)));if(!back&&n!=="login")hist.push(n);$("#back").hidden=n==="home"||n==="login";if(n==="map")drawMap();upd()}
$("#back").onclick=()=>{hist.pop();show(hist[hist.length-1]||"home",1)};$("#mapType")?.addEventListener("change",drawMap);document.querySelectorAll("[data-go]").forEach(b=>b.onclick=()=>show(b.dataset.go));
const DB='chimbasmart-offline-v1';let idb;
function openDB(){return new Promise((ok,no)=>{const q=indexedDB.open(DB,2);q.onupgradeneeded=()=>{for(const n of ['queue','rejected','photos','serverRecords','meta','conflicts'])if(!q.result.objectStoreNames.contains(n))q.result.createObjectStore(n,{keyPath:'key'})};q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error)})}
function all(store){return new Promise((ok,no)=>{const q=idb.transaction(store).objectStore(store).getAll();q.onsuccess=()=>ok(q.result||[]);q.onerror=()=>no(q.error)})}
function put(store,obj){return new Promise((ok,no)=>{const t=idb.transaction(store,'readwrite');t.objectStore(store).put(obj);t.oncomplete=ok;t.onerror=()=>no(t.error)})}
function del(store,key){return new Promise((ok,no)=>{const t=idb.transaction(store,'readwrite');t.objectStore(store).delete(key);t.oncomplete=ok;t.onerror=()=>no(t.error)})}
function meta(key,value){return put('meta',{key,value})} async function getMeta(key){const a=await all('meta');return a.find(x=>x.key===key)?.value}
async function init(){idb=await openDB();const old=JSON.parse(S.q||'[]');for(const x of old)await put('queue',{key:x.record_uuid,record:x});delete S.q;
for(const legacy of await all('queue'))if(!legacy.owner){await put('rejected',{key:'legacy-'+legacy.key,record:legacy.record,ack:{status:'review_required',detail:'Rekodi ya toleo la awali haina mmiliki wa akaunti; ihakikiwe kabla ya kurejeshwa.'},owner:'__legacy__',project_id:legacy.record?.project_id,saved_at:new Date().toISOString()});await del('queue',legacy.key)}
for(const legacy of await all('photos'))if(!legacy.owner){await put('rejected',{key:'legacy-photo-'+legacy.key,record:{record_type:'picha ya toleo la awali'},ack:{status:'review_required',detail:'Picha ya toleo la awali haina mmiliki wa akaunti; ihakikiwe.'},owner:'__legacy__',project_id:legacy.project_id,saved_at:new Date().toISOString()});await del('photos',legacy.key)}
$("#retrySync").onclick=sync;$("#relogin").onclick=()=>{delete S.tok;delete S.refresh;delete S.user;delete S.pid;hist=['login'];show('login',1)};const rej=(await all('rejected')).filter(x=>x.owner===S.user&&x.project_id===S.pid);$("#rejectedList").hidden=!rej.length;$("#rejectedList").innerHTML=rej.length?'<b>Rekodi zinazohitaji ukaguzi</b>'+rej.map(x=>`<p>${esc(x.record?.record_type||'rekodi')} — ${esc(x.ack?.status)}: ${esc(x.ack?.detail||'Kagua kabla ya kutuma tena')}</p>`).join(''):' ';}
const q=async()=> (await all('queue')).filter(x=>x.owner===S.user&&x.record?.project_id===S.pid).map(x=>x.record);
function upd(){const n=navigator.onLine?'Mtandao upo':'Bila mtandao';$("#st").textContent=n;Promise.all([q(),all('rejected'),all('photos'),all('conflicts')]).then(([a,allRejected,allPhotos,allConflicts])=>{const b=allRejected.filter(x=>x.owner===S.user&&x.project_id===S.pid),c=allPhotos.filter(x=>x.owner===S.user&&x.project_id===S.pid),cf=allConflicts.filter(x=>x.owner===S.user&&x.project_id===S.pid);$("#rejectedList").hidden=!b.length&&!cf.length;$("#rejectedList").innerHTML=(b.length?'<b>Rekodi zinazohitaji ukaguzi</b>'+b.map(x=>`<p>${esc(x.record?.record_type||'rekodi')} — ${esc(x.ack?.status)}: ${esc(x.ack?.detail||'Kagua kabla ya kutuma tena')}</p>`).join(''):'')+(cf.length?'<b>Conflicts za seva</b>'+cf.map(x=>`<p>Rekodi ${esc(x.conflict.record_uuid)}: tofauti imehifadhiwa kwenye seva na kifaa. Conflict inahitaji resolution kupitia mfanyakazi wa project.</p>`).join(''):'');$("#qn").textContent=[a.length?`${a.length} rekodi zinasubiri`: '',b.length?`${b.length} rekodi zimehitaji ukaguzi`: '',c.length?`${c.length} picha zinasubiri`: '',cf.length?`${cf.length} conflicts zinasubiri resolution`: ''].filter(Boolean).join(' • ')||'Data zimesawazishwa';if(S['sync_error:'+S.user+':'+S.pid])$('#qn').textContent+=' • '+S['sync_error:'+S.user+':'+S.pid]}).catch(()=>{})}
async function ensure(){let ps=await(await api('/projects')).json();if(!ps.length)ps=[await(await api('/projects',{method:'POST',body:JSON.stringify({name:'Mradi wangu'})})).json()];S.pid=ps[0].id}
async function pull(){if(!navigator.onLine||!S.tok||!S.pid)return;const cursorKey='pull_cursor:'+S.pid;let cursor=Number(await getMeta(cursorKey)||0);for(let i=0;i<10;i++){const r=await(await api(`/sync/pull?project_id=${encodeURIComponent(S.pid)}&cursor=${cursor}&limit=200`)).json();for(const rec of r.records)await put('serverRecords',{key:rec.record_uuid,record:rec});if(r.next_cursor!==null&&r.next_cursor!==undefined)cursor=r.next_cursor;await meta(cursorKey,cursor);if(!r.records.length||r.records.length<200)break}}
let syncPromise=null,syncAgain=false;
/* Only one synchronisation runs at a time; triggers that arrive meanwhile cause exactly one follow-up run. */
function sync(){if(syncPromise){syncAgain=true;return syncPromise}syncPromise=(async()=>{try{do{syncAgain=false;await syncOnce()}while(syncAgain)}finally{syncPromise=null}})();return syncPromise}
async function syncOnce(){if(!navigator.onLine||!S.tok||!S.pid)return;try{const records=await q();if(records.length){const r=await(await api('/sync/push',{method:'POST',body:JSON.stringify({records})})).json();for(const a of r.accepted){if(['accepted','duplicate'].includes(a.status))await del('queue',a.record_uuid);else if(a.status==='invalid'&&a.retry){/* orphan dependency: retry after parent */}else{await put('rejected',{key:a.record_uuid,ack:a,record:records.find(x=>x.record_uuid===a.record_uuid),owner:S.user,project_id:S.pid,saved_at:new Date().toISOString()});await del('queue',a.record_uuid)}}}
for(const ph of (await all('photos')).filter(x=>x.owner===S.user&&x.project_id===S.pid)){try{const f=new FormData();f.append('project_id',S.pid);f.append('sample_id',ph.sample_id);f.append('sample_record_uuid',ph.sample_record_uuid);f.append('file',ph.blob,ph.filename);await api('/attachments',{method:'POST',body:f});await del('photos',ph.key)}catch(e){if(e.status===401||e.status===403||e.status===404)continue;if(e.status>=400&&e.status<500){await put('rejected',{key:ph.key,ack:{status:'rejected',detail:e.message},record:{record_type:'picha '+ph.sample_id,sample_id:ph.sample_id},owner:S.user,project_id:S.pid,saved_at:new Date().toISOString()});await del('photos',ph.key);continue}throw e}}
await pull();
try{const conflicts=await(await api(`/projects/${S.pid}/conflicts`)).json();for(const conflict of conflicts)await put('conflicts',{key:String(conflict.id),owner:S.user,project_id:S.pid,conflict})}catch(e){if(e.status!==403)throw e}
const d=await(await api(`/projects/${S.pid}/analysis${$("#mapType")?.value?`?sample_type=${encodeURIComponent($("#mapType").value)}`:""}`)).json();S['analysis_cache:'+S.user+':'+S.pid]=JSON.stringify(d);S['analysis_cached_at:'+S.user+':'+S.pid]=new Date().toISOString();S['sync_error:'+S.user+':'+S.pid]='';}catch(e){S['sync_error:'+S.user+':'+S.pid]=e.message}upd()}
addEventListener('online',()=>{upd();sync()});addEventListener('offline',upd);
$("#go").onclick=async()=>{try{const r=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:$("#ph").value.trim(),password:$("#pin").value})});if(!r.ok)throw new Error((await r.json()).detail||'Imeshindikana');const tokens=await r.json();S.tok=tokens.access_token;S.refresh=tokens.refresh_token;S.user=$("#ph").value.trim().toLowerCase();await ensure();hist=['home'];show('home',1);await sync()}catch(e){$("#lm").textContent=e.message}};
/* Phones return a rough first fix and refine it over several seconds. Keep the best fix seen (stop early at <=target m). */
function bestFix({target=8,maxMs=15000,onUpdate}={}){return new Promise((resolve,reject)=>{if(!navigator.geolocation)return reject(new Error('Kifaa hiki hakina huduma ya GPS ya browser.'));let best=null,done=false,watch=null,timer=null;const stop=()=>{done=true;navigator.geolocation.clearWatch(watch);clearTimeout(timer)};const finish=()=>{if(done)return;stop();best?resolve(best):reject(new Error('GPS imeshindwa'))};watch=navigator.geolocation.watchPosition(p=>{if(!best||p.coords.accuracy<best.accuracy)best=p.coords;if(onUpdate)onUpdate(best);if(best.accuracy<=target)finish()},err=>{if(done)return;if(best)finish();else{stop();reject(err)}},{enableHighAccuracy:true,timeout:20000,maximumAge:0});timer=setTimeout(finish,maxMs)})}
const gpsHint=a=>a<=10?'nzuri':a<=30?'wastani':'mbaya - sogea eneo wazi na jaribu tena';
$("#gps").onclick=async()=>{$("#gp").textContent='Inatafuta mahali… subiri sekunde chache kwa usahihi bora';try{const c=await bestFix({onUpdate:b=>{$("#gp").textContent=`Inaboresha… ~${Math.round(b.accuracy)} m`}});pos=c;$("#gp").textContent=`Mahali pamechukuliwa (kosa ~${Math.round(c.accuracy)} m, ${gpsHint(c.accuracy)})`}catch(e){$("#gp").textContent='Imeshindwa. Washa GPS kisha jaribu tena.'}};
const now=()=>new Date().toISOString(),dev=()=>S.dev||(S.dev=crypto.randomUUID());const R=(t,p)=>({record_uuid:crypto.randomUUID(),project_id:S.pid,record_type:t,payload:p,created_at_utc:now(),updated_at_utc:now(),device_id:dev(),source_method:'pwa_phone_gps',crs:'EPSG:4326'});
$('#showPasswordReset').onclick=()=>{$('#passwordResetPanel').hidden=!$('#passwordResetPanel').hidden;$('#passwordResetMessage').textContent=''};
$('#requestPasswordReset').onclick=async()=>{const username=$('#ph').value.trim();if(!username){$('#passwordResetMessage').textContent='Weka jina la mtumiaji kwanza.';return}try{const response=await fetch('/auth/password-reset/request',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username})});if(!response.ok)throw new Error('Ombi halikupokelewa. Jaribu tena baadaye.');$('#passwordResetMessage').textContent='Ikiwa akaunti ina barua pepe iliyowekwa na msimamizi, token itatumwa. Kagua Inbox na Spam.'}catch(error){$('#passwordResetMessage').textContent=error.message}};
$('#confirmPasswordReset').onclick=async()=>{const token=$('#passwordResetToken').value.trim(),password=$('#passwordResetNew').value;if(token.length<32||password.length<12){$('#passwordResetMessage').textContent='Weka token halali na nenosiri lenye angalau herufi 12.';return}try{const response=await fetch('/auth/password-reset/confirm',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token,password})});if(!response.ok){let detail='Token si halali au muda umeisha.';try{detail=(await response.json()).detail||detail}catch(e){}throw new Error(detail)}$('#passwordResetMessage').textContent='Nenosiri limebadilishwa. Sasa ingia kwa nenosiri jipya.';$('#pin').value=password;$('#passwordResetToken').value='';$('#passwordResetNew').value=''}catch(error){$('#passwordResetMessage').textContent=error.message}};

async function stripExif(file){
  // Re-encode pixels through canvas; metadata/EXIF GPS is not copied.
  const bitmap=await createImageBitmap(file);
  const max=4096,scale=Math.min(1,max/Math.max(bitmap.width,bitmap.height));
  const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(bitmap.width*scale));canvas.height=Math.max(1,Math.round(bitmap.height*scale));
  const ctx=canvas.getContext('2d');ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);bitmap.close();
  const type=file.type==='image/png'?'image/png':'image/jpeg';
  const blob=await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('Imeshindikana kusafisha metadata ya picha')),type,.88));
  if(blob.size>10*1024*1024)throw new Error('Picha baada ya kusafishwa imezidi MB 10');
  return blob;
}

$("#sv").onclick=async()=>{const id=$("#id").value.trim(),g=$("#gr").value,sk=$("#sk").value,dc=$("#dc").value,file=$("#phfile").files[0];const err=!pos?'Chukua mahali kwanza':!id?'Weka namba ya sampuli':g!==''&&(!Number.isFinite(+g)||+g<0)?'Assay haiwezi kuwa hasi':(sk===''!==(dc===''))?'Weka strike na dip pamoja':sk!==''&&(+sk<0||+sk>360||+dc<0||+dc>90)?'Strike 0-360, dip 0-90':file&&(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>10*1024*1024)?'Picha iwe JPEG/PNG/WEBP na isizidi MB 10':'';if(err)return $("#am").textContent=err;$("#am").textContent='';if(pos.accuracy>30&&!confirm(`Usahihi wa GPS ni mbaya (~${Math.round(pos.accuracy)} m). Hifadhi hata hivyo? Kwa usahihi bora sogea eneo wazi na uchukue tena.`))return $("#am").textContent='Haijahifadhiwa; chukua mahali tena.';
const sid=id.toUpperCase(),queued=await q(),known=await all('serverRecords');if(queued.some(x=>x.record_type==='sample'&&String(x.payload.sample_id).toUpperCase()===sid)||known.some(x=>x.record?.project_id===S.pid&&x.record?.record_type==='sample'&&String(x.record.payload.sample_id).toUpperCase()===sid))return $("#am").textContent='Namba hii ya sampuli tayari ipo kwenye kifaa/seva';let cleanPhoto=null;if(file){try{cleanPhoto=await stripExif(file)}catch(e){return $("#am").textContent=e.message||'Picha haikuweza kusafishwa; haijahifadhiwa.'}}const fresh=[R('sample',{sample_id:sid,sample_type:$("#kd").value,lat:pos.latitude,lon:pos.longitude,elevation_m:pos.altitude,gps_accuracy_m:pos.accuracy,lithology:$("#rk").value||null,description:null,location_method:'phone_gps'})];if(g!=='')fresh.push(R('assay',{sample_id:sid,value_num:+g,unit:'g/t',lab_name:$("#lab").value||null,certificate_ref:null,method:null,detection_limit:null}));if(sk!=='')fresh.push(R('orientation',{lat:pos.latitude,lon:pos.longitude,strike_deg:+sk,dip_deg:+dc,kind:'compass_phone'}));for(const x of fresh)await put('queue',{key:x.record_uuid,record:x,owner:S.user});if(file){await put('photos',{key:crypto.randomUUID(),owner:S.user,project_id:S.pid,sample_id:sid,sample_record_uuid:fresh[0].record_uuid,filename:file.name.replace(/[\\/]/g,'_'),blob:cleanPhoto})}pos=null;$("#gp").textContent='Imehifadhiwa kwenye simu. Itasawazishwa mtandao ukipatikana.';['#id','#gr','#lab','#sk','#dc','#phfile'].forEach(x=>$(x).value='');await sync();upd()};
async function drawMap(){let d;try{d=JSON.parse(S['analysis_cache:'+S.user+':'+S.pid]||'null')}catch(e){}if(navigator.onLine&&S.tok&&S.pid){try{d=await(await api(`/projects/${S.pid}/analysis${$("#mapType")?.value?`?sample_type=${encodeURIComponent($("#mapType").value)}`:""}`)).json();S['analysis_cache:'+S.user+':'+S.pid]=JSON.stringify(d)}catch(e){}}if(!navigator.onLine&&d)$("#tr").innerHTML='<p class="note">Ramani ya data iliyohifadhiwa kwenye simu (offline).</p>';else $("#tr").innerHTML='<p class="note">Inatafuta data ya mradi…</p>';if(!d)d={samples:[],trend:{msg:'Data za uchambuzi hazijahifadhiwa bado.'},plane:null,warnings:[]};const pending=await q(),pendingCount=pending.filter(x=>x.record_type==='sample').length;const pts=(d.samples||[]).filter(x=>Number.isFinite(x.e)&&Number.isFinite(x.n));if(!pts.length){$("#map").innerHTML='<p class="note">Hakuna sampuli za uso zenye eneo zilizohifadhiwa.</p>';return}const xs=pts.map(x=>x.e),ys=pts.map(x=>x.n),xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys),dx=Math.max(xmax-xmin,1),dy=Math.max(ymax-ymin,1),scale=Math.min(700/dx,360/dy),ox=400-(xmin+xmax)/2*scale,oy=235+(ymin+ymax)/2*scale,barMeters=[10,20,50,100,200,500,1000,2000,5000].find(m=>m*scale>=35&&m*scale<=130)||100,barPx=barMeters*scale;const circles=pts.map(x=>{const cx=ox+x.e*scale,cy=oy-x.n*scale;const color=x.grade==null?'#777':x.grade<.5?'#c0392b':x.grade<2?'#e0a800':'#1e8449';return `<circle cx="${cx}" cy="${cy}" r="9" fill="${color}" stroke="white" stroke-width="2"><title>${esc(x.sample_id)} ${x.grade==null?'assay haipo':x.grade+' g/t'}</title></circle><text x="${cx+12}" y="${cy+4}" font-size="12">${esc(x.sample_id)}</text>`}).join('');$("#map").innerHTML=`<svg viewBox="0 0 800 470" role="img" aria-label="Plot ya maeneo ya sampuli"><rect x="0" y="0" width="800" height="470" fill="#edf2ed"/>${Array.from({length:8},(_,i)=>`<path d="M${40+i*100} 25 V440" stroke="#ccd6cf"/><path d="M25 ${40+i*55} H780" stroke="#ccd6cf"/>`).join('')}${circles}<text x="40" y="460" font-size="11">Easting (m): ${xmin.toFixed(1)}–${xmax.toFixed(1)}</text><text x="580" y="460" font-size="11">Northing (m): ${ymin.toFixed(1)}–${ymax.toFixed(1)}</text><path d="M750 80 V35 M740 48 L750 35 L760 48" stroke="#14211b" stroke-width="3" fill="none"/><text x="744" y="25" font-size="13">N</text><path d="M40 420 h${barPx}" stroke="#14211b" stroke-width="4"/><text x="40" y="410" font-size="11">${barMeters} m</text></svg>`;const t=d.trend,p=d.plane;$("#tr").innerHTML=(pendingCount?`<p class="note">${pendingCount} sampuli za kifaa zinasubiri kusawazishwa; hazijawekwa kwenye ramani hadi zipate projection ya seva.</p>`:"")+(t?.ok?`Assay inaonyesha mwelekeo wa ongezeko kuelekea <b>${t.direction}</b> (${Math.round(t.bearing)}°). R²: ${t.r2.toFixed(2)}; uhakika: ${t.confidence}.`:t?.msg||'Ongeza sampuli na assay.')+(p?`<br>Strike ${Math.round(p.strike)}° (Right-Hand Rule), dip ${Math.round(p.dip)}° kuelekea ${esc(p.dip_dir)}°.`:'')+`<p class="note">${esc((d.warnings||[]).join(' '))}</p>`}
function esc(x){return String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
$("#pdf").onclick=async()=>{try{await sync();const b=await(await api(`/projects/${S.pid}/report.pdf`)).blob(),f=new File([b],'ripoti.pdf',{type:b.type});if(navigator.canShare&&navigator.canShare({files:[f]}))await navigator.share({files:[f]});else{const url=URL.createObjectURL(b),link=document.createElement('a');link.href=url;link.download='ripoti.pdf';link.click();setTimeout(()=>URL.revokeObjectURL(url),60000)}}catch(e){alert(e.message)}};
$("#saveDensity")?.addEventListener("click",async()=>{
  const density=Number($("#densityValue").value),method=$("#densityMethod").value.trim();
  if(!Number.isFinite(density)||density<=0||density>8||!method){$("#geologyMessage").textContent="Weka density sahihi na njia ya kipimo.";return}
  const payload={density_t_m3:density,method,domain:$("#densityDomain").value.trim().toUpperCase()||null,
    quality:$("#densityQuality").value,provenance:"field_or_lab_entry"};
  await put('queue',{key:crypto.randomUUID(),record:R('density',payload),owner:S.user});
  $("#geologyMessage").textContent="Density imehifadhiwa; itasawazishwa mtandao ukipatikana.";
  await sync();upd();
});
$("#saveProjectMetadata")?.addEventListener("click",async()=>{
  const projected_crs=$("#projectCrs").value.trim(),elevation_datum=$("#projectElevationDatum").value.trim();
  if(!projected_crs||!elevation_datum){$("#geologyMessage").textContent="Weka projected CRS na elevation datum ya mradi.";return}
  try{
    const response=await api(`/projects/${encodeURIComponent(S.pid)}/metadata`,{
      method:"PATCH",body:JSON.stringify({projected_crs,coordinate_units:$("#projectUnits").value,elevation_datum})
    });
    const project=await response.json();
    $("#projectCrs").value=project.projected_crs;
    $("#projectElevationDatum").value=project.elevation_datum;
    $("#geologyMessage").textContent="CRS na elevation datum zimehifadhiwa kwenye historia ya ukaguzi.";
    await meta(`projects:${S.user}`, (await getMeta(`projects:${S.user}`)||[]).map(item=>item.id===project.id?{...item,...project}:item));
  }catch(error){$("#geologyMessage").textContent=`Haikuweza kuhifadhi mipangilio ya mradi: ${error.message}`}
});
let structurePos=null;
$("#structureGps")?.addEventListener("click",async()=>{
  try{const c=await bestFix({onUpdate:b=>{$("#geologyMessage").textContent=`GPS ya jiolojia ~${Math.round(b.accuracy)} m`}});structurePos=c;$("#geologyMessage").textContent=`GPS ya jiolojia imechukuliwa (~${Math.round(c.accuracy)} m)`}
  catch(e){$("#geologyMessage").textContent="GPS ya jiolojia imeshindikana"}
});
$("#saveStructure")?.addEventListener("click",async()=>{
  const strike=$("#structureStrike").value, dip=$("#structureDip").value, dipDirection=$("#structureDipDirection").value;
  if(!structurePos){$("#geologyMessage").textContent="Chukua GPS ya kipimo cha jiolojia kwanza.";return}
  if((strike===""&&dip!=="")||(strike!==""&&dip==="")){$("#geologyMessage").textContent="Weka strike na dip pamoja.";return}
  if(strike!==""&&(+strike<0||+strike>360||+dip<0||+dip>90)){$("#geologyMessage").textContent="Strike iwe 0–360° na dip iwe 0–90°.";return}
  if(dipDirection!==""&&(+dipDirection<0||+dipDirection>360)){$("#geologyMessage").textContent="Dip direction iwe 0–360°.";return}
  if(strike!==""&&dipDirection!==""){
    const expected=(+strike+90)%360;
    const difference=Math.abs((((+dipDirection-expected+180)%360)-180));
    if(difference>5){$("#geologyMessage").textContent="Dip direction haikubaliani na Right-Hand-Rule: expected strike + 90°.";return}
  }
  const payload={kind:$("#structureKind").value,lat:structurePos.latitude,lon:structurePos.longitude,
    elevation_m:structurePos.altitude,strike_deg:strike===""?null:+strike,dip_deg:dip===""?null:+dip,
    dip_direction_deg:dipDirection===""?null:+dipDirection,
    confidence:$("#structureConfidence").value,domain:$("#structureDomain").value.trim().toUpperCase()||null,
    provenance:"field_entry",measurement_note:$("#structureNote").value.trim()||null,
    gps_accuracy_m:structurePos.accuracy,measurement_at_utc:now(),
    measurement_method:$("#structureMethod").value};
  await put('queue',{key:crypto.randomUUID(),record:R('structure',payload),owner:S.user});
  structurePos=null;
  $("#geologyMessage").textContent="Kipimo cha jiolojia kimehifadhiwa.";
  await sync();upd();
});
$("#saveErtSurvey")?.addEventListener("click",async()=>{
  const surveyId=$("#ertSurveyId").value.trim().toUpperCase();
  const spacing=Number($("#ertSpacing").value),datum=$("#ertDatum").value.trim();
  if(!surveyId){$("#geologyMessage").textContent="Weka Survey ID.";return}
  if(!Number.isFinite(spacing)||spacing<=0||!datum){$("#geologyMessage").textContent="Weka electrode spacing chanya na survey elevation datum.";return}
  const payload={survey_id:surveyId,method:"ERT",array_type:$("#ertArray").value.trim()||null,
    electrode_spacing_m:spacing,datum};
  await put('queue',{key:crypto.randomUUID(),record:R('ert_survey',payload),owner:S.user});
  $("#geologyMessage").textContent="ERT survey imehifadhiwa.";
  await sync();upd();
});
$("#saveErtElectrode")?.addEventListener("click",async()=>{
  const surveyId=$("#ertSurveyId").value.trim().toUpperCase(),index=Number($("#ertElectrodeIndex").value);
  const easting=Number($("#ertElectrodeE").value),northing=Number($("#ertElectrodeN").value),elevation=Number($("#ertElectrodeZ").value);
  if(!surveyId||!Number.isInteger(index)||index<0||![easting,northing,elevation].every(Number.isFinite)){
    $("#geologyMessage").textContent="Weka Survey ID, index kamili na easting/northing/elevation halali; elevation haitabashiriwa.";return
  }
  const payload={survey_id:surveyId,electrode_index:index,easting,northing,elevation_m:elevation,quality:$("#ertElectrodeQuality").value};
  await put('queue',{key:crypto.randomUUID(),record:R('ert_electrode',payload),owner:S.user});
  $("#geologyMessage").textContent="Electrode imehifadhiwa; itaingia survey baada ya sync.";
  await sync();upd();
});
$("#saveErtMeasurement")?.addEventListener("click",async()=>{
  const surveyId=$("#ertSurveyId").value.trim().toUpperCase();
  const indexes=["#ertA","#ertB","#ertM","#ertN"].map(id=>Number($(id).value));
  const sequence=$("#ertMeasureSequence").value===""?null:Number($("#ertMeasureSequence").value);
  const current=$("#ertCurrent").value===""?null:Number($("#ertCurrent").value);
  const voltage=$("#ertVoltage").value===""?null:Number($("#ertVoltage").value);
  const rhoa=$("#ertRhoa").value===""?null:Number($("#ertRhoa").value);
  if(!surveyId||!indexes.every(Number.isInteger)||new Set(indexes).size!==4){
    $("#geologyMessage").textContent="Weka Survey ID na A/B/M/N index nne tofauti.";return
  }
  if(sequence!==null&&(!Number.isInteger(sequence)||sequence<0)||
     current!==null&&(!Number.isFinite(current)||current<=0)||
     voltage!==null&&(!Number.isFinite(voltage)||voltage===0)||
     rhoa!==null&&(!Number.isFinite(rhoa)||rhoa<=0)){
    $("#geologyMessage").textContent="Sequence, current, voltage au apparent resistivity si sahihi.";return
  }
  const payload={survey_id:surveyId,a_index:indexes[0],b_index:indexes[1],m_index:indexes[2],n_index:indexes[3],
    quality:$("#ertQuality").value};
  if(sequence!==null)payload.sequence=sequence;
  if(current!==null)payload.current_a=current;
  if(voltage!==null)payload.voltage_v=voltage;
  if(rhoa!==null)payload.apparent_resistivity_ohm_m=rhoa;
  if(rhoa===null&&!(current!==null&&voltage!==null)){ $("#geologyMessage").textContent="Weka apparent resistivity au current pamoja na voltage.";return}
  await put('queue',{key:crypto.randomUUID(),record:R('ert_measurement',payload),owner:S.user});
  $("#geologyMessage").textContent="ERT measurement imehifadhiwa; inversion itahitaji apparent resistivity na quality=good.";
  await sync();upd();
});
$("#importGeologyCsv")?.addEventListener("click",async()=>{
  const file=$("#geologyCsvFile").files[0],type=$("#geologyCsvType").value;
  if(!file){$("#geologyMessage").textContent="Chagua faili la CSV.";return}
  const form=new FormData();form.append("record_type",type);form.append("file",file);
  try{const r=await api(`/projects/${S.pid}/geology/csv-import`,{method:"POST",body:form});const result=await r.json();$("#geologyMessage").textContent=`Imeingiza rekodi ${result.imported}.`}
  catch(e){$("#geologyMessage").textContent=e.message}
});
if('serviceWorker'in navigator)navigator.serviceWorker.register('/sw.js');
(async()=>{try{await init();document.dispatchEvent(new Event('chimba-ready'));show(S.tok&&S.pid&&S.user?'home':'login',1);upd();if(S.tok&&S.pid)sync()}catch(e){console.error(e);show('login',1)}})();
