const { test, expect } = require('@playwright/test');

const baseURL = process.env.PWA_BASE_URL || 'http://127.0.0.1:8000';
const username = process.env.E2E_USER || 'engine-e2e';
const password = process.env.E2E_PASSWORD;

test.setTimeout(900_000);

test('primary PWA executes real available engines through persisted backend jobs', async ({ page }) => {
  page.setDefaultTimeout(30_000);
  await page.goto(baseURL);
  await page.locator('#ph').fill(username);
  await page.locator('#pin').fill(password);
  await page.locator('#go').click();
  await expect(page.locator('#home')).toHaveClass(/on/);

  await page.locator('#home [data-go="geology"]').click();
  await page.locator('#projectCrs').fill('EPSG:32736');
  await page.locator('#projectElevationDatum').fill('MSL');
  await page.locator('#saveProjectMetadata').click();
  await expect(page.locator('#geologyMessage')).toContainText('zimehifadhiwa');
  await page.locator('#back').click();

  const projectId = await page.evaluate(() => localStorage.getItem('pid'));
  const projectedSamples = await page.evaluate(async () => {
    const projectId=localStorage.getItem('pid');
    const token=localStorage.getItem('tok');
    const now=new Date().toISOString();
    const record=(record_type,payload)=>({
      record_uuid:crypto.randomUUID(),project_id:projectId,record_type,payload,
      created_at_utc:now,updated_at_utc:now,device_id:'engine-ui-e2e',
      source_method:'synthetic-engine-ui-test',crs:'EPSG:4326',
    });
    const records=[];
    for(let i=0;i<6;i++){
      const sampleId=`ENGINE-S-${i+1}`;
      const lat=-3.1+Math.floor(i/3)*0.0004;
      const lon=32.2+(i%3)*0.0004;
      records.push(record('sample',{
        sample_id:sampleId,sample_type:'rock_chip',lat,lon,elevation_m:500,
        gps_accuracy_m:2,location_method:'synthetic-engine-ui-test',
      }));
      records.push(record('assay',{
        sample_id:sampleId,value_num:i+1,unit:'g/t',lab_name:'Synthetic test fixture',
        certificate_ref:`SYN-${i+1}`,method:'deterministic fixture',batch_id:'SYNTHETIC',
      }));
    }
    const response=await fetch('/sync/push',{
      method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},
      body:JSON.stringify({records}),
    });
    if(!response.ok)throw new Error(`sample sync failed: ${response.status} ${await response.text()}`);
    const accepted=await response.json();
    if(accepted.accepted.some(item=>item.status!=='accepted'))throw new Error(JSON.stringify(accepted));
    const analysis=await fetch(`/projects/${projectId}/analysis`,{headers:{Authorization:`Bearer ${token}`}});
    if(!analysis.ok)throw new Error(`analysis projection failed: ${analysis.status}`);
    return (await analysis.json()).samples.filter(row=>row.grade!=null);
  });
  expect(projectedSamples).toHaveLength(6);

  const ertSurveyId = `SYN-ERT-${Date.now()}`;
  const geologyResult = await page.evaluate(async ({projectId,ertSurveyId,samples}) => {
    const token=localStorage.getItem('tok');
    const now=new Date().toISOString();
    const record=(record_type,payload)=>({
      record_uuid:crypto.randomUUID(),project_id:projectId,record_type,payload,
      created_at_utc:now,updated_at_utc:now,device_id:'engine-ui-e2e',
      source_method:'synthetic-engine-ui-test',crs:'EPSG:4326',
    });
    const records=[];
    for(let i=0;i<6;i++){
      const holeId=`SYN-DD-${i+1}`;
      const lat=-3.1+Math.floor(i/3)*0.0004;
      const lon=32.2+(i%3)*0.0004;
      records.push(record('collar',{
        hole_id:holeId,kind:'hole',lat,lon,elevation_m:500+i*10,depth_m:100,
        gps_accuracy_m:2,elevation_source:'dgps',
      }));
      records.push(record('survey',{hole_id:holeId,depth_m:0,azimuth_deg:0,dip_deg:90}));
      records.push(record('survey',{hole_id:holeId,depth_m:100,azimuth_deg:0,dip_deg:90}));
      records.push(record('interval',{
        hole_id:holeId,from_m:0,to_m:100,kind:'assay',value_num:i+1,unit:'g/t',
        qa_role:'primary',batch_id:'SYNTHETIC',
      }));
      records.push(record('interval',{
        hole_id:holeId,from_m:0,to_m:30,kind:'lithology',value_text:'WASTE',
      }));
      records.push(record('interval',{
        hole_id:holeId,from_m:30,to_m:100,kind:'lithology',value_text:'ORE',
      }));
      records.push(record('orientation',{
        lat,lon,strike_deg:90,dip_deg:45,kind:'surveyed',
      }));
    }
    const origin=samples[0];
    records.push(record('ert_survey',{
      survey_id:ertSurveyId,method:'ERT',array_type:'Wenner',
      electrode_spacing_m:5,datum:'MSL',
      field_metadata:{fixture:'deterministic synthetic measured-data-shaped test'},
    }));
    for(let i=0;i<5;i++){
      records.push(record('ert_electrode',{
        survey_id:ertSurveyId,electrode_index:i,electrode_id:`E${i+1}`,
        easting:origin.e+i*5,northing:origin.n,elevation_m:500,quality:'good',
      }));
    }
    for(const [sequence,a,b,m,n,rhoa] of [
      [1,0,1,3,2,100],[2,0,1,2,3,102],[3,3,2,1,0,98],
    ]){
      records.push(record('ert_measurement',{
        survey_id:ertSurveyId,sequence,a_index:a,b_index:b,m_index:m,n_index:n,
        apparent_resistivity_ohm_m:rhoa,quality:'good',
      }));
    }
    const response=await fetch('/sync/push',{
      method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},
      body:JSON.stringify({records}),
    });
    if(!response.ok)throw new Error(`geology sync failed: ${response.status} ${await response.text()}`);
    const accepted=await response.json();
    const invalid=accepted.accepted.filter(item=>item.status!=='accepted');
    if(invalid.length)throw new Error(JSON.stringify(invalid));
    return {accepted:accepted.accepted.length};
  },{projectId,ertSurveyId,samples:projectedSamples});
  expect(geologyResult.accepted).toBeGreaterThan(0);

  await page.locator('#home [data-go="analysis"]').click();
  async function run(engine, expected, resourceMethod='idw') {
    await page.locator('#jobEngine').selectOption(engine);
    if(engine==='resource_block_model'){
      await page.locator('#resourceDomain').fill('ORE');
      await page.locator('#resourceBlockSize').fill('25');
      await page.locator('#resourceSearchRadius').fill('200');
      await page.locator('#resourceDensity').fill('2.7');
      await page.locator('#resourceCutoff').fill('0');
      await page.locator('#resourceMethod').selectOption(resourceMethod);
    }
    if(engine==='pygimli'){
      await page.locator('#ertAnalysisType').selectOption('inversion');
      await expect(page.locator('#ertSavedSurveyId')).toContainText(ertSurveyId);
      await page.locator('#ertSavedSurveyId').selectOption(ertSurveyId);
    }
    await page.locator('#runAnalysis').click();
    await expect(page.locator('#analysisResult')).toContainText(expected,{timeout:240_000});
  }

  await run('trend2d','Trend 2D ·');
  await expect(page.locator('#resultMetadata')).toContainText('Input validation: valid');
  await expect(page.locator('#downloadJobInput')).toBeVisible();
  await run('orientation','Wastani wa mwelekeo');
  await run('idw','IDW');
  await expect(page.locator('#jobGrid')).toBeVisible();
  await run('pykrige','ordinary_kriging');
  await run('downhole_composite','Downhole composites');
  await run('resource_block_model','3D block model');
  await expect(page.locator('#blockModel3d')).toBeVisible();
  const jobId=await page.locator('[data-job-report]').getAttribute('data-job-report');
  const report=await page.evaluate(async id=>{
    const response=await fetch(`/jobs/${id}/report.pdf`,{
      headers:{Authorization:`Bearer ${localStorage.getItem('tok')}`},
    });
    return {status:response.status,type:response.headers.get('content-type'),size:(await response.arrayBuffer()).byteLength};
  },jobId);
  expect(report).toMatchObject({status:200,type:'application/pdf'});
  expect(report.size).toBeGreaterThan(100);

  await run('resource_block_model','3D block model','ordinary_kriging_3d');
  await expect(page.locator('#analysisResult')).toContainText('ordinary_kriging_3d');
  await run('gempy','3D geological model');
  await expect(page.locator('#analysisResult')).toContainText(/Surfaces: [1-9]\d*/);
  await expect(page.locator('#blockModel3d')).toBeVisible();
  await expect(page.locator('#blockModel3d')).toHaveAttribute('aria-label',/GemPy.*not block-model cells/);
  await run('loopstructural','3D geological model');
  await expect(page.locator('#analysisResult')).toContainText(/Surfaces: [1-9]\d*/);
  await expect(page.locator('#blockModel3d')).toBeVisible();
  await expect(page.locator('#blockModel3d')).toHaveAttribute('aria-label',/LoopStructural.*not block-model cells/);
  await run('pygimli','measured-data inversion');
  await expect(page.locator('#ertSection')).toBeVisible();
  await expect(page.locator('#analysisResult')).toContainText('measured-data inversion');
  await expect(page.locator('#analysisResult')).not.toContainText('synthetic forward simulation');
});
