let selectedSample=null;
const typeNames={rock_chip:'Rock chip',soil:'Udongo',stream_sediment:'Mchanga wa mto',channel:'Channel',surface:'Sampuli ya uso'};
const sampleCacheKey=()=>`samples:${S.user}:${S.pid}`;
const normalizedId=value=>String(value||'').trim().toUpperCase();
const sampleIdFromRecord=record=>record?.payload?.sample_id||record?.sample_id||null;

async function loadProjects(){
  const selector=$('#projectSelect');
  let projects=[];
  if(navigator.onLine&&S.tok){
    projects=await(await api('/projects')).json();
    await meta(`projects:${S.user}`,projects);
  }else projects=await getMeta(`projects:${S.user}`)||[];
  selector.innerHTML=projects.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');
  if(!projects.length)return;
  if(!projects.some(p=>p.id===S.pid))S.pid=projects[0].id;
  selector.value=S.pid;
}

async function sampleRows(){
  const key=sampleCacheKey();
  let rows=await getMeta(key)||[];
  if(navigator.onLine&&S.tok){
    try{
      const response=await(await api(`/projects/${encodeURIComponent(S.pid)}/samples`)).json();
      rows=response.samples||[];
      await meta(key,rows);
    }catch(error){
      if(!rows.length)throw error;
    }
  }
  const pending=(await q()).filter(record=>record.record_type==='sample');
  const pendingAssays=(await q()).filter(record=>record.record_type==='assay');
  const byId=new Map(rows.map(row=>[normalizedId(row.sample_id),row]));
  for(const record of pending){
    const id=normalizedId(sampleIdFromRecord(record));
    if(id&&!byId.has(id)){
      const payload=record.payload;
      byId.set(id,{sample_id:id,record_uuid:record.record_uuid,sample_type:payload.sample_type,lat:payload.lat,lon:payload.lon,latest_assay:null,qa_status:'not_assessed',attachment_count:0,sync_status:'pending'});
    }
  }
  const assayGroups=new Map();
  for(const record of pendingAssays){
    const id=normalizedId(sampleIdFromRecord(record));
    if(!assayGroups.has(id))assayGroups.set(id,[]);
    assayGroups.get(id).push(record.payload);
  }
  for(const [id,queued] of assayGroups){
    const row=byId.get(id);
    if(!row)continue;
    const latest=row.latest_assay;
    const primary=[...(latest&&(latest.qa_role||'primary')==='primary'?[latest]:[]),...queued.filter(assay=>(assay.qa_role||'primary')==='primary')];
    if(row.assay_status!=='conflicting_or_multiple_assays'&&row.assay_status!=='conflicting_detection_limits'&&primary.length>1){
      const allBelow=primary.every(assay=>assay.below_detection);
      if(allBelow){
        if(new Set(primary.map(assay=>`${assay.unit}:${assay.detection_limit}`)).size>1)row.assay_status='conflicting_detection_limits';
      }else if(primary.some(assay=>assay.below_detection)){
        row.assay_status='conflicting_or_multiple_assays';
      }else{
        const signatures=new Set(primary.map(assay=>JSON.stringify([assay.value_num,assay.unit,assay.lab_name,assay.certificate_ref,assay.method])));
        if(signatures.size>1)row.assay_status='conflicting_or_multiple_assays';
      }
    }
    row.latest_assay={...queued[queued.length-1],pending:true};
  }
  return [...byId.values()].sort((a,b)=>a.sample_id.localeCompare(b.sample_id));
}

async function sampleSyncStatus(sample){
  const id=normalizedId(sample.sample_id);
  const pending=(await q()).filter(record=>normalizedId(sampleIdFromRecord(record))===id);
  const rejected=(await all('rejected')).filter(item=>item.owner===S.user&&item.project_id===S.pid&&normalizedId(sampleIdFromRecord(item.record))===id);
  const photos=(await all('photos')).filter(item=>item.owner===S.user&&item.project_id===S.pid&&normalizedId(item.sample_id)===id);
  if(rejected.length)return 'Inahitaji ukaguzi';
  if(pending.length||photos.length)return 'Inasubiri kusawazishwa';
  return sample.sync_status==='synced'?'Imesawazishwa':'Hali haijulikani';
}

async function renderSamples(){
  if(!S.user||!S.pid)return;
  let rows;
  try{rows=await sampleRows()}
  catch(error){$('#sampleList').innerHTML=`<p class="msg">${esc(error.message)}</p>`;return}
  const search=normalizedId($('#sampleSearch').value);
  const kind=$('#sampleTypeFilter').value;
  const visible=rows.filter(row=>(!search||normalizedId(row.sample_id).includes(search))&&(!kind||row.sample_type===kind));
  if(!visible.length){
    $('#sampleList').innerHTML='<p class="note">Hakuna sampuli zinazolingana. Hifadhi sampuli mpya au jaribu kichujio kingine.</p>';
    return;
  }
  const cards=await Promise.all(visible.map(async row=>{
    const status=await sampleSyncStatus(row);
    const conflicting=['conflicting_or_multiple_assays','conflicting_detection_limits'].includes(row.assay_status);
    const assay=conflicting?'Assays zinakinzana — hakuna iliyochaguliwa':row.latest_assay?`${row.latest_assay.value_num} ${row.latest_assay.unit}${row.latest_assay.pending?' (inasubiri)':''}`:'Hakuna assay bado';
    return `<button class="sample-card" data-sample="${esc(row.sample_id)}"><b>${esc(row.sample_id)}</b><span>${esc(typeNames[row.sample_type]||row.sample_type||'Aina haijulikani')} · ${esc(assay)}</span><span class="status">${esc(status)} · QA/QC: ${esc(row.qa_status||'not_assessed')}</span></button>`;
  }));
  $('#sampleList').innerHTML=cards.join('');
}

async function openSample(sampleId,stay=false){
  let row;
  try{row=(await sampleRows()).find(item=>normalizedId(item.sample_id)===normalizedId(sampleId))}
  catch(error){alert(`Sampuli haikuweza kupakiwa: ${error.message}`);return}
  if(!row)return;
  selectedSample=row;
  $('#detailHeading').textContent=`Sampuli ${row.sample_id}`;
  const conflicting=['conflicting_or_multiple_assays','conflicting_detection_limits'].includes(row.assay_status);
  const assay=conflicting?'<br><b>Assay:</b> Kuna matokeo yanayokinzana; hakuna thamani iliyochaguliwa.':row.latest_assay?`<br><b>Assay ya karibuni:</b> ${esc(row.latest_assay.value_num)} ${esc(row.latest_assay.unit)}${row.latest_assay.pending?' (inasubiri)':''}`:'';
  $('#sampleInfo').innerHTML=`<b>Aina:</b> ${esc(typeNames[row.sample_type]||row.sample_type)}<br><b>Eneo:</b> ${Number.isFinite(row.lat)?`${row.lat.toFixed(5)}, ${row.lon.toFixed(5)}`:'halijahifadhiwa'}<br><b>Hali ya usawazishaji:</b> ${esc(await sampleSyncStatus(row))}<br><b>QA/QC:</b> ${esc(row.qa_status||'not_assessed')}<br><b>Picha:</b> ${Number(row.attachment_count||0)}${assay}`;
  $('#assayMessage').textContent='';
  ['#assayValue','#assayLab','#assayCertificate','#assayMethod','#assayBatch','#detectionLimit','#certifiedValue','#duplicateSample'].forEach(id=>$(id).value='');
  $('#assayUnit').value='g/t';
  $('#qaRole').value='primary';
  $('#belowDetection').checked=false;
  $('#tolerance').value='10';
  $('#qaRole').dispatchEvent(new Event('change'));
  show('sampleDetail',stay);
}

function formNumber(id){
  const value=$(id).value.trim();
  return value===''?null:Number(value);
}

async function saveLaterAssay(){
  const error=$('#assayMessage');
  if(!selectedSample){error.textContent='Chagua sampuli kwanza.';return}
  const value=formNumber('#assayValue');
  const role=$('#qaRole').value;
  const below=$('#belowDetection').checked;
  const limit=formNumber('#detectionLimit');
  const certified=formNumber('#certifiedValue');
  const tolerance=formNumber('#tolerance');
  const duplicate=normalizedId($('#duplicateSample').value);
  const unit=$('#assayUnit').value.trim();
  if(value===null||!Number.isFinite(value)||value<0){error.textContent='Weka thamani ya assay isiyo hasi.';return}
  if(!unit){error.textContent='Weka kipimo cha assay.';return}
  if(below&&(limit===null||!Number.isFinite(limit)||limit<0||value>limit)){error.textContent='Chini ya kikomo huhitaji detection limit halali, na thamani isiizidi.';return}
  if(!below&&limit!==null&&(!Number.isFinite(limit)||limit<0)){error.textContent='Detection limit si sahihi.';return}
  if(role==='standard'&&(certified===null||!Number.isFinite(certified)||certified<=0)){error.textContent='Standard inahitaji certified value iliyo chanya.';return}
  if(role==='duplicate'&&(!duplicate||duplicate===normalizedId(selectedSample.sample_id))){error.textContent='Duplicate inahitaji namba ya sampuli nyingine.';return}
  if(tolerance===null||!Number.isFinite(tolerance)||tolerance<=0||tolerance>100){error.textContent='Uvumilivu uwe zaidi ya 0 na usizidi 100%.';return}
  const record=R('assay',{
    sample_id:normalizedId(selectedSample.sample_id),value_num:value,unit,
    lab_name:$('#assayLab').value.trim()||null,certificate_ref:$('#assayCertificate').value.trim()||null,
    method:$('#assayMethod').value.trim()||null,detection_limit:limit,below_detection:below,
    qa_role:role,certified_value:role==='standard'?certified:null,
    duplicate_of_sample_id:role==='duplicate'?duplicate:null,tolerance_pct:tolerance,
    batch_id:$('#assayBatch').value.trim()||null,
  });
  await put('queue',{key:record.record_uuid,record,owner:S.user});
  error.textContent=navigator.onLine?'Matokeo yamehifadhiwa; yanasawazishwa.':'Yamehifadhiwa kwenye kifaa na yatasawazishwa mtandao ukipatikana.';
  await sync();
  await openSample(selectedSample.sample_id,true);
}

async function refreshConflicts(){
  const target=$('#conflictList');
  if(!target||!S.user||!S.pid)return;
  if(!navigator.onLine||!S.tok){
    target.hidden=true;
    return;
  }
  try{
    const conflicts=await(await api(`/projects/${encodeURIComponent(S.pid)}/conflicts`)).json();
    for(const item of await all('conflicts')){
      if(item.owner===S.user&&item.project_id===S.pid){
        const conflictId=item.conflict?.record_uuid;
        if(conflictId)await del('rejected',conflictId);
        await del('conflicts',item.key);
      }
    }
    for(const conflict of conflicts)await put('conflicts',{key:String(conflict.id),owner:S.user,project_id:S.pid,conflict});
  }catch(error){
    if(error.status===403){
      target.hidden=false;
      target.innerHTML='<b>Utatuzi wa migongano</b><p class="note">Unahitaji ruhusa ya reviewer. Mwombe msimamizi au mkaguzi wa mradi ashughulikie conflict.</p>';
      return;
    }
    target.hidden=false;
    target.innerHTML=`<p class="msg">${esc(error.message)}</p>`;
    return;
  }
  const items=(await all('conflicts')).filter(item=>item.owner===S.user&&item.project_id===S.pid);
  target.hidden=!items.length;
  target.innerHTML=items.map(item=>{
    const conflict=item.conflict;
    const payload=typeof conflict.incoming_json==='string'
      ? JSON.parse(conflict.incoming_json||'{}')
      : conflict.incoming_json||{};
    const sampleId=payload.sample_id||conflict.record_uuid;
    return `<article class="conflict-card"><b>${esc(sampleId)}</b><p>Rekodi ya kifaa inakinzana na seva. Hifadhi toleo la seva au kataa mabadiliko yanayosubiri.</p><button class="btn o" data-resolve="${conflict.id}" data-resolution="keep_server">Hifadhi la seva</button><button class="btn o" data-resolve="${conflict.id}" data-resolution="rejected">Kataa toleo la kifaa</button></article>`;
  }).join('');
}

async function resolveConflict(id,resolution){
  const response=await api(`/projects/${encodeURIComponent(S.pid)}/conflicts/${encodeURIComponent(id)}/resolve`,{
    method:'POST',body:JSON.stringify({resolution}),
  });
  if(response.ok){
    await del('conflicts',String(id));
    await refreshConflicts();
    await sync();
    await renderSamples();
  }
}

function renderGrid(grid){
  const canvas=$('#jobGrid');
  if(!Array.isArray(grid)||!grid.length||!Array.isArray(grid[0])){
    canvas.hidden=true;
    return;
  }
  const rows=grid.length,cols=grid[0].length;
  const values=grid.flat().filter(Number.isFinite);
  if(!values.length){canvas.hidden=true;return}
  const min=Math.min(...values),max=Math.max(...values),cell=12;
  canvas.width=cols*cell;canvas.height=rows*cell;canvas.hidden=false;
  const context=canvas.getContext('2d');
  for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
    if(grid[y][x]===null||!Number.isFinite(Number(grid[y][x]))){context.fillStyle='#e3e6e3';context.fillRect(x*cell,y*cell,cell,cell);continue}   /* far from any sample: left blank, not guessed */
    const value=Number(grid[y][x]);
    const ratio=max===min ? 0.5 : (value-min)/(max-min);
    context.fillStyle=`hsl(${240-240*ratio} 75% 48%)`;
    context.fillRect(x*cell,y*cell,cell,cell);
  }
}

let blockModelRotation={x:-0.55,y:0.65},blockModelDrag=null;
function renderBlockModel3D(blocks){
  const canvas=$('#blockModel3d');
  if(!Array.isArray(blocks)||!blocks.length){canvas.hidden=true;return}
  canvas.hidden=false;canvas.width=900;canvas.height=560;
  const ctx=canvas.getContext('2d');
  const visible=blocks.length>3500?blocks.filter((_,i)=>i%Math.ceil(blocks.length/3500)===0):blocks;
  const xs=visible.map(b=>b.x),ys=visible.map(b=>b.y),zs=visible.map(b=>b.z);
  const centre=[(Math.min(...xs)+Math.max(...xs))/2,(Math.min(...ys)+Math.max(...ys))/2,(Math.min(...zs)+Math.max(...zs))/2];
  const size=Math.max(...xs)-Math.min(...xs),sizeY=Math.max(...ys)-Math.min(...ys),sizeZ=Math.max(...zs)-Math.min(...zs);
  const span=Math.max(size,sizeY,sizeZ,1),scale=360/span;
  const rx=blockModelRotation.x,ry=blockModelRotation.y;
  const project=(x,y,z)=>{
    x=(x-centre[0])*scale;y=(y-centre[1])*scale;z=(z-centre[2])*scale;
    const x1=x*Math.cos(ry)-y*Math.sin(ry),y1=x*Math.sin(ry)+y*Math.cos(ry);
    const y2=y1*Math.cos(rx)-z*Math.sin(rx),z2=y1*Math.sin(rx)+z*Math.cos(rx);
    return [450+x1,285-y2,z2];
  };
  const grades=visible.map(b=>b.grade_gpt),lo=Math.min(...grades),hi=Math.max(...grades);
  const ordered=visible.map(b=>({b,p:project(b.x,b.y,b.z)})).sort((a,b)=>a.p[2]-b.p[2]);
  ctx.clearRect(0,0,canvas.width,canvas.height);ctx.fillStyle='#f4f7f5';ctx.fillRect(0,0,canvas.width,canvas.height);
  for(const item of ordered){
    const b=item.b,h=b.block_size_m*scale/2;
    const corners=[[-h,-h,-h],[h,-h,-h],[h,h,-h],[-h,h,-h],[-h,-h,h],[h,-h,h],[h,h,h],[-h,h,h]].map(v=>project(b.x+v[0]/scale,b.y+v[1]/scale,b.z+v[2]/scale));
    const t=hi===lo ? .5 : (b.grade_gpt-lo)/(hi-lo),color=`hsl(${120-120*t} 68% 45%)`;
    const faces=[[4,5,6,7],[1,2,6,5],[2,3,7,6]];
    faces.forEach((face,i)=>{ctx.beginPath();face.forEach((idx,j)=>{const p=corners[idx];if(j===0)ctx.moveTo(p[0],p[1]);else ctx.lineTo(p[0],p[1])});ctx.closePath();ctx.fillStyle=i===0?color:`hsl(${120-120*t} 55% ${i===1?37:30}%)`;ctx.fill();ctx.strokeStyle='rgba(20,40,30,.22)';ctx.stroke()});
  }
  ctx.fillStyle='#14211b';ctx.font='16px sans-serif';ctx.fillText('3D block model · buruta kuzungusha',18,28);
  ctx.font='12px sans-serif';ctx.fillText(`${visible.length} / ${blocks.length} blocks zinaonyeshwa · rangi: grade g/t`,18,48);
}
function renderSurfaceMeshes3D(meshes){
  const canvas=$('#blockModel3d');if(!Array.isArray(meshes)||!meshes.length){canvas.hidden=true;return}
  const vertexSets=meshes.map(m=>Array.isArray(m.vertices)?m.vertices:[]).filter(v=>v.length);
  if(!vertexSets.length){canvas.hidden=true;return}
  const all=vertexSets.flat(),bounds=[0,1,2].map(i=>[Math.min(...all.map(v=>v[i])),Math.max(...all.map(v=>v[i]))]);
  const centre=bounds.map(b=>(b[0]+b[1])/2),span=Math.max(...bounds.map(b=>b[1]-b[0]),1),scale=360/span;
  const rx=blockModelRotation.x,ry=blockModelRotation.y;
  const project=v=>{let x=(v[0]-centre[0])*scale,y=(v[1]-centre[1])*scale,z=(v[2]-centre[2])*scale;const xx=x*Math.cos(ry)-y*Math.sin(ry),yy=x*Math.sin(ry)+y*Math.cos(ry);const y2=yy*Math.cos(rx)-z*Math.sin(rx),z2=yy*Math.sin(rx)+z*Math.cos(rx);return [450+xx,285-y2,z2]};
  const faces=[];meshes.forEach((mesh,index)=>{const vertices=mesh.vertices||[],triangles=mesh.triangles||[];const stride=Math.max(1,Math.ceil(triangles.length/25000));for(let i=0;i<triangles.length;i+=stride){const tri=triangles[i];if(!Array.isArray(tri)||tri.length!==3||tri.some(n=>!vertices[n]))continue;const pts=tri.map(n=>project(vertices[n]));faces.push({pts,depth:(pts[0][2]+pts[1][2]+pts[2][2])/3,index})}});
  faces.sort((a,b)=>a.depth-b.depth);canvas.width=900;canvas.height=560;canvas.hidden=false;const ctx=canvas.getContext('2d');ctx.clearRect(0,0,900,560);ctx.fillStyle='#f4f7f5';ctx.fillRect(0,0,900,560);
  for(const face of faces){ctx.beginPath();face.pts.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();ctx.fillStyle=`hsla(${(face.index*67+195)%360},58%,48%,.72)`;ctx.fill();ctx.strokeStyle='rgba(20,40,30,.16)';ctx.stroke()}
  ctx.fillStyle='#14211b';ctx.font='16px sans-serif';ctx.fillText('GemPy · 3D geological contact surfaces · buruta kuzungusha',18,28);ctx.font='12px sans-serif';ctx.fillText(`${meshes.length} surfaces · ${faces.length} triangles zinazoonyeshwa`,18,48);
}
$('#blockModel3d').addEventListener('pointerdown',event=>{blockModelDrag={x:event.clientX,y:event.clientY};event.currentTarget.setPointerCapture(event.pointerId)});
$('#blockModel3d').addEventListener('pointermove',event=>{if(!blockModelDrag)return;const dx=event.clientX-blockModelDrag.x,dy=event.clientY-blockModelDrag.y;blockModelDrag={x:event.clientX,y:event.clientY};blockModelRotation.y+=dx*.008;blockModelRotation.x=Math.max(-1.5,Math.min(1.5,blockModelRotation.x+dy*.008));if(window.lastResourceBlocks)renderBlockModel3D(window.lastResourceBlocks);else if(window.lastSurfaceMeshes)renderSurfaceMeshes3D(window.lastSurfaceMeshes)});
$('#blockModel3d').addEventListener('pointerup',()=>blockModelDrag=null);
$('#blockModel3d').addEventListener('pointercancel',()=>blockModelDrag=null);
$('#jobEngine').addEventListener('change',()=>{
  const selectedEngine=$('#jobEngine').value;
  const resource=selectedEngine==='resource_block_model';
  const ert=selectedEngine==='pygimli';
  const needsDrillholes=resource||selectedEngine==='gempy'||selectedEngine==='loopstructural'||selectedEngine==='downhole_composite';
  const needsDip=resource||selectedEngine==='gempy'||selectedEngine==='loopstructural';
  $('#resourceOptions').hidden=!resource;$('#drillOptions').hidden=!needsDip;$('#ertOptions').hidden=!ert;$('#jobSampleType').disabled=needsDrillholes||ert||selectedEngine==='orientation';$('#jobSampleTypeLabel').hidden=needsDrillholes||ert||selectedEngine==='orientation';
  $('#jobGrid').hidden=true;if(!resource)$('#blockModel3d').hidden=true;
});

/* ---- shared helpers: records known on this device (server copy + not-yet-synced queue) ---- */
async function knownPayloads(type){
  const found=new Map();
  for(const item of await all('serverRecords'))if(item.record?.project_id===S.pid&&item.record.record_type===type)found.set(item.record.record_uuid,item.record.payload||{});
  for(const record of await q())if(record.record_type===type)found.set(record.record_uuid,record.payload||{});
  return [...found.values()];
}

async function suggestSampleId(){
  const ids=[...(await knownPayloads('sample')).map(p=>String(p.sample_id||''))];
  let best=null;
  for(const id of ids){const m=/^(.*?)(\d+)$/.exec(id);if(m){const n=parseInt(m[2],10);if(!best||n>=best.n)best={prefix:m[1],n,width:m[2].length}}}
  return best?best.prefix+String(best.n+1).padStart(best.width,'0'):'';
}
async function refreshNextId(){
  if(!S.user||!S.pid||!idb)return;
  const next=await suggestSampleId(),button=$('#useNextId');
  if(!button)return;
  button.hidden=!next;button.dataset.next=next;
  button.textContent=next?`Tumia namba inayofuata: ${next}`:'Tumia namba inayofuata';
}

async function renderHoles(){
  const box=$('#holeList');
  if(!S.user||!S.pid){box.innerHTML='';return}
  const [collars,surveys,intervals]=await Promise.all([knownPayloads('collar'),knownPayloads('survey'),knownPayloads('interval')]);
  const holes=new Map();
  const ensure=id=>{if(!holes.has(id))holes.set(id,{id,collar:null,surveys:[],assay:[],lith:[]});return holes.get(id)};
  for(const c of collars)if((c.kind||'hole')==='hole')ensure(String(c.hole_id).toUpperCase()).collar=c;
  for(const x of surveys)ensure(String(x.hole_id).toUpperCase()).surveys.push(Number(x.depth_m));
  for(const i of intervals)ensure(String(i.hole_id).toUpperCase())[i.kind==='assay'?'assay':'lith'].push(i);
  if(!holes.size){box.innerHTML='<p class="note">Hakuna mashimo bado. Anza na “Drillholes / Mashimo” → collar.</p>';return}
  const metres=list=>list.reduce((sum,i)=>sum+Math.max(0,Number(i.to_m)-Number(i.from_m)),0);
  const cards=[...holes.values()].sort((a,b)=>a.id.localeCompare(b.id)).map(h=>{
    const depth=h.collar?Number(h.collar.depth_m):null,flags=[];
    if(!h.collar)flags.push('⚠ hakuna collar');
    else if(h.collar.elevation_m==null)flags.push('⚠ elevation haipo');
    if(!h.surveys.length)flags.push('⚠ hakuna survey (3D haiwezekani)');
    else if(depth!=null){const s=[...h.surveys].sort((a,b)=>a-b);if(s[0]>0.01||s[s.length-1]<depth-0.01)flags.push('ⓘ survey itaendelezwa hadi mwisho (onyo litatolewa)')}
    if(depth&&h.assay.length){const pct=Math.round(100*metres(h.assay)/depth);if(pct<50)flags.push(`ⓘ assay inafunika ${pct}% ya shimo`)}
    if(h.collar&&h.collar.gps_accuracy_m!=null&&h.collar.gps_accuracy_m>5)flags.push(`ⓘ collar GPS ±${Math.round(h.collar.gps_accuracy_m)} m`);
    const ready=h.collar&&h.collar.elevation_m!=null&&h.surveys.length;
    return `<article class="conflict-card"><b>${esc(h.id)}</b> · ${depth==null?'urefu haujulikani':depth+' m'}<br>Survey ${h.surveys.length} · Assay ${h.assay.length} (${metres(h.assay).toFixed(1)} m) · Lithology ${h.lith.length}<br>${ready?'✓ tayari kwa 3D':'✗ bado si tayari kwa 3D'}${flags.length?'<br>'+flags.map(esc).join('<br>'):''}</article>`;
  });
  box.innerHTML=cards.join('');
}

function parseNumberLines(text,min,max,label){
  const lines=String(text||'').split(/\n/).map(l=>l.trim()).filter(Boolean);
  if(!lines.length)throw new Error(`${label}: weka data (mstari mmoja kwa kila kipimo).`);
  return lines.map((line,index)=>{
    const parts=line.split(/[\s,;]+/).map(Number);
    if(parts.length<min||parts.length>max||!parts.every(Number.isFinite))throw new Error(`${label}, mstari ${index+1}: zinahitajika namba ${min===max?min:min+'-'+max}.`);
    return parts;
  });
}

async function checkReadiness(){
  const box=$('#readinessBox');
  if(!navigator.onLine||!S.tok||!S.pid){box.innerHTML='<p class="note">Inahitaji mtandao na mradi uliochaguliwa.</p>';return}
  box.textContent='Inakagua…';
  try{
    const rows=await(await api(`/projects/${encodeURIComponent(S.pid)}/engine-readiness`)).json();
    box.innerHTML=rows.map(r=>`<article class="conflict-card"><b>${r.ready?'✓':'✗'} ${esc(r.label)}</b>${r.available_in_app?'':' <i>(haipo kwenye app)</i>'}<br>${r.problems.length?r.problems.map(esc).join('<br>'):'Data inatosha.'}</article>`).join('');
  }catch(error){box.textContent=error.message}
}

function renderJobResult(job){
  const resultBox=$('#analysisResult'),engine=job.engine,sampleType=job.params?.sample_type||'';
    const warnings=job.warnings||job.result?.warnings||[];
    let body;
    if(job.status==='done'&&engine==='resource_block_model'){
      const totals=job.result?.above_cutoff||{};
      body=`<b>3D block model — imekamilika</b><p>Method: ${esc(job.result?.estimation_method||'')} · Variogram: ${esc(job.result?.variogram_model||'—')}</p><p>Domain: ${esc(job.result?.domain||'')} · Composites: ${Number(job.result?.composite_count||0)}</p><p>Blocks zilizokadiriwa: ${Number(job.result?.block_count_estimated||0)} · Zisizokadiriwa: ${Number(job.result?.block_count_unestimated||0)}</p><p>Tani juu ya cut-off: ${Number(totals.tonnes||0).toLocaleString(undefined,{maximumFractionDigits:1})} t</p><p>Dhahabu iliyomo (makadirio): ${Number(totals.contained_gold_kg||0).toLocaleString(undefined,{maximumFractionDigits:2})} kg</p><p>Wastani wa grade juu ya cut-off: ${totals.average_grade_gpt==null?'—':Number(totals.average_grade_gpt).toFixed(2)+' g/t'} · Kanuni ya dip: ${esc(job.result?.dip_convention||'')}</p><p>CRS: ${esc(job.result?.crs||'')} · Input hash: ${esc(job.input_hash||'')}</p>${(job.result?.survey_assumptions||[]).length?`<p><b>Survey zilizokadiriwa:</b> ${(job.result.survey_assumptions||[]).length} (angalia maonyo)</p>`:''}`;
      const cv=job.result?.cross_validation||{},tc=job.result?.top_cut||{};
      body+=`<p><b>Top-cut:</b> ${tc.enabled?'umewekwa '+Number(tc.grade_gpt).toFixed(2)+' g/t; composites zilizokatwa '+Number(tc.capped_composite_count):'haijatumika'}</p><p><b>Cross-validation (leave-one-hole-out IDW):</b> mashimo=${Number(cv.hole_count||0)} · folds=${Number(cv.folds||0)} · n=${Number(cv.n||0)} · MAE=${cv.mae_gpt==null?'—':Number(cv.mae_gpt).toFixed(3)+' g/t'} · RMSE=${cv.rmse_gpt==null?'—':Number(cv.rmse_gpt).toFixed(3)+' g/t'}</p><p class="note">${esc(cv.warning||'Cross-validation haipatikani.')}</p><p><b>Cut-off sensitivity:</b></p><table><tr><th>Cut-off (g/t)</th><th>Blocks</th><th>Tani</th><th>Au (kg)</th></tr>${(job.result?.cutoff_sensitivity||[]).map(x=>`<tr><td>${Number(x.cutoff_grade_gpt).toFixed(2)}</td><td>${Number(x.block_count)}</td><td>${Number(x.tonnes).toFixed(1)}</td><td>${Number(x.contained_gold_kg).toFixed(3)}</td></tr>`).join('')}</table>`;
      window.lastResourceBlocks=job.result?.blocks||[];renderBlockModel3D(window.lastResourceBlocks);
    }else if(job.status==='done'&&engine==='orientation'){
      const plane=job.result?.plane||{};
      body=`<b>Wastani wa mwelekeo — imekamilika</b><p>Strike: ${plane.strike_deg==null?'—':Number(plane.strike_deg).toFixed(1)+'°'} · Dip: ${plane.dip_deg==null?'—':Number(plane.dip_deg).toFixed(1)+'°'} · Chanzo: ${esc(plane.source_kind||'')}</p>`;
    }else if(job.status==='done'&&engine==='downhole_composite'){
      const rows=job.result?.composites||[];
      body=`<b>Downhole composites — imekamilika</b><p>Composites: ${rows.length} · urefu: ${Number(job.result?.composite_length_m||0)} m · input hash: ${esc(job.input_hash||'')}</p><table><tr><th>Shimo</th><th>From–To (m)</th><th>Grade</th><th>Coverage</th></tr>${rows.slice(0,100).map(x=>`<tr><td>${esc(x.hole_id)}</td><td>${Number(x.from_m).toFixed(2)}–${Number(x.to_m).toFixed(2)}</td><td>${x.grade==null?'—':Number(x.grade).toFixed(3)+' '+esc(x.unit)}</td><td>${(Number(x.coverage)*100).toFixed(0)}%</td></tr>`).join('')}</table>${rows.length>100?'<p>Inaonyesha rekodi 100 za kwanza; jumla imeonyeshwa juu.</p>':''}`;
    }else if(job.status==='done'&&engine==='pygimli'){
      const rows=(job.result?.rhoa||[]).map((v,i)=>{const m=(job.params?.measurements||[])[i]||{};return `<tr><td>${i+1}</td><td>${esc([m.a,m.b,m.m,m.n].join(','))}</td><td>${Number(v).toFixed(2)}</td></tr>`}).join('');
      body=`<b>pyGIMLi — forward simulation pekee</b><p><b>Haifanyi inversion ya data halisi.</b> Resistivity hizi zimetokana na modeli ya awali uliyoingiza; si tafsiri ya vipimo vya uwandani.</p><p>Electrodes: ${esc(job.result?.electrode_count)} · Vipimo: ${esc(job.result?.measurement_count)}</p><table><tr><th>#</th><th>a,b,m,n</th><th>ρa (Ω·m)</th></tr>${rows}</table>`;
    }else if(job.status==='done'&&(engine==='gempy'||engine==='loopstructural')){
      const meshes=job.result?.surface_meshes||[];
      body=`<b>3D geological model — ${engine==='gempy'?'GemPy':'LoopStructural'}</b><p>Surfaces: ${meshes.length} · ${esc((job.result?.surface_names||[]).join(', '))}</p><p>Input hash: ${esc(job.input_hash||'')} · CRS: ${esc(job.result?.crs||'')}</p>`;
      window.lastSurfaceMeshes=meshes;renderSurfaceMeshes3D(meshes);
    }else if(job.status==='done'){
      body=`<b>${esc(job.engine)} — imekamilika</b><p>${esc(job.result?.trend?.msg||job.result?.method||'Matokeo yamepatikana.')}</p><p>Sample type: ${esc(sampleType||'')} · input hash: ${esc(job.input_hash||'')}</p>`;
      renderGrid(job.result?.values);
    }else body=`<b>Kazi ${esc(job.status)}</b><p>${esc(job.error||'Hakuna maelezo ya ziada.')}</p>`;
    resultBox.innerHTML=body+(warnings.length?`<p><b>Maonyo:</b><br>${warnings.map(esc).join('<br>')}</p>`:'');
}

async function loadRecentJobs(){
  const box=$('#recentJobs');
  if(!box||!S.pid||!S.tok||!navigator.onLine)return;
  try{
    const jobs=await(await api(`/projects/${encodeURIComponent(S.pid)}/jobs?limit=6`)).json();
    box.innerHTML=jobs.length?jobs.map(j=>`<button class="sample-card" data-job="${esc(j.id)}"><b>${esc(j.engine)}</b><span>${esc(j.status)} · ${esc(String(j.created_at||'').slice(0,16).replace('T',' '))}</span><span class="status">${esc(j.error||'')}</span></button>`).join(''):'<p class="note">Hakuna kazi bado.</p>';
  }catch(error){/* offline or no permission: keep previous list */}
}

async function runAnalysis(){
  const resultBox=$('#analysisResult');
  const engine=$('#jobEngine').value;
  try{
    if(!navigator.onLine)throw new Error('Uchambuzi unahitaji mtandao; data zako za field zimehifadhiwa kwenye kifaa.');
    let params={};
    let sampleType=null;
    if(engine==='resource_block_model'){
      params={
        domain:$('#resourceDomain').value.trim()||undefined,
        estimation_method:$('#resourceMethod').value,variogram_model:$('#resourceVariogram').value,
        block_size_m:Number($('#resourceBlockSize').value),
        search_radius_m:Number($('#resourceSearchRadius').value),
        bulk_density_t_m3:$('#resourceDensity').value.trim()===''?null:Number($('#resourceDensity').value),
        cutoff_grade_gpt:Number($('#resourceCutoff').value),
        top_cut_grade_gpt:$('#resourceTopCut').value.trim()===''?null:Number($('#resourceTopCut').value),
        density_by_lithology:$('#resourceDensityMap').value.trim()===''?{}:JSON.parse($('#resourceDensityMap').value),
        sensitivity_cutoffs_gpt:$('#resourceSensitivity').value.split(',').map(v=>Number(v.trim())),
        composite_length_m:1,minimum_coverage:.8,idw_power:2,minimum_neighbours:3,maximum_neighbours:12,
        dip_convention:$('#drillDipConvention').value,allow_survey_extrapolation:true,
      };
      if(Object.values(params).some(v=>typeof v==='number'&&!Number.isFinite(v)))throw new Error('Vigezo vya block model lazima viwe namba halali.');
    }else if(engine==='orientation'||engine==='downhole_composite'){
      params=engine==='downhole_composite'?{composite_length_m:1,minimum_coverage:.8}:{};
    }else if(engine==='pygimli'){
      const electrodes=parseNumberLines($('#ertElectrodes').value,2,3,'Electrodes').map(p=>[p[0],p[1],p[2]??0]);
      if(electrodes.length<4)throw new Error('ERT inahitaji electrodes 4 au zaidi.');
      const analysisType=$('#ertAnalysisType').value;
      const measurements=parseNumberLines($('#ertMeasurements').value,4,5,'Vipimo').map(p=>{
        const indices=p.slice(0,4);
        if(!indices.every(Number.isInteger)||indices.some(i=>i<0||i>=electrodes.length))throw new Error('Nambari za electrode kwenye vipimo ziwe nzima na ndani ya orodha ya electrodes.');
        const rhoa=p.length===5?p[4]:null;
        if(analysisType==='inversion'&&rhoa===null)throw new Error('Kwa measured-data inversion, ongeza apparent resistivity kama thamani ya 5 kwenye kila mstari wa kipimo.');
        if(rhoa!==null&&(!Number.isFinite(rhoa)||rhoa<=0))throw new Error('Apparent resistivity lazima iwe namba zaidi ya sifuri.');
        return{a:indices[0],b:indices[1],m:indices[2],n:indices[3],rhoa};
      });
      if(!measurements.length)throw new Error('Weka angalau kipimo kimoja.');
      params={analysis_type:analysisType==='inversion'?'inversion':'forward',electrodes,measurements};
    }else if(engine==='gempy'||engine==='loopstructural'){
      params={derive_from_drillholes:true,extent_padding_m:10,resolution:[20,20,20],dip_convention:$('#drillDipConvention').value,allow_survey_extrapolation:true};
    }else{
      const analysis=await(await api(`/projects/${encodeURIComponent(S.pid)}/analysis`)).json();
      const types=analysis.trend.available_sample_types||[];
      sampleType=$('#jobSampleType').value;
      if(types.length>1&&!sampleType)throw new Error('Chagua aina ya sampuli; aina tofauti hazichanganywi.');
      if(!sampleType&&types.length===1)sampleType=types[0];
      if(!sampleType)throw new Error('Hakuna aina ya sampuli yenye assays halali ya g/t.');
      params={sample_type:sampleType};
    }
    resultBox.textContent='Kazi imetumwa. Inasubiri matokeo…';
    $('#jobGrid').hidden=true;$('#blockModel3d').hidden=true;window.lastResourceBlocks=null;window.lastSurfaceMeshes=null;
    const queued=await(await api('/jobs',{method:'POST',body:JSON.stringify({project_id:S.pid,engine,params})})).json();
    let job=null;
    for(let attempt=0;attempt<180;attempt++){
      job=await(await api(`/jobs/${encodeURIComponent(queued.id)}`)).json();
      if(['done','rejected','failed'].includes(job.status))break;
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
    if(!job||!['done','rejected','failed'].includes(job.status)){
      resultBox.textContent=`Kazi ${queued.id} bado inachakatwa. Fungua tena uchambuzi kuona hali.`;return;
    }
    renderJobResult(job);loadRecentJobs();
  }catch(error){resultBox.innerHTML=`<p class="msg">${esc(error.message)}</p>`;}
}

async function logoutSecurely(){
  if(!navigator.onLine){alert('Mtandao unahitajika ili seva ibatilishe session. Data zako za nje ya mtandao zitabaki salama; jaribu tena ukiwa mtandaoni.');return}
  try{
    await api('/auth/logout',{method:'POST',body:JSON.stringify({refresh_token:S.refresh||null})});
    delete S.tok;delete S.refresh;delete S.user;delete S.pid;
    hist=['login'];show('login',1);
  }catch(error){alert(`Hatuwezi kuthibitisha logout: ${error.message}`)}
}

const originalShow=show;
show=(name,back)=>{
  originalShow(name,back);
  if(name==='mysamples')renderSamples();
  if(name==='holes')renderHoles();
  if(name==='analysis')loadRecentJobs();
  if(name==='add')refreshNextId();
};
const originalEnsure=ensure;
ensure=async()=>{
  await originalEnsure();
  await loadProjects();
};
const originalSync=sync;
sync=async(...args)=>{
  await originalSync(...args);
  if(!idb||!S.user||!S.pid)return;
  await Promise.all([renderSamples(),refreshConflicts()]);
};
$('#retrySync').onclick=sync;

document.addEventListener('chimba-ready',async()=>{
  try{await loadProjects()}catch(error){if(navigator.onLine)$('#qn').textContent=error.message}
  $('#projectSelect').addEventListener('change',async event=>{
    S.pid=event.target.value;
    await sync();
    await renderSamples();
    await refreshConflicts();
  });
  $('#sampleSearch').addEventListener('input',renderSamples);
  $('#sampleTypeFilter').addEventListener('change',renderSamples);
  $('#refreshSamples').addEventListener('click',renderSamples);
  $('#sampleList').addEventListener('click',event=>{
    const button=event.target.closest('[data-sample]');
    if(button)openSample(button.dataset.sample);
  });
  $('#saveAssay').addEventListener('click',saveLaterAssay);
  $('#qaRole').addEventListener('change',()=>{
    const role=$('#qaRole').value;
    if(role!=='primary')$('#belowDetection').checked=false;
    $('#certifiedValue').disabled=role!=='standard';
    $('#duplicateSample').disabled=role!=='duplicate';
    $('#belowDetection').disabled=role!=='primary';
    $('#detectionLimit').disabled=role!=='primary'||!$('#belowDetection').checked;
  });
  $('#belowDetection').addEventListener('change',()=>{
    $('#detectionLimit').disabled=!$('#belowDetection').checked||$('#qaRole').value!=='primary';
  });
  $('#conflictList').addEventListener('click',async event=>{
    const button=event.target.closest('[data-resolve]');
    if(!button)return;
    button.disabled=true;
    try{await resolveConflict(button.dataset.resolve,button.dataset.resolution)}
    catch(error){alert(`Conflict haijatatuliwa: ${error.message}`);button.disabled=false}
  });
  $('#runAnalysis').addEventListener('click',runAnalysis);
  let collarPosition=null;
  $('#collarGps').addEventListener('click',async()=>{
    $('#collarGpsStatus').textContent='Inatafuta GPS… subiri kwa usahihi bora';
    try{
      const fix=await bestFix({target:5,maxMs:25000,onUpdate:b=>{$('#collarGpsStatus').textContent=`Inaboresha… ±${Math.round(b.accuracy)} m`}});
      collarPosition=fix;
      const altitudeNote=fix.altitude!==null&&$('#collarElevation').value==='';
      if(altitudeNote)$('#collarElevation').value=fix.altitude.toFixed(2);
      $('#collarGpsStatus').textContent=`GPS: ${fix.latitude.toFixed(6)}, ${fix.longitude.toFixed(6)} · usahihi ±${Math.round(fix.accuracy)} m${fix.accuracy>10?' (si nzuri; sogea eneo wazi)':''}${altitudeNote?' · elevation imejazwa kutoka simu: ni makadirio, ibadilishe na thamani ya DGPS/survey':''}`;
    }catch(error){$('#collarGpsStatus').textContent=error.message&&error.message.includes('GPS ya browser')?error.message:'GPS imeshindwa. Washa location na ujaribu tena.'}
  });
  const queueDrillholeRecord=async(type,payload)=>{
    if(!S.user||!S.pid)throw new Error('Ingia na uchague mradi kwanza.');
    const record=R(type,payload);
    await put('queue',{key:record.record_uuid,record,owner:S.user});
    await sync();upd();
    $('#drillholeMessage').textContent=navigator.onLine?'Rekodi imehifadhiwa na kutumwa kusawazishwa.':'Rekodi imehifadhiwa kwenye simu; itasawazishwa mtandao ukipatikana.';
  };
  $('#saveCollar').addEventListener('click',async()=>{
    try{
      const hole=$('#collarHole').value.trim().toUpperCase(),depth=Number($('#collarDepth').value),elevation=Number($('#collarElevation').value);
      if(!hole||!collarPosition)throw new Error('Weka namba ya shimo na chukua GPS ya collar.');
      if(!Number.isFinite(depth)||depth<=0||depth>3000)throw new Error('Urefu wa shimo uwe kati ya 0 na 3000 m.');
      if(!Number.isFinite(elevation))throw new Error('Weka elevation ya collar (m AMSL); altitude ya simu inaweza isiwe sahihi.');
      await queueDrillholeRecord('collar',{hole_id:hole,kind:'hole',lat:collarPosition.latitude,lon:collarPosition.longitude,elevation_m:elevation,depth_m:depth,gps_accuracy_m:collarPosition.accuracy,elevation_source:$('#collarElevationSource').value,crs:'EPSG:4326'});
      $('#surveyHole').value=hole;$('#intervalHole').value=hole;
    }catch(error){$('#drillholeMessage').textContent=error.message}
  });
  $('#importDrillCsv').addEventListener('click',async()=>{
    const msg=$('#drillCsvMessage'),file=$('#drillCsvFile').files?.[0],type=$('#drillCsvType').value;
    try{
      if(!S.user||!S.pid)throw new Error('Ingia na uchague mradi kwanza.');
      if(!navigator.onLine)throw new Error('CSV import inahitaji mtandao; rekodi za kawaida za shambani bado zinaweza kuhifadhiwa offline.');
      if(!file)throw new Error('Chagua faili la CSV kwanza.');
      if(file.size>10*1024*1024)throw new Error('CSV imezidi MB 10.');
      const data=new FormData();data.append('record_type',type);data.append('file',file,file.name);
      msg.textContent='Inakagua CSV na kuingiza kwa transaction moja…';
      const response=await api(`/projects/${encodeURIComponent(S.pid)}/drillholes/csv-import`,{method:'POST',body:data});
      const result=await response.json();msg.textContent=`Imefanikiwa: rekodi ${result.imported} za ${type} zimeingizwa. ${result.detail}`;
      $('#drillCsvFile').value='';await renderHoles();
    }catch(error){msg.textContent=error.message||'CSV haikuweza kuingizwa; hakiki makosa ya faili.'}
  });
  $('#saveSurvey').addEventListener('click',async()=>{
    try{
      const rawDepth=$('#surveyDepth').value;
      $('#drillholeMessage').textContent='Inahifadhi…';
      const hole=$('#surveyHole').value.trim().toUpperCase(),depth=Number($('#surveyDepth').value),azimuth=Number($('#surveyAzimuth').value),dip=Number($('#surveyDip').value);
      if(!hole||![depth,azimuth,dip].every(Number.isFinite))throw new Error('Jaza namba ya shimo, depth, azimuth na dip.');
      if(depth<0||azimuth<0||azimuth>360||dip< -90||dip>90)throw new Error('Survey values ziko nje ya mipaka.');
      if(dip<0&&!confirm('Dip hasi inamaanisha shimo linaelekea JUU. Shimo linaloshuka kwa kawaida lina dip chanya (mfano 60). Endelea na dip hasi?'))throw new Error('Survey haijahifadhiwa. Kwa shimo linaloshuka tumia dip chanya (mfano 60).');
      const collar=(await knownPayloads('collar')).find(c=>String(c.hole_id).toUpperCase()===hole);
      if(collar&&depth>Number(collar.depth_m)+1e-6)throw new Error(`Depth ${depth} m inazidi urefu wa shimo (${collar.depth_m} m).`);
      if((await knownPayloads('survey')).some(x=>String(x.hole_id).toUpperCase()===hole&&Math.abs(Number(x.depth_m)-depth)<1e-6))throw new Error('Survey ya kina hicho tayari ipo kwa shimo hili.');
      await queueDrillholeRecord('survey',{hole_id:hole,depth_m:depth,azimuth_deg:azimuth,dip_deg:dip});
      $('#intervalHole').value=hole;if($('#surveyDepth').value===rawDepth)$('#surveyDepth').value='';
    }catch(error){$('#drillholeMessage').textContent=error.message}
  });
  $('#intervalKind').addEventListener('change',()=>{
    const assay=$('#intervalKind').value==='assay';$('#intervalAssayFields').hidden=!assay;$('#intervalLithologyFields').hidden=assay;
  });
  $('#saveInterval').addEventListener('click',async()=>{
    try{
      const rawFrom=$('#intervalFrom').value,rawTo=$('#intervalTo').value;
      $('#drillholeMessage').textContent='Inahifadhi…';
      const hole=$('#intervalHole').value.trim().toUpperCase(),from=Number($('#intervalFrom').value),to=Number($('#intervalTo').value),kind=$('#intervalKind').value;
      if(!hole||![from,to].every(Number.isFinite)||from<0||to<=from)throw new Error('Weka hole ID na interval depth sahihi; to lazima izidi from.');
      const collar=(await knownPayloads('collar')).find(c=>String(c.hole_id).toUpperCase()===hole);
      if(collar&&to>Number(collar.depth_m)+1e-6)throw new Error(`Interval inazidi urefu wa shimo (${collar.depth_m} m).`);
      const clash=(await knownPayloads('interval')).find(i=>String(i.hole_id).toUpperCase()===hole&&i.kind===kind&&from<Number(i.to_m)-1e-9&&to>Number(i.from_m)+1e-9);
      if(clash)throw new Error(`Interval inagongana na ${clash.from_m}–${clash.to_m} m (${kind==='assay'?'assay':'lithology'}) iliyopo tayari.`);
      if(kind==='assay'){
        const grade=Number($('#intervalGrade').value);if(!Number.isFinite(grade)||grade<0)throw new Error('Grade ya assay iwe namba isiyo hasi.');
        await queueDrillholeRecord('interval',{hole_id:hole,from_m:from,to_m:to,kind:'assay',value_num:grade,value_text:null,unit:'g/t'});
        $('#intervalGrade').value='';
      }else{
        const lithology=$('#intervalLithology').value.trim();if(!lithology)throw new Error('Weka jina la lithology/domain.');
        await queueDrillholeRecord('interval',{hole_id:hole,from_m:from,to_m:to,kind:'lithology',value_num:null,value_text:lithology,unit:'g/t'});
      }
      if($('#intervalFrom').value===rawFrom&&$('#intervalTo').value===rawTo){$('#intervalFrom').value=String(to);$('#intervalTo').value=''}
    }catch(error){$('#drillholeMessage').textContent=error.message}
  });
  $('#logout').addEventListener('click',logoutSecurely);
  $('#refreshHoles').addEventListener('click',renderHoles);
  $('#checkReadiness').addEventListener('click',checkReadiness);
  $('#recentJobs').addEventListener('click',async event=>{
    const button=event.target.closest('[data-job]');if(!button)return;
    try{renderJobResult(await(await api(`/jobs/${encodeURIComponent(button.dataset.job)}`)).json());$('#analysisResult').scrollIntoView({behavior:'smooth'})}
    catch(error){$('#analysisResult').innerHTML=`<p class="msg">${esc(error.message)}</p>`}
  });
  $('#useNextId').addEventListener('click',()=>{const next=$('#useNextId').dataset.next;if(next)$('#id').value=next});
  refreshNextId();
  addEventListener('online',()=>{loadProjects().then(refreshConflicts).catch(()=>{})});
  await Promise.all([renderSamples(),refreshConflicts()]);
});

/* Refresh the suggested next sample number whenever the screen state is refreshed (e.g. after a save). */
const originalUpd=upd;
upd=function(){originalUpd();refreshNextId()};
