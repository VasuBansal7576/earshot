'use strict';
const second=require('../site/listen/recordings/second.json');
const assert=require('node:assert/strict'),path=require('node:path');
const {chromium}=require('playwright-core');
const data=require('../docs/evidence/field/recordings.json');
const readers=require('../docs/evidence/field/readers/summary.json');
(async()=>{
 const [base,folder]=process.argv.slice(2);
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 try{
   const p=await browser.newPage({viewport:{width:1440,height:980},reducedMotion:'reduce'});
   const failures=[],loaded=[];
   p.setDefaultTimeout(9500);
   p.on('pageerror',e=>failures.push(e.message));
   p.on('request',r=>{
     if(!r.url().startsWith(base))failures.push(r.url());
     if(r.url().endsWith('.pcm'))loaded.push(r.url());
   });
   await p.goto(base+'recordings.html');
   const ready=()=>p.waitForSelector('#go:enabled');
   const select=async(id,option)=>{
     await p.selectOption(id,String(option));await ready();
   };
   await ready();
   assert.equal(await p.locator('#clip option').count(),8+readers.samples.length);
   assert.equal(await p.locator('#books-list button').count(),readers.samples.length);
   await p.click('#books-details summary');
   await p.locator('#model-panel:visible').waitFor();
   await p.locator('#model-clip:visible').waitFor();
   await p.click('#model-details summary');
   assert.deepEqual(await p.locator('#model-criteria li').evaluateAll(items=>items.map(x=>x.textContent.endsWith('pass'))),
     ['siren','horn','other','hour','compute'].map(k=>second.criteria[k]));
   assert.match(await p.innerText('#model-verdict'),new RegExp('^'+Object.values(second.criteria).filter(Boolean).length+' of 5'));
   for(const batch of ['check','eval']){
     for(const level of ['normal','quiet']){
       await p.selectOption('#model-sample',batch+'-'+level);
       const a=second.summary[batch][level];
       const counts=['siren','horn','other'].flatMap(k=>['rules','learned','both'].map(m=>a[m][k].named+' / '+a[m][k].files));
       assert.deepEqual(await p.locator('#model-table td').allTextContents(),counts);
     }
   }
   await p.selectOption('#model-sample','check-normal');
   assert.match(await p.innerText('#headline'),new RegExp(data.conditions.default.groups.Siren.siren+' of 34'));
   for(const width of [1440,1200,1070,970,951,940,829,700,610,581,440,390,356,320]){
     await p.setViewportSize({width,height:930});
     assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'width '+width);
     const bad=await p.evaluate(()=>[...document.querySelectorAll('button, h1, h2, [role=cell], dt, dd, .recorder')].filter(n=>
       n.clientWidth&&n.scrollWidth>n.clientWidth+1).map(n=>n.textContent.slice(0,32)));
     assert.deepEqual(bad,[],String(width));
     if(width===390||width===1440)await p.screenshot({path:path.join(folder,'recordings-'+width+'.png'),fullPage:true});
   }
   await p.setViewportSize({width:1280,height:920});
   for(const clip of data.samples){
     await select('#clip',clip.id);
     assert.equal(await p.getAttribute('#creator','href'),clip.original);
     for(const [i,test] of clip.trials.entries()){
       await select('#setting',i);
       const event=second.examples[clip.id][i===1?1:0];
       assert.equal(await p.locator('#model-bits i').count(),event.events.length);
       assert.equal(await p.locator('#model-bits .flag').count(),event.events.filter(x=>x[3]).length);
       const at=event.result.any.end_ms;
       assert.equal(await p.locator('#model-seek').isVisible(),at!==null);
       if(at!==null){
         await p.click('[data-route="1"]');
         await p.click('#model-seek');
         assert.equal(await p.getAttribute('[data-route="0"]','aria-pressed'),'true');
         assert.equal(await p.evaluate(()=>document.activeElement.id),'go');
         assert.ok(Math.abs(+(await p.inputValue('#point'))-at/1000)<.008);
         assert.equal(await p.innerText('#go'),'Resume');
       }
       assert.equal(await p.isEnabled('#jump'),test.opened>0);
       assert.equal(+(await p.getAttribute('#point','max')),clip.frames/16000);
       assert.match(await p.innerText('#state'),/decisions agree|Browser and QNX differ/);
       if(test.opened){
         await p.click('#jump');
         const want=Math.max(0,(test.first_end_ms-6)/1000-.35);
         assert.ok(Math.abs(+(await p.inputValue('#point'))-want)<.008);
       }
     }
   }
   assert.equal(loaded.length,8);
   for(const [k,sample] of readers.samples.entries()){
     await p.locator('#books-list button').nth(k).click();
     await ready();
     assert.equal(await p.inputValue('#clip'),String(sample.id));
     assert.equal(await p.isVisible('#model-clip'),false);
     assert.equal(new URL(p.url()).hash,'#first');
     assert.equal(await p.evaluate(()=>document.activeElement.id),'clip');
     for(const [j,take] of sample.trials.entries()){
       await select('#setting',j);
       const key=['default','quiet','horn'][j];
       assert.equal(await p.inputValue('#books-mode'),key);
       assert.equal(await p.isEnabled('#jump'),take.opened>0);
       assert.equal(await p.getAttribute('#creator','href'),sample.original);
       const totals=Object.values(readers.results).map(d=>d[key]);
       assert.deepEqual(await p.locator('#books-table tbody td').allTextContents(),
        totals.flatMap(s=>[s.open.toLocaleString('en-US')+' / '+s.files.toLocaleString('en-US'),
          s.readers_open+' / '+s.readers]));
       assert.match(await p.innerText('#state'),/decisions agree|Browser and QNX differ/);
     }
   }
   assert.equal(loaded.length,8+readers.samples.length);
   await p.reload();await ready();
   assert.equal(await p.inputValue('#clip'),String(readers.samples.at(-1).id));
   const books=base+'docs/evidence/field/readers/summary.json';
   await p.route(books,r=>r.fulfill({json:{...readers,results:{}}}));
   await p.reload();await ready();
   assert.equal(await p.locator('#clip option').count(),8);
   assert.equal(await p.isVisible('#books-panel'),false);
   assert.equal(await p.inputValue('#clip'),String(data.samples[0].id));
   await p.unroute(books);await p.reload();await ready();
   console.log('PASS',readers.samples.length*3,'book replays, two complete splits, selection and tampered study handling.');
   for(const key of ['open','siren','horn','same_energy_or_more']){
     await p.selectOption('#view',key);
     const rows=await p.locator('#groups [role=cell]').allTextContents();
     const expected=Object.keys(data.conditions.default.groups).flatMap(k=>['default','quiet','horn'].map(c=>{
       const v=data.conditions[c].groups[k];return v[key]+' / '+v.files;
     }));
     assert.deepEqual(rows,expected);
   }
   await select('#clip',data.samples[0].id);
   await p.click('#go');
   await p.waitForFunction(()=>+document.getElementById('point').value>.06);
   await p.click('[data-route="1"]');
   assert.equal(await p.innerText('#go'),'Pause');
   await p.click('#go');
   assert.equal(await p.getAttribute('[data-route="1"]','aria-pressed'),'true');
   await p.goto(base+'recordings.html');
   await ready();
   const url=base+'listen/recordings/'+data.samples[2].id+'.pcm';
   await p.route(url,r=>r.fulfill({status:200,body:'damaged'}));
   await p.selectOption('#clip',String(data.samples[2].id));
   await p.locator('#retry:visible').waitFor();
   assert.ok(await p.isDisabled('#go'));
   await p.unroute(url);
   await p.click('#retry');await ready();
   const modelURL=base+'listen/recordings/second.json';
   await p.route(modelURL,r=>r.fulfill({status:200,json:{...second,promising:!second.promising}}));
   await p.goto(base+'recordings.html');
   await ready();
   await p.locator('#model-retry:visible').waitFor();
   assert.equal(await p.locator('#model-clip').isVisible(),false);
   assert.equal(await p.locator('#model-panel').isVisible(),false);
   await p.unroute(modelURL);
   await p.click('#model-retry');
   await p.locator('#model-clip:visible').waitFor();
   await p.locator('#model-panel:visible').waitFor();
   console.log('PASS 24 independent flag timelines, 36 model counts, five criteria and a modified model result.');
   await p.goto(base+'recordings.html?clip=378257&test=default');await ready();
   assert.equal(await p.inputValue('#clip'),'378257');
   assert.equal(await p.innerText('#answer'),'Mute stayed on.');
   assert.equal(await p.innerText('#level'),'Silent');
   await select('#setting',2);
   assert.equal(new URL(p.url()).searchParams.get('test'),'horn');
   await p.reload();await ready();
   assert.equal(await p.inputValue('#setting'),'2');
   assert.equal(await p.inputValue('#clip'),'378257');
   await p.goto(base+'recordings.html?clip=unknown&test=no');await ready();
   assert.equal(await p.inputValue('#clip'),String(data.samples[0].id));
   assert.equal(await p.inputValue('#setting'),'0');
   assert.deepEqual(failures,[]);
   console.log('PASS verified replay, 24 QNX comparisons, 84 group cells, 14 screen widths and damaged recording retry.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
