/* Chrome regression exercise. Muted, loopback only, no camera or microphone. */
const {chromium}=require('playwright-core');
const path=require('path');
const assert=require('assert/strict');
(async()=>{
 const [phone,room]=process.argv.slice(2);
 assert.match(phone,/^http:\/\/127\.0\.0\.1:\d+\//);
 assert.match(room,/^http:\/\/127\.0\.0\.1:\d+\//);
 const br=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 const errors=[];
 try{
 const p=await br.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 p.setDefaultTimeout(25000);
 p.on('pageerror',e=>errors.push(e.message));
 p.on('console',m=>{if(m.type()==='error')console.log(m.text().replace(/http.*?\s/,'URL '))});
 await p.goto(phone);
 await p.waitForFunction(()=>document.querySelector('#multi-status')?.textContent.includes('Speech and'));
 await p.click('button[data-preset=nature]');
 await p.waitForFunction(()=>document.querySelector('#g2').value==='4');
 await p.click('#store-mix');
 assert.equal(await p.locator('#stems input').count(),20);
 await p.locator('#g2').focus();await p.keyboard.press('ArrowRight');
 await p.waitForTimeout(500);
 const stats=async()=>await (await p.request.get('http://127.0.0.1:7001/stats')).json();
 assert.equal((await stats()).gains[2],5);
 await p.click('#load-mix');
 await p.waitForFunction(()=>document.querySelector('#mix-response').textContent.includes('confirmed'));
 assert.equal((await stats()).gains[2],4);
 await p.click('#forget-mix');
 await p.click('#horn');await p.waitForTimeout(350);assert.equal((await stats()).horn,1);
 await p.click('#horn');await p.click('#multitrack');await p.click('[data-preset=cafe]');
 await p.click('[data-tab=fit]');
 await p.click('[data-profile=moderate]');
 await p.waitForFunction(()=>!document.querySelector('#reference-fit').disabled);
 await p.click('#reference-fit');
 await p.waitForTimeout(400);
 assert.equal((await stats()).profile,'ref_moderate');
 await p.click('[data-profile=sloping]');await p.waitForTimeout(400);
 assert.equal((await stats()).profile,'ref_sloping');
 await p.click('#reference-fit');await p.waitForTimeout(400);
 assert.equal((await stats()).profile,'sloping');
 await p.locator('.extra summary').click();
 for(let i=0;i<12;i++)await p.click('[data-pref="'+(i%3===0?35:20)+'"]');
 await p.click('#save-fit');
 await p.waitForFunction(()=>document.querySelector('#fit-profile-meta').textContent==='personal');
 assert.equal((await stats()).bands[0],35);
 await p.click('[data-profile=normal]');await p.click('[data-mode=loss]');
 await p.waitForTimeout(400);assert.equal((await stats()).empathy,'loss');
 await p.click('[data-mode=normal]');
 assert.equal((await stats()).tracks,0);
 await p.waitForFunction(()=>document.querySelector('#fit-profile-meta').textContent==='normal');
 assert.deepEqual(errors,[]);
 console.log('phone OK');
 if(process.argv.includes('--phone-only'))return;
 await p.goto(room);
 for (const width of [390,320,1280]){
   await p.setViewportSize({width,height:844});
   const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
   console.log('layout',dims);assert.ok(dims[0]<=width+1);
 }
 const pairs=require('node:fs').readFileSync('docs/evidence/field/profiles.csv','utf8')
   .trim().split(/\r?\n/).slice(1).map(row=>row.split(','));
 assert.equal(pairs.length,18);
 const signed=x=>(x>0?'+':'')+x.toFixed(3);
 for(const [id,label] of [['mild','Mild'],['moderate','Moderate'],['sloping_hf','High-frequency loss']]){
   const rows=pairs.filter(row=>row[1]===id);
   assert.equal(rows.length,6);
   await p.click('[data-aid='+id+']');
   const d=rows.map(row=>Number(row[3])-Number(row[2]));
   assert.equal(await p.textContent('#paired-result'),
     'Mean change '+signed(d.reduce((s,v)=>s+v,0)/6)+' · Improved in '+d.filter(x=>x>0).length+' of 6 recordings.');
   for(const [scene,,a,b] of rows){
     await p.click('#paired [data-scene='+scene+']');
     assert.ok((await p.textContent('#paired-result')).includes(label+' '+signed(b-a)),id+' '+scene);
   }
 }
 await p.click('[data-hear=mix]');
 await p.waitForFunction(()=>document.querySelector('#duet-player').currentTime>.7);
 await p.click('[data-hear=focus-b]');
 await p.waitForFunction(()=>document.querySelector('#duet-player').currentTime>.8);
 await p.locator('#duet-player').evaluate(a=>a.pause());
 await p.click('.voice-form summary');
 const upload=async(id,name)=>p.setInputFiles(id,path.resolve('models/out/voice/demo/'+name+'.wav'));
 await upload('#one','a');await upload('#two','mix');
 await p.click('#process-voice');
 await p.waitForFunction(()=>!document.getElementById('process-voice').disabled,null,{timeout:70000});
 console.log('voice',await p.textContent('#voice-status'));assert.equal(await p.isVisible('#heard'),true);
 await p.click('.voice-form details summary');await upload('#one','me');await upload('#turns','exchange');
 await p.click('#process-voice');
 await p.waitForFunction(()=>!document.getElementById('process-voice').disabled,null,{timeout:70000});
 console.log('auto',await p.textContent('#voice-status'));assert.equal(await p.isVisible('#heard'),true);
 await p.locator('#turns').setInputFiles([]);
 await p.click('#process-voice');
 await p.waitForFunction(()=>!document.getElementById('process-voice').disabled,null,{timeout:70000});
 assert.match(await p.textContent('#voice-status'),/No confident match/);
 assert.equal(await p.isVisible('#heard'),false);
 console.log('absent voice declined');
 await p.goto(new URL('studio.html',room).href);
 await p.waitForFunction(()=>!document.getElementById('play').disabled);
 assert.equal(await p.locator('.channel').count(),21);
 for(const width of [320,390,1280]){
   await p.setViewportSize({width,height:844});
   const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
   console.log('studio layout',dims);assert.ok(dims[0]<=width+1);
 }
 const choices=await p.locator('#room option').evaluateAll(opts=>opts.map(o=>o.value));
 assert.equal(choices.length,30);
 for(const scene of [...choices.filter(v=>v!=='park'),'park']){
   await p.selectOption('#room',scene);
   await p.waitForFunction(()=>!document.getElementById('play').disabled);
   assert.ok(await p.evaluate(()=>{
     for(const ear of [0,1])for(let i=0;i<n;i+=131){
       let v=channels[20][ear][i];
       for(let k=0;k<20;k++)v+=channels[k][0][i];
       if(!Number.isFinite(v)||Math.abs(v)>1.001)return false;
     }
     return n===96000;
   }));
 }
 await p.click('#play');
 await p.waitForFunction(()=>parseFloat(document.getElementById('elapsed').textContent)>.2);
 await p.click('[data-mix=birds]');
 assert.equal(await p.inputValue('#ch2'),'9');
 await p.click('[aria-label="Solo Speech"]');
 assert.equal(await p.getAttribute('[aria-label="Solo Speech"]','aria-pressed'),'true');
 await p.click('#play');
 await upload('#studio-file','mix');
 await p.waitForFunction(()=>!document.getElementById('play').disabled,null,{timeout:125000});
 assert.ok(await p.evaluate(()=>channels.slice(0,20).every(a=>a[0].some(v=>v!==0))));
 console.log('studio OK');
 await p.goto(new URL('trace.html',room).href);
 await p.waitForFunction(()=>document.querySelector('#probe').textContent.includes('Block'));
 await p.locator('#zoom').fill('5');
 await p.locator('#center').fill('65');
 await p.click('#reset');
 assert.equal(await p.inputValue('#center'),'0');
 for(const width of [320,390,1280]){
   await p.setViewportSize({width,height:844});
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 }
 console.log('dispatch OK');
 assert.deepEqual(errors,[]);
 } finally {console.log('errors',errors);await br.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
