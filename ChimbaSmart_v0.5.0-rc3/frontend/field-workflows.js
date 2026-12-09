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
  const project=projects.find(p=>p.id===S.pid);
  if(project){
    $('#projectCrs').value=project.projected_crs||'auto';
    $('#projectUnits').value=project.coordinate_units||'metres';
    $('#projectElevationDatum').value=project.elevation_datum||'unknown';
  }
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

function renderGrid(grid,metadata={},points=[]){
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
  for(let row=0;row<rows;row++)for(let x=0;x<cols;x++){
    const y=rows-1-row;
    if(grid[row][x]===null||!Number.isFinite(Number(grid[row][x]))){context.fillStyle='#e3e6e3';context.fillRect(x*cell,y*cell,cell,cell);continue}
    const value=Number(grid[row][x]);
    const ratio=max===min ? 0.5 : (value-min)/(max-min);
    context.fillStyle=`hsl(${240-240*ratio} 75% 48%)`;
    context.fillRect(x*cell,y*cell,cell,cell);
  }
  const xs=metadata.x||[],ys=metadata.y||[];
  if(xs.length&&ys.length){
    context.fillStyle='#111';context.strokeStyle='#fff';context.lineWidth=2;
    for(const point of points){
      const e=Number(point.e),n=Number(point.n);
      if(!Number.isFinite(e)||!Number.isFinite(n))continue;
      const px=Math.round((e-xs[0])/Math.max(xs.at(-1)-xs[0],1e-12)*(cols-1))*cell+cell/2;
      const py=(rows-1-Math.round((n-ys[0])/Math.max(ys.at(-1)-ys[0],1e-12)*(rows-1)))*cell+cell/2;
      context.beginPath();context.arc(px,py,3.5,0,Math.PI*2);context.fill();context.stroke();
    }
  }
}

let blockModelRotation={x:-0.55,y:0.65},blockModelDrag=null;
let viewerMode='3d';
let viewerZoom=1,viewerPan={x:0,y:0};
function renderBlockModel3D(blocks){
  const canvas=$('#blockModel3d');
  if(!Array.isArray(blocks)||!blocks.length){canvas.hidden=true;return}
  $('#viewerControls').hidden=false;
  canvas.setAttribute('aria-label','3D exploratory block model cells coloured by estimated grade');
  canvas.hidden=false;canvas.width=900;canvas.height=560;
  const ctx=canvas.getContext('2d');
  const visible=blocks.length>3500?blocks.filter((_,i)=>i%Math.ceil(blocks.length/3500)===0):blocks;
  const xs=visible.map(b=>b.x),ys=visible.map(b=>b.y),zs=visible.map(b=>b.z);
  const centre=[(Math.min(...xs)+Math.max(...xs))/2,(Math.min(...ys)+Math.max(...ys))/2,(Math.min(...zs)+Math.max(...zs))/2];
  const size=Math.max(...xs)-Math.min(...xs),sizeY=Math.max(...ys)-Math.min(...ys),sizeZ=Math.max(...zs)-Math.min(...zs);
  const span=Math.max(size,sizeY,sizeZ,1),scale=360/span*viewerZoom;
  const rx=blockModelRotation.x,ry=blockModelRotation.y;
  const project=(x,y,z)=>{
    x=(x-centre[0])*scale;y=(y-centre[1])*scale;z=(z-centre[2])*scale;
    if(viewerMode==='2d')return [450+x+viewerPan.x,285-y+viewerPan.y,z];
    const x1=x*Math.cos(ry)-y*Math.sin(ry),y1=x*Math.sin(ry)+y*Math.cos(ry);
    const y2=y1*Math.cos(rx)-z*Math.sin(rx),z2=y1*Math.sin(rx)+z*Math.cos(rx);
    return [450+x1+viewerPan.x,285-y2+viewerPan.y,z2];
  };
  const grades=visible.map(b=>b.grade_gpt),lo=Math.min(...grades),hi=Math.max(...grades);
  const ordered=visible.map(b=>({b,p:project(b.x,b.y,b.z)})).sort((a,b)=>a.p[2]-b.p[2]);
  window.viewerPickTargets=ordered.map(({b,p})=>({x:p[0],y:p[1],label:`Block: x=${b.x}, y=${b.y}, z=${b.z}, grade=${b.grade_gpt} g/t, density=${b.bulk_density_t_m3} t/m³`}));
  ctx.clearRect(0,0,canvas.width,canvas.height);ctx.fillStyle='#f4f7f5';ctx.fillRect(0,0,canvas.width,canvas.height);
  for(const item of ordered){
    const b=item.b,h=b.block_size_m*scale/2;
    const t=hi===lo ? .5 : (b.grade_gpt-lo)/(hi-lo),color=`hsl(${120-120*t} 68% 45%)`;
    if(viewerMode==='2d'){
      const side=Math.max(2,b.block_size_m*scale);
      ctx.fillStyle=color;ctx.fillRect(item.p[0]-side/2,item.p[1]-side/2,side,side);
      ctx.strokeStyle='rgba(20,40,30,.35)';ctx.strokeRect(item.p[0]-side/2,item.p[1]-side/2,side,side);
      continue;
    }
    const corners=[[-h,-h,-h],[h,-h,-h],[h,h,-h],[-h,h,-h],[-h,-h,h],[h,-h,h],[h,h,h],[-h,h,h]].map(v=>project(b.x+v[0]/scale,b.y+v[1]/scale,b.z+v[2]/scale));
    const faces=[[4,5,6,7],[1,2,6,5],[2,3,7,6]];
    faces.forEach((face,i)=>{ctx.beginPath();face.forEach((idx,j)=>{const p=corners[idx];if(j===0)ctx.moveTo(p[0],p[1]);else ctx.lineTo(p[0],p[1])});ctx.closePath();ctx.fillStyle=i===0?color:`hsl(${120-120*t} 55% ${i===1?37:30}%)`;ctx.fill();ctx.strokeStyle='rgba(20,40,30,.22)';ctx.stroke()});
  }
  ctx.fillStyle='#14211b';ctx.font='16px sans-serif';ctx.fillText(`${viewerMode==='2d'?'2D plan':'3D'} block model · ${viewerMode==='2d'?'buruta kuhamisha':'buruta kuzungusha'}`,18,28);
  ctx.font='12px sans-serif';ctx.fillText(`${visible.length} / ${blocks.length} blocks · grade ${lo.toPrecision(4)}–${hi.toPrecision(4)} g/t · wheel zoom; Shift-drag pan`,18,48);
}
function renderSurfaceMeshes3D(meshes,engine='gempy'){
  const canvas=$('#blockModel3d');if(!Array.isArray(meshes)||!meshes.length){canvas.hidden=true;return}
  const vertexSets=meshes.map(m=>Array.isArray(m.vertices)?m.vertices:[]).filter(v=>v.length);
  if(!vertexSets.length){canvas.hidden=true;return}
  $('#viewerControls').hidden=false;
  const engineName=engine==='loopstructural'?'LoopStructural':'GemPy';
  canvas.setAttribute('aria-label',`3D ${engineName} geological surface meshes; not block-model cells`);
  const all=vertexSets.flat(),bounds=[0,1,2].map(i=>[Math.min(...all.map(v=>v[i])),Math.max(...all.map(v=>v[i]))]);
  const centre=bounds.map(b=>(b[0]+b[1])/2),span=Math.max(...bounds.map(b=>b[1]-b[0]),1),scale=360/span*viewerZoom;
  const rx=blockModelRotation.x,ry=blockModelRotation.y;
  const project=v=>{let x=(v[0]-centre[0])*scale,y=(v[1]-centre[1])*scale,z=(v[2]-centre[2])*scale;if(viewerMode==='2d')return [450+x+viewerPan.x,285-y+viewerPan.y,z];const xx=x*Math.cos(ry)-y*Math.sin(ry),yy=x*Math.sin(ry)+y*Math.cos(ry);const y2=yy*Math.cos(rx)-z*Math.sin(rx),z2=yy*Math.sin(rx)+z*Math.cos(rx);return [450+xx+viewerPan.x,285-y2+viewerPan.y,z2]};
  const faces=[];meshes.forEach((mesh,index)=>{const vertices=mesh.vertices||[],triangles=mesh.triangles||[];const stride=Math.max(1,Math.ceil(triangles.length/25000));for(let i=0;i<triangles.length;i+=stride){const tri=triangles[i];if(!Array.isArray(tri)||tri.length!==3||tri.some(n=>!vertices[n]))continue;const pts=tri.map(n=>project(vertices[n]));faces.push({pts,depth:(pts[0][2]+pts[1][2]+pts[2][2])/3,index,name:mesh.surface_name||engineName})}});
  window.viewerPickTargets=faces.map(face=>({x:face.pts.reduce((sum,p)=>sum+p[0],0)/3,y:face.pts.reduce((sum,p)=>sum+p[1],0)/3,label:`Surface: ${face.name}, vertices=${meshes[face.index].vertices?.length||0}, triangles=${meshes[face.index].triangles?.length||0}`}));
  faces.sort((a,b)=>a.depth-b.depth);canvas.width=900;canvas.height=560;canvas.hidden=false;const ctx=canvas.getContext('2d');ctx.clearRect(0,0,900,560);ctx.fillStyle='#f4f7f5';ctx.fillRect(0,0,900,560);
  for(const face of faces){ctx.beginPath();face.pts.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.closePath();ctx.fillStyle=`hsla(${(face.index*67+195)%360},58%,48%,.72)`;ctx.fill();ctx.strokeStyle='rgba(20,40,30,.16)';ctx.stroke()}
  ctx.fillStyle='#14211b';ctx.font='16px sans-serif';ctx.fillText(`${engineName} · ${viewerMode==='2d'?'2D plan projection':'3D surface meshes'} · ${viewerMode==='2d'?'buruta kuhamisha':'buruta kuzungusha'}`,18,28);ctx.font='12px sans-serif';ctx.fillText(`${meshes.length} surfaces · ${faces.length} triangles · bounds: ${bounds.map(b=>b.map(v=>v.toFixed(1)).join('..')).join(' / ')}`,18,48);ctx.fillText('Wheel zoom · Shift-drag pan',18,66);
}
function renderERTSection(result){
  const canvas=$('#ertSection'),centres=result?.mesh_cell_centres||[],values=result?.model_resistivity_ohm_m||[],electrodes=result?.electrode_profile_positions||result?.electrode_positions||[];
  if(!centres.length||centres.length!==values.length){canvas.hidden=true;return}
  const points=centres.map((point,index)=>({point:point.map(Number),value:Number(values[index])}))
    .filter(row=>row.point.length>=2&&row.point.every(Number.isFinite)&&Number.isFinite(row.value)&&row.value>0);
  if(!points.length){canvas.hidden=true;return}
  const verticalIndex=points.some(row=>row.point.length>2)&&Math.max(...points.map(row=>row.point[2]))-Math.min(...points.map(row=>row.point[2]))>1e-8?2:1;
  const xs=points.map(row=>row.point[0]),zs=points.map(row=>row.point[verticalIndex]),logs=points.map(row=>Math.log10(row.value));
  const x0=Math.min(...xs),x1=Math.max(...xs),z0=Math.min(...zs),z1=Math.max(...zs),v0=Math.min(...logs),v1=Math.max(...logs);
  const px=x=>70+(x-x0)/Math.max(x1-x0,1e-9)*760,py=z=>75+(z1-z)/Math.max(z1-z0,1e-9)*390;
  canvas.width=900;canvas.height=520;canvas.hidden=false;
  const ctx=canvas.getContext('2d');ctx.clearRect(0,0,900,520);ctx.fillStyle='#f4f7f5';ctx.fillRect(0,0,900,520);
  for(const row of points){
    const ratio=v1===v0 ? 0.5 : (Math.log10(row.value)-v0)/(v1-v0);
    ctx.fillStyle=`hsl(${240-240*ratio} 75% 48%)`;
    ctx.beginPath();ctx.arc(px(row.point[0]),py(row.point[verticalIndex]),4,0,Math.PI*2);ctx.fill();
  }
  for(const electrode of electrodes){
    if(!Array.isArray(electrode)||electrode.length<2)continue;
    const ex=Number(electrode[0]),ez=Number(electrode[verticalIndex]??electrode[1]);
    if(!Number.isFinite(ex)||!Number.isFinite(ez))continue;
    ctx.fillStyle='#172c24';ctx.beginPath();ctx.arc(px(ex),py(ez),4,0,Math.PI*2);ctx.fill();
  }
  ctx.fillStyle='#14211b';ctx.font='15px sans-serif';ctx.fillText('Measured-data ERT resistivity section · pyGIMLi cells',18,28);
  ctx.font='12px sans-serif';ctx.fillText('X: profile distance (m) · vertical: elevation relative to highest electrode (m) · colour: resistivity Ω·m (log scale)',18,48);
  ctx.fillText(`${points.length} model cells · ${electrodes.length} electrode positions`,18,505);
}
$('#blockModel3d').addEventListener('pointerdown',event=>{blockModelDrag={x:event.clientX,y:event.clientY,pan:viewerMode==='2d'||event.shiftKey||event.button===1||event.button===2};event.currentTarget.setPointerCapture(event.pointerId)});
function redrawViewer(){if(window.lastResourceBlocks)renderBlockModel3D(window.lastResourceBlocks);else if(window.lastSurfaceMeshes)renderSurfaceMeshes3D(window.lastSurfaceMeshes,window.lastSurfaceEngine)}
$('#blockModel3d').addEventListener('pointermove',event=>{if(!blockModelDrag)return;const dx=event.clientX-blockModelDrag.x,dy=event.clientY-blockModelDrag.y;blockModelDrag={...blockModelDrag,x:event.clientX,y:event.clientY};if(blockModelDrag.pan){viewerPan.x+=dx;viewerPan.y+=dy}else{blockModelRotation.y+=dx*.008;blockModelRotation.x=Math.max(-1.5,Math.min(1.5,blockModelRotation.x+dy*.008))}redrawViewer()});
$('#blockModel3d').addEventListener('pointerup',()=>blockModelDrag=null);
$('#blockModel3d').addEventListener('pointercancel',()=>blockModelDrag=null);
$('#blockModel3d').addEventListener('wheel',event=>{event.preventDefault();viewerZoom=Math.max(.35,Math.min(5,viewerZoom*(event.deltaY<0?1.12:.89)));redrawViewer()},{passive:false});
$('#blockModel3d').addEventListener('click',event=>{
  const rect=event.currentTarget.getBoundingClientRect(),x=event.offsetX*event.currentTarget.width/rect.width,y=event.offsetY*event.currentTarget.height/rect.height;
  const target=(window.viewerPickTargets||[]).reduce((closest,item)=>{const distance=Math.hypot(item.x-x,item.y-y);return distance<closest.distance?{item,distance}:closest},{item:null,distance:30});
  $('#viewerSelection').textContent=target.item?target.item.label:'No model object selected';
});

function downloadText(filename,text,type='text/plain'){
  const blob=new Blob([text],{type});
  const url=URL.createObjectURL(blob),link=document.createElement('a');
  link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
function csvForJobResult(result){
  let rows=[];
  if(Array.isArray(result.blocks))rows=result.blocks;
  else if(Array.isArray(result.composites))rows=result.composites;
  else if(Array.isArray(result.original_intervals))rows=result.original_intervals;
  else if(Array.isArray(result.values?.[0]?.[0])&&Array.isArray(result.x)&&Array.isArray(result.y)&&Array.isArray(result.z)){
    rows=[];
    for(let i=0;i<result.x.length;i++)for(let j=0;j<result.y.length;j++)for(let k=0;k<result.z.length;k++)
      rows.push({easting:result.x[i],northing:result.y[j],elevation:result.z[k],scalar_value:result.values[i]?.[j]?.[k]??''});
  }
  else if(Array.isArray(result.surface_meshes)&&result.surface_meshes.length)rows=result.surface_meshes.map(m=>({surface_name:m.surface_name,isovalue:m.isovalue,vertices:m.vertices?.length,triangles:m.triangles?.length}));
  else if(Array.isArray(result.mesh_cell_centres)&&Array.isArray(result.model_resistivity_ohm_m))rows=result.mesh_cell_centres.map((centre,i)=>({x:centre[0],y:centre[1],z:centre[2],resistivity_ohm_m:result.model_resistivity_ohm_m[i]}));
  else if(Array.isArray(result.measured_rhoa))rows=result.measured_rhoa.map((rhoa,i)=>({index:i,apparent_resistivity_ohm_m:rhoa,...(result.quadrupoles?.[i]||{})}));
  else if(Array.isArray(result.rhoa))rows=result.rhoa.map((rhoa,i)=>({index:i,apparent_resistivity_ohm_m:rhoa,...(result.quadrupoles?.[i]||{})}));
  else if(Array.isArray(result.values)&&Array.isArray(result.x)&&Array.isArray(result.y)){
    rows=[];
    for(let j=0;j<result.y.length;j++)for(let i=0;i<result.x.length;i++)
      rows.push({easting:result.x[i],northing:result.y[j],value:result.values[j]?.[i]??'',variance:result.variance?.[j]?.[i]??''});
  }else if(Array.isArray(result.sample_points))rows=result.sample_points;
  else if(Array.isArray(result.trend?.input_sample_points))rows=result.trend.input_sample_points;
  if(!rows.length)return '';
  const keys=[...new Set(rows.flatMap(row=>Object.keys(row||{})))];
  return [keys.join(','),...rows.map(row=>keys.map(key=>{
    const value=row[key];const text=typeof value==='object'?JSON.stringify(value):String(value??'');
    return '"'+text.replace(/"/g,'""')+'"';
  }).join(','))].join('\n');
}
$('#downloadJobJson')?.addEventListener('click',()=>{
  if(!window.lastJobResult)return;
  downloadText(`chimbasmart-job-${window.lastJobResult.job.id}.json`,JSON.stringify(window.lastJobResult.job,null,2),'application/json');
});
$('#downloadJobInput')?.addEventListener('click',async()=>{
  const job=window.lastJobResult?.job;
  if(!job?.input_dataset_reference)return;
  try{
    const response=await api(job.input_dataset_reference),payload=await response.text();
    downloadText(`chimbasmart-job-${job.id}-input.json`,payload,'application/json');
  }catch(error){alert(`Imeshindikana kupakua dataset: ${error.message}`)}
});
$('#downloadJobCsv')?.addEventListener('click',()=>{
  if(!window.lastJobResult)return;
  const csv=csvForJobResult(window.lastJobResult.result);
  if(!csv){alert('Matokeo haya hayana jedwali la rekodi; tumia JSON.');return}
  downloadText(`chimbasmart-job-${window.lastJobResult.job.id}.csv`,csv,'text/csv');
});
$('#viewerReset')?.addEventListener('click',()=>{
  blockModelRotation={x:-0.55,y:0.65};viewerMode='3d';viewerZoom=1;viewerPan={x:0,y:0};
  $('#viewerToggle3d').textContent='2D plan view';
  if(window.lastResourceBlocks)renderBlockModel3D(window.lastResourceBlocks);
  else if(window.lastSurfaceMeshes)renderSurfaceMeshes3D(window.lastSurfaceMeshes,window.lastSurfaceEngine);
});
$('#viewerToggle3d')?.addEventListener('click',()=>{
  viewerMode=viewerMode==='3d'?'2d':'3d';
  blockModelRotation=viewerMode==='2d'?{x:0,y:0}:{x:-0.55,y:0.65};
  viewerPan={x:0,y:0};
  $('#viewerToggle3d').textContent=viewerMode==='3d'?'2D plan view':'3D view';
  if(window.lastResourceBlocks)renderBlockModel3D(window.lastResourceBlocks);
  else if(window.lastSurfaceMeshes)renderSurfaceMeshes3D(window.lastSurfaceMeshes,window.lastSurfaceEngine);
});
$('#jobEngine').addEventListener('change',()=>{
  const selectedEngine=$('#jobEngine').value;
  const resource=selectedEngine==='resource_block_model';
  const ert=selectedEngine==='pygimli';
  const needsDrillholes=resource||selectedEngine==='gempy'||selectedEngine==='loopstructural'||selectedEngine==='downhole_composite';
  const needsDip=resource||selectedEngine==='gempy'||selectedEngine==='loopstructural';
  $('#resourceOptions').hidden=!resource;$('#drillOptions').hidden=!needsDip;$('#ertOptions').hidden=!ert;$('#jobSampleType').disabled=needsDrillholes||ert||selectedEngine==='orientation';$('#jobSampleTypeLabel').hidden=needsDrillholes||ert||selectedEngine==='orientation';
  $('#jobGrid').hidden=true;if(!resource)$('#blockModel3d').hidden=true;
  $('#ertSection').hidden=true;if(ert)refreshErtSurveyOptions();
});

/* ---- shared helpers: records known on this device (server copy + not-yet-synced queue) ---- */
async function knownPayloads(type){
  const found=new Map();
  for(const item of await all('serverRecords'))if(item.record?.project_id===S.pid&&item.record.record_type===type)found.set(item.record.record_uuid,{...(item.record.payload||{}),_record_uuid:item.record.record_uuid});
  for(const record of await q())if(record.record_type===type)found.set(record.record_uuid,{...(record.payload||{}),_record_uuid:record.record_uuid});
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

let ertSurveyRefreshVersion=0;
async function refreshErtSurveyOptions(){
  const select=$('#ertSavedSurveyId');
  if(!select||!S.pid||!S.tok||!navigator.onLine)return;
  const refreshVersion=++ertSurveyRefreshVersion;
  try{
    const data=await(await api(`/projects/${encodeURIComponent(S.pid)}/geology-data`)).json();
    if(refreshVersion!==ertSurveyRefreshVersion)return;
    const rows=data.geophysical_surveys||[];
    const keep=select.value;
    select.innerHTML='<option value="">Manual input / forward demo only</option>'+rows.map(row=>
      `<option value="${esc(row.survey_id)}">${esc(row.survey_id)} · ${esc(row.array_type||'array?')} · ${Number(row.electrode_spacing_m||0)} m</option>`
    ).join('');
    if(rows.some(row=>row.survey_id===keep))select.value=keep;
  }catch(error){
    if(refreshVersion!==ertSurveyRefreshVersion)return;
    select.innerHTML='<option value="">ERT survey load failed</option>';select.dataset.error=error.message
  }
}

function renderJobResult(job){
  const resultBox=$('#analysisResult'),engine=job.engine,sampleType=job.params?.sample_type||'';
    window.lastResourceBlocks=null;window.lastSurfaceMeshes=null;window.lastSurfaceEngine=null;window.viewerPickTargets=[];
    blockModelRotation={x:-0.55,y:0.65};viewerMode='3d';viewerZoom=1;viewerPan={x:0,y:0};
    $('#viewerToggle3d').textContent='2D plan view';
    $('#blockModel3d').hidden=true;$('#jobGrid').hidden=true;$('#ertSection').hidden=true;$('#viewerControls').hidden=true;
    const status=job.status==='done'||job.status==='succeeded'?'succeeded':job.status;
    const warnings=job.warnings||job.result?.warnings||[];
    const metadata=$('#resultMetadata');
    const jsonButton=$('#downloadJobJson'),csvButton=$('#downloadJobCsv'),inputButton=$('#downloadJobInput');
    if(job.id){
      metadata.hidden=false;
      metadata.innerHTML=`<b>Job metadata</b><p>ID: ${esc(job.id)} · Engine: ${esc(job.engine)} ${esc(job.engine_version||job.result?.engine_version||'')} · Status: ${esc(status)}</p><p>Project: ${esc(job.project_context?.mine_site_name||job.project_context?.project_name||job.project_context?.project_id||S.pid)} · CRS: ${esc(job.result?.crs||job.project_context?.projected_crs||'')}</p><p>Input hash: ${esc(job.input_hash||job.result?.input_hash||'—')} · Execution ms: ${esc(job.execution_ms??'—')} · Result reference: ${esc(job.result_reference||'—')}</p><p>Input validation: ${job.validation_report?.valid===true?'valid':job.validation_report?.valid===false?'failed':'not available'} · Input snapshot: ${job.input_dataset_reference?'available':'not available'}</p>`;
      jsonButton.hidden=!job.result;csvButton.hidden=!job.result;inputButton.hidden=!job.input_dataset_reference;
      window.lastJobResult={job,result:job.result};
    }else{
      metadata.hidden=true;
      jsonButton.hidden=true;csvButton.hidden=true;inputButton.hidden=true;
      window.lastJobResult=null;
    }
    let body;
    if(status==='succeeded'&&engine==='resource_block_model'){
      const totals=job.result?.above_cutoff||{};
      body=`<b>3D block model — imekamilika</b><p>Method: ${esc(job.result?.estimation_method||'')} · Variogram: ${esc(job.result?.variogram_model||'—')}</p><p>Domain: ${esc(job.result?.domain||'')} · Composites: ${Number(job.result?.composite_count||0)}</p><p>Blocks zilizokadiriwa: ${Number(job.result?.block_count_estimated||0)} · Zisizokadiriwa: ${Number(job.result?.block_count_unestimated||0)}</p><p>Tani juu ya cut-off: ${Number(totals.tonnes||0).toLocaleString(undefined,{maximumFractionDigits:1})} t</p><p>Dhahabu iliyomo (makadirio): ${Number(totals.contained_gold_kg||0).toLocaleString(undefined,{maximumFractionDigits:2})} kg</p><p>Wastani wa grade juu ya cut-off: ${totals.average_grade_gpt==null?'—':Number(totals.average_grade_gpt).toFixed(2)+' g/t'} · Kanuni ya dip: ${esc(job.result?.dip_convention||'')}</p><p>CRS: ${esc(job.result?.crs||'')} · Input hash: ${esc(job.input_hash||'')}</p>${(job.result?.survey_assumptions||[]).length?`<p><b>Survey zilizokadiriwa:</b> ${(job.result.survey_assumptions||[]).length} (angalia maonyo)</p>`:''}`;
      const cv=job.result?.cross_validation||{},tc=job.result?.top_cut||{};
      body+=`<p><b>Top-cut:</b> ${tc.enabled?'umewekwa '+Number(tc.grade_gpt).toFixed(2)+' g/t; composites zilizokatwa '+Number(tc.capped_composite_count):'haijatumika'}</p><p><b>Cross-validation (leave-one-hole-out IDW):</b> mashimo=${Number(cv.hole_count||0)} · folds=${Number(cv.folds||0)} · n=${Number(cv.n||0)} · MAE=${cv.mae_gpt==null?'—':Number(cv.mae_gpt).toFixed(3)+' g/t'} · RMSE=${cv.rmse_gpt==null?'—':Number(cv.rmse_gpt).toFixed(3)+' g/t'}</p><p class="note">${esc(cv.warning||'Cross-validation haipatikani.')}</p><p><b>Cut-off sensitivity:</b></p><table><tr><th>Cut-off (g/t)</th><th>Blocks</th><th>Tani</th><th>Au (kg)</th></tr>${(job.result?.cutoff_sensitivity||[]).map(x=>`<tr><td>${Number(x.cutoff_grade_gpt).toFixed(2)}</td><td>${Number(x.block_count)}</td><td>${Number(x.tonnes).toFixed(1)}</td><td>${Number(x.contained_gold_kg).toFixed(3)}</td></tr>`).join('')}</table>`;
      window.lastResourceBlocks=job.result?.blocks||[];renderBlockModel3D(window.lastResourceBlocks);
    }else if(status==='succeeded'&&engine==='orientation'){
      const plane=job.result?.plane||{};
      body=`<b>Wastani wa mwelekeo — imekamilika</b><p>Strike: ${plane.strike_deg==null?'—':Number(plane.strike_deg).toFixed(1)+'°'} · Dip: ${plane.dip_deg==null?'—':Number(plane.dip_deg).toFixed(1)+'°'} · Chanzo: ${esc(plane.source_kind||'')}</p>`;
    }else if(status==='succeeded'&&engine==='downhole_composite'){
      const rows=job.result?.composites||[];
      body=`<b>Downhole composites — imekamilika</b><p>Composites: ${rows.length} · urefu: ${Number(job.result?.composite_length_m||0)} m · input hash: ${esc(job.input_hash||'')}</p><table><tr><th>Shimo</th><th>From–To (m)</th><th>Grade</th><th>Coverage</th></tr>${rows.slice(0,100).map(x=>`<tr><td>${esc(x.hole_id)}</td><td>${Number(x.from_m).toFixed(2)}–${Number(x.to_m).toFixed(2)}</td><td>${x.grade==null?'—':Number(x.grade).toFixed(3)+' '+esc(x.unit)}</td><td>${(Number(x.coverage)*100).toFixed(0)}%</td></tr>`).join('')}</table>${rows.length>100?'<p>Inaonyesha rekodi 100 za kwanza; jumla imeonyeshwa juu.</p>':''}`;
    }else if(status==='succeeded'&&engine==='pygimli'){
      const inversion=job.result?.analysis_type==='measured_data_inversion';
      const model=job.result?.model_resistivity_ohm_m||[];
      const rows=(job.result?.measured_rhoa||job.result?.rhoa||[]).map((v,i)=>{
        const m=(job.result?.quadrupoles||job.params?.measurements||[])[i]||{};
        return `<tr><td>${i+1}</td><td>${esc([m.a,m.b,m.m,m.n].join(','))}</td><td>${Number(v).toFixed(3)}</td></tr>`;
      }).join('');
      body=inversion
        ?`<b>pyGIMLi — measured-data inversion</b><p>Resistivity cells: ${model.length} · χ²: ${job.result?.chi2==null?'—':Number(job.result.chi2).toFixed(3)} · relative RMS: ${job.result?.relative_rms_percent==null?'—':Number(job.result.relative_rms_percent).toFixed(2)+'%'}</p><p>Mesh cells: ${Number(job.result?.mesh_cell_count||0)} · Measurements: ${Number(job.result?.measurement_count||0)} · CRS: ${esc(job.result?.crs||'')} · input hash: ${esc(job.input_hash||'')}</p><p class="note">Model cell values are estimates; this interface does not claim field validation or expert interpretation.</p><table><tr><th>#</th><th>A/B/M/N</th><th>Measured ρa (Ω·m)</th></tr>${rows}</table>`
        :`<b>pyGIMLi — synthetic forward simulation only</b><p>Resistivity values are model responses, not field measurements or an inversion result.</p><p>Electrodes: ${esc(job.result?.electrode_count)} · Measurements: ${esc(job.result?.measurement_count)}</p><table><tr><th>#</th><th>A/B/M/N</th><th>Simulated ρa (Ω·m)</th></tr>${rows}</table>`;
      if(inversion)renderERTSection(job.result);
    }else if(status==='succeeded'&&(engine==='gempy'||engine==='loopstructural')){
      const meshes=job.result?.surface_meshes||[];
      body=`<b>3D geological model — ${engine==='gempy'?'GemPy':'LoopStructural'}</b><p>Surfaces: ${meshes.length} · ${esc((job.result?.surface_names||[]).join(', '))}</p><p>Input hash: ${esc(job.input_hash||'')} · CRS: ${esc(job.result?.crs||'')}</p>`;
      if(engine==='loopstructural')body+=`<p>Scalar grid: ${Number(job.result?.grid_size||0)}³ · finite values: ${Number(job.result?.finite_value_count||0)} · no-data: ${Number(job.result?.no_data_value_count||0)}${meshes.length?'':' · Mesh haikutolewa; tumia CSV/JSON ya scalar values.'}</p>`;
      window.lastSurfaceMeshes=meshes;window.lastSurfaceEngine=engine;renderSurfaceMeshes3D(meshes,engine);
    }else if(status==='succeeded'&&engine==='trend2d'){
      const trend=job.result?.trend||{},points=trend.input_sample_points||[];
      const params=trend.model_parameters||{};
      const rows=points.map((point,index)=>`<tr><td>${esc(point.sample_id)}</td><td>${Number(point.grade_gpt).toFixed(3)}</td><td>${Number(trend.predicted_values?.[index]).toFixed(3)}</td><td>${Number(trend.residuals?.[index]).toFixed(3)}</td><td>${trend.inlier_mask?.[index]?'used':'excluded'}</td></tr>`).join('');
      body=`<b>Trend 2D · ${esc(trend.method||'')}</b><p>n=${Number(trend.n||0)} · used=${Number(trend.n_used||0)} · R²=${trend.r2==null?'—':Number(trend.r2).toFixed(3)} · confidence=${esc(trend.confidence||'not available')} · bearing=${trend.bearing==null?'—':Number(trend.bearing).toFixed(1)+'°'}</p><p>Parameters: intercept=${esc(params.intercept_log1p??'—')}, east slope=${esc(params.east_slope_log1p_per_m??'—')}, north slope=${esc(params.north_slope_log1p_per_m??'—')}</p><table><tr><th>Sample</th><th>Observed g/t</th><th>Predicted g/t</th><th>Residual g/t</th><th>Fit</th></tr>${rows}</table><p class="note">${esc(trend.msg||'')} Trend surface is exploratory; no uncertainty estimate is available.</p>`;
      renderGrid(job.result?.values,job.result,points);
    }else if(status==='succeeded'){
      const grid=job.result?.values,variance=job.result?.variance;
      const values=Array.isArray(grid)?grid.flat().map(Number).filter(Number.isFinite):[];
      body=`<b>${esc(job.engine)} — imekamilika</b><p>${esc(job.result?.trend?.msg||job.result?.method||'Matokeo yamepatikana.')}</p><p>Sample type: ${esc(sampleType||job.result?.sample_type||'')} · input hash: ${esc(job.input_hash||'')}</p>`;
      if(Array.isArray(grid)&&Array.isArray(grid[0]))body+=`<p>Grid: ${grid[0].length} × ${grid.length} · finite cells: ${values.length} · masked cells: ${Number(job.result?.masked_cells||0)} · range: ${values.length?`${Math.min(...values).toPrecision(4)}–${Math.max(...values).toPrecision(4)}`:'—'} ${variance?'· prediction variance available':''} · parameters: ${esc(job.result?.variogram_model||job.result?.power||'—')}</p>`;
      body+=`<p>Sample locations: ${Number(job.result?.sample_count||job.result?.sample_points?.length||0)} · CRS: ${esc(job.result?.crs||'')}</p>`;
      renderGrid(grid,job.result,job.result?.sample_points||[]);
    }else body=`<b>Kazi ${esc(status)}</b><p>${esc(job.error||'Hakuna maelezo ya ziada.')}</p>`+
      (status==='queued'&&job.id?`<button class="btn o" type="button" data-cancel-job="${esc(job.id)}">Ghairi kazi iliyo foleni</button>`:'');
    resultBox.innerHTML=body+(warnings.length?`<p><b>Maonyo:</b><br>${warnings.map(esc).join('<br>')}</p>`:'')
      +(job.id?`<button class="btn o" type="button" data-job-report="${esc(job.id)}">Pakua ripoti ya job hii (PDF)</button>`:'');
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
      const analysisType=$('#ertAnalysisType').value;
      const surveyId=$('#ertSavedSurveyId').value;
      const relativeError=Number($('#ertRelativeError').value);
      if(!Number.isFinite(relativeError)||relativeError<=0||relativeError>0.5)throw new Error('Relative error lazima iwe zaidi ya 0 hadi 0.5.');
      if(surveyId){
        params={analysis_type:analysisType,survey_id:surveyId,relative_error:relativeError};
      }else{
        if(analysisType==='inversion')throw new Error('Measured-data inversion inahitaji ERT survey iliyohifadhiwa ili data, CRS na provenance vihashishwe. Manual input inaruhusiwa kwa forward demonstration pekee.');
        const electrodes=parseNumberLines($('#ertElectrodes').value,3,3,'Electrodes');
        if(electrodes.length<4)throw new Error('ERT inahitaji electrodes 4 au zaidi.');
        const coordinates=electrodes.map(p=>[p[0],p[1],p[2]]);
        const measurements=parseNumberLines($('#ertMeasurements').value,4,5,'Vipimo').map(p=>{
          const indices=p.slice(0,4);
          if(!indices.every(Number.isInteger)||indices.some(i=>i<0||i>=coordinates.length))throw new Error('Nambari za electrode kwenye vipimo ziwe nzima na ndani ya orodha ya electrodes.');
          return{a:indices[0],b:indices[1],m:indices[2],n:indices[3],...(p.length===5?{rhoa:p[4]}:{})};
        });
        if(!measurements.length)throw new Error('Weka angalau kipimo kimoja.');
        params={analysis_type:'forward',electrodes:coordinates,measurements,relative_error:relativeError,synthetic_demo:true};
      }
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
    $('#jobGrid').hidden=true;$('#blockModel3d').hidden=true;$('#ertSection').hidden=true;window.lastResourceBlocks=null;window.lastSurfaceMeshes=null;window.lastSurfaceEngine=null;
    const queued=await(await api('/jobs',{method:'POST',body:JSON.stringify({project_id:S.pid,engine,params})})).json();
    let job=null;
    for(let attempt=0;attempt<180;attempt++){
      job=await(await api(`/jobs/${encodeURIComponent(queued.id)}`)).json();
      if(['done','succeeded','rejected','failed','cancelled'].includes(job.status))break;
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
    if(!job||!['done','succeeded','rejected','failed','cancelled'].includes(job.status)){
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
  if(name==='analysis'){loadRecentJobs();refreshErtSurveyOptions()}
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
    await loadProjects();
    await sync();
    await renderSamples();
    await refreshConflicts();
    await refreshErtSurveyOptions();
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
  $('#intervalQaRole').addEventListener('change',async()=>{
    const role=$('#intervalQaRole').value,duplicate=$('#intervalDuplicateOf');
    $('#intervalCertifiedValue').disabled=role!=='standard';
    $('#intervalDuplicateOf').disabled=role!=='duplicate';
    $('#intervalBelowDetection').disabled=role!=='primary';
    if(role==='duplicate'){
      const current=duplicate.value,rows=(await knownPayloads('interval')).filter(row=>row.kind==='assay'&&(row.qa_role||'primary')==='primary');
      duplicate.innerHTML='<option value="">Choose primary interval</option>'+rows.map(row=>`<option value="${esc(row._record_uuid)}">${esc(row.hole_id)} ${Number(row.from_m).toFixed(2)}–${Number(row.to_m).toFixed(2)} m · ${Number(row.value_num).toFixed(3)} ${esc(row.unit||'')}</option>`).join('');
      if(rows.some(row=>row._record_uuid===current))duplicate.value=current;
    }
  });
  $('#saveInterval').addEventListener('click',async()=>{
    try{
      const rawFrom=$('#intervalFrom').value,rawTo=$('#intervalTo').value;
      $('#drillholeMessage').textContent='Inahifadhi…';
      const hole=$('#intervalHole').value.trim().toUpperCase(),from=Number($('#intervalFrom').value),to=Number($('#intervalTo').value),kind=$('#intervalKind').value;
      if(!hole||![from,to].every(Number.isFinite)||from<0||to<=from)throw new Error('Weka hole ID na interval depth sahihi; to lazima izidi from.');
      const collar=(await knownPayloads('collar')).find(c=>String(c.hole_id).toUpperCase()===hole);
      if(collar&&to>Number(collar.depth_m)+1e-6)throw new Error(`Interval inazidi urefu wa shimo (${collar.depth_m} m).`);
      const role=kind==='assay'?$('#intervalQaRole').value:'primary';
      const clash=(await knownPayloads('interval')).find(i=>String(i.hole_id).toUpperCase()===hole&&i.kind===kind&&
        (kind==='lithology'||role==='primary'&&(i.qa_role||'primary')==='primary')&&from<Number(i.to_m)-1e-9&&to>Number(i.from_m)+1e-9);
      if(clash)throw new Error(`Interval inagongana na ${clash.from_m}–${clash.to_m} m (${kind==='assay'?'assay':'lithology'}) iliyopo tayari.`);
      if(kind==='assay'){
        const grade=Number($('#intervalGrade').value);if(!Number.isFinite(grade)||grade<0)throw new Error('Grade ya assay iwe namba isiyo hasi.');
        const unit=$('#intervalUnit').value.trim(),batch=$('#intervalBatch').value.trim()||null;
        const rawLimit=$('#intervalDetectionLimit').value,limit=rawLimit===''?null:Number(rawLimit);
        const rawCertified=$('#intervalCertifiedValue').value,certified=rawCertified===''?null:Number(rawCertified);
        const rawTolerance=$('#intervalTolerance').value,tolerance=rawTolerance===''?10:Number(rawTolerance);
        if(!unit)throw new Error('Weka assay unit halisi; mfumo hautabadilisha units kimyakimya.');
        if(limit!==null&&(!Number.isFinite(limit)||limit<0))throw new Error('Detection limit lazima iwe namba isiyo hasi.');
        if(!Number.isFinite(tolerance)||tolerance<=0||tolerance>100)throw new Error('Tolerance iwe zaidi ya 0 hadi 100%.');
        const payload={hole_id:hole,from_m:from,to_m:to,kind:'assay',value_num:grade,value_text:null,unit,qa_role:role,batch_id:batch,tolerance_pct:tolerance};
        if(role==='primary'){
          const below=$('#intervalBelowDetection').checked;
          if(below&&(limit===null||grade>limit))throw new Error('Assay below detection inahitaji detection limit inayofunika raw value.');
          payload.below_detection=below;
          if(limit!==null)payload.detection_limit=limit;
        }else if(role==='blank'){
          if(limit===null)throw new Error('Blank inahitaji detection limit.');
          payload.detection_limit=limit;
        }else if(role==='standard'){
          if(certified===null||!Number.isFinite(certified)||certified<=0)throw new Error('Standard inahitaji certified value chanya.');
          payload.certified_value=certified;
        }else{
          const reference=$('#intervalDuplicateOf').value;
          if(!reference)throw new Error('Chagua primary interval ya kulinganisha duplicate.');
          payload.duplicate_of_interval_uuid=reference;
        }
        await queueDrillholeRecord('interval',payload);
        ['#intervalGrade','#intervalBatch','#intervalDetectionLimit','#intervalCertifiedValue'].forEach(id=>$(id).value='');
        $('#intervalBelowDetection').checked=false;$('#intervalDuplicateOf').value='';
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
  $('#analysisResult').addEventListener('click',async event=>{
    const cancel=event.target.closest('[data-cancel-job]');
    if(cancel){
      cancel.disabled=true;
      try{
        await api(`/jobs/${encodeURIComponent(cancel.dataset.cancelJob)}/cancel`,{method:'POST'});
        renderJobResult(await(await api(`/jobs/${encodeURIComponent(cancel.dataset.cancelJob)}`)).json());
        loadRecentJobs();
      }catch(error){$('#analysisResult').insertAdjacentHTML('beforeend',`<p class="msg">${esc(error.message)}</p>`)}
      return;
    }
    const button=event.target.closest('[data-job-report]');if(!button)return;
    button.disabled=true;
    try{
      const response=await api(`/jobs/${encodeURIComponent(button.dataset.jobReport)}/report.pdf`);
      const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement('a');
      link.href=url;link.download=`chimbasmart-job-${button.dataset.jobReport}.pdf`;link.click();
      setTimeout(()=>URL.revokeObjectURL(url),60000);
    }catch(error){$('#analysisResult').insertAdjacentHTML('beforeend',`<p class="msg">${esc(error.message)}</p>`)}
    finally{button.disabled=false}
  });
  $('#useNextId').addEventListener('click',()=>{const next=$('#useNextId').dataset.next;if(next)$('#id').value=next});
  refreshNextId();
  addEventListener('online',()=>{loadProjects().then(refreshConflicts).catch(()=>{})});
  await Promise.all([renderSamples(),refreshConflicts()]);
});

/* Refresh the suggested next sample number whenever the screen state is refreshed (e.g. after a save). */
const originalUpd=upd;
upd=function(){originalUpd();refreshNextId()};
