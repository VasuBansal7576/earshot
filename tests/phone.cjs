/* Deterministic UI contract only. The controller's real path is exercised by
 * tests/experience.cjs and tests/remote.py. No network or physical audio. */
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {chromium}=require('playwright-core');

(async()=>{
 const [,folder,mode]=process.argv.slice(2);
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 let timer;
 try {
   const p=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true,reducedMotion:'reduce'});
   const errors=[],messages=[];
   p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
   p.setDefaultTimeout(4500);
   const url='http://127.0.0.1:7896/';
   const data={t:'stats',engine:'onnxruntime',pipeline:'core_real',safety_engine:'core_real',
    src:'BIG',streaming:0,source_blocks:1576,blocks:1577,ai_pid:101,ai_ready_pid:101,small_pid:55,small_ready_pid:55,
    action_serial:3,preset:'cafe',profile:'normal',empathy:'normal',g_voice_db:6,g_rest_db:-20,tracks:0,horn:0,
    gains:Array(20).fill(-20),levels:Array(20).fill(-120),meter:Array(20).fill(-120),meter_mask:0,tracks_active:0,
    slack_ms:[5.9,5.6,5.92],in_dbfs:-30.5,out_dbfs:-20.2,peak_dbfs:-16,gr_db:0,ceiling_dbfs:-6,
    intervals_over_12ms:0,safety_missing:0,tx_drops:0,silent_blocks:0,host_repeats:1,worst_interval_ms:6.4};
   data.gains[17]=6;
   let socket=null,enabled=false;
   const send=()=>{if(enabled&&socket)socket.send(JSON.stringify(data))};
   await p.route('**/*',r=>{
      if(r.request().url()!==url)throw Error(r.request().url());
      return r.fulfill({body:fs.readFileSync('phone/index.html'),contentType:'text/html; charset=utf-8'});
   });
   await p.routeWebSocket('ws://127.0.0.1:7896/ws',route=>{
     socket=route;
     route.onMessage(s=>{
       const x=JSON.parse(s);
       messages.push(x);
       if(x.t==='fit'&&x.profile.startsWith('personal ')){
         data.profile='personal';data.bands=x.profile.split(' ').slice(1).map(Number);
       }
       if(x.t==='set'){
         if(x.g_rest_db!==undefined&&x.g_rest_db!==data.g_rest_db){data.g_rest_db=x.g_rest_db;data.gains.fill(x.g_rest_db)}
         if(x.g_voice_db!==undefined)data.g_voice_db=x.g_voice_db;
         data.gains[17]=data.g_voice_db;
       }
       if(x.t==='tracks'){
         if(['on','off'].includes(x.value))data.tracks=+(x.value==='on');
         else {const [i,v]=x.value.split(' ').map(Number);data.gains[i]=v}
       }
       send();
     });
     send();
   });
   const text=id=>p.locator('#'+id).textContent();
   const has=(id,str)=>p.waitForFunction(([id,str])=>document.getElementById(id).textContent.includes(str),[id,str]);
   const shot=name=>p.screenshot({path:path.join(folder,'phone-test-'+name+'.png'),animations:'disabled'});
   const tab=t=>p.click('[data-tab="'+t+'"]');
   await p.goto(url+'#timing');
   assert.equal(await text('slack-now'),'—');
   assert.equal(await text('law1-badge'),'—');
   assert.equal(await p.getAttribute('#spark-line','d'),'');
   assert.ok(await p.isDisabled('[data-preset="cafe"]'));
   enabled=true;send();timer=setInterval(send,230);
   await has('hdr-src','IDLE');
   assert.equal(await text('slack-now'),'—');
   await tab('chaos');
   assert.ok(await p.isDisabled('[data-chaos="kill_ai"]'));
   await tab('mix');await shot('idle');
   Object.assign(data,{streaming:1,meter_mask:(1<<20)-1,tracks:1,tracks_active:1,intervals_over_12ms:3});
   data.meter[2]=-23;data.meter[17]=-28;data.meter[1]=-31;
   send();await has('hdr-conn-txt','LIVE');
   await has('around','Birds');
   assert.ok(await p.locator('#around button').count()<=3);
   Object.assign(data,{tracks_active:0,meter_mask:1<<17});
   send();await has('around','No strong estimates');
   assert.equal(await p.locator('#around button').count(),0);
   Object.assign(data,{tracks_active:1,meter_mask:(1<<20)-1,source_sessions:3});
   send();await has('around','Birds');
   data.meter.fill(-100);data.source_sessions=4;send();
   await has('around','No strong estimates');
   data.meter[2]=-23;data.meter[17]=-28;data.meter[1]=-31;
   data.source_sessions=5;send();await has('around','Birds');
   assert.equal(await p.inputValue('#g17'),'6');
   assert.equal(await p.locator('#g2').evaluate(x=>x.parentNode.querySelector('meter').value),-23);
   await p.click('#show-all');assert.equal(await p.isHidden('#stems'),true);
   await p.click('[aria-label="Adjust Birds"]');
   assert.equal(await p.evaluate(()=>document.activeElement.id),'g2');
   await p.click('#store-mix');data.gains[2]=5;data.g_rest_db=-40;send();
   await p.click('#load-mix');await has('mix-response','confirmed');
   assert.equal(data.gains[2],-20);assert.equal(data.g_rest_db,-20);
   await p.click('#forget-mix');
   for(const w of [320,360,390,430,600]){
     await p.setViewportSize({width:w,height:844});
     for(const name of ['mix','laws','timing','chaos','fit']){
       await tab(name);
       const width=await p.evaluate(()=>document.documentElement.scrollWidth);
       assert.ok(width<=w+1,name+' '+width+' > '+w);
       if(w===390)await shot(name);
     }
   }
   await p.setViewportSize({width:390,height:844});
   await tab('laws');assert.equal(await text('law1-badge'),'LATE');
   assert.equal(await text('law-slow'),'3');
   await tab('timing');assert.equal(await text('slack-now'),'5.92 ms');
   assert.equal(await text('slack-min'),'min 5.60 ms');
   await tab('chaos');
   const fault='[data-chaos="kill_ai"]';
   await p.click(fault);await tab('mix');await tab('chaos');
   await p.click(fault);assert.equal(messages.filter(x=>x.t==='chaos').length,0);
   await p.click(fault);
   await has('chaos-receipt','Waiting');
   Object.assign(data,{action_serial:4,action:1,action_rc:0,action_pid:101,ai_ready_pid:0,ai_pid:102});send();
   await has('chaos-receipt','new worker');
   data.ai_ready_pid=102;send();await has('chaos-receipt','101 → 102');
   await p.click(fault);await p.click(fault);
   Object.assign(data,{action_serial:5,action:2,action_pid:999});send();await has('chaos-receipt','No confirmation');
   await tab('fit');await p.click('#listening-check summary');
   await p.click('#guided');
   assert.ok(await p.isDisabled('#yes'));
   await p.click('#tone');await p.waitForSelector('#yes:enabled');
   await p.click('#yes');
   assert.match(await text('tone'),/-52/);
   await p.click('#tone');await p.waitForSelector('#no:enabled');await p.click('#no');
   assert.match(await text('tone'),/-49/);
   await p.click('#tone');await p.waitForSelector('#yes:enabled');await p.click('#yes');
   await has('tone-label','500 Hz');
   await p.click('#back-fit');await has('tone-label','250 Hz');
   await shot('guided');
   if(mode==='--guided'){
     for(let band=0;band<12;band++){
       for(let r=0;r<5;r++){
         const value=Number((await text('tone')).match(/-\d+/)[0]);
         await p.click('#tone');await p.waitForSelector('#yes:enabled');
         await p.click(value>=-55+3*(band%5)?'#yes':'#no');
         if((await text('tone-label')).includes('Review')||!(await text('tone-label')).includes((band+1)+'/12'))break;
       }
     }
   }else for(let i=0;i<12;i++)await p.click('#skip');
   await has('tone-label','Review');
   assert.equal(await p.locator('#choices input').count(),12);
   if(mode==='--guided')assert.equal(await p.locator('#choices input').nth(2).inputValue(),'3');
   await p.locator('#choices input').first().fill('89');assert.ok(await p.isDisabled('#save-fit'));
   await p.locator('#choices input').first().fill('17');
   await p.click('#store-fit');await p.click('#reset-fit');await p.click('#read-fit');
   assert.equal(messages.filter(x=>x.t==='fit').length,0);
   await p.click('#save-fit');await has('fit-response','confirmed');
   assert.equal(data.bands[0],17);await p.click('#forget-fit');
   assert.deepEqual(errors,[]);
   enabled=false;await socket.close();socket=null;
   await has('hdr-conn-txt','RETRY');
   assert.equal(await text('law1-badge'),'—');
   assert.ok(await p.isDisabled('#save-fit'));
   console.log('PASS 25 phone layouts, idle and disconnected, metering, saved faders, real-ack requirement, guided '+(mode==='--guided'?'12-band responses':'smoke')+', personal save and apply.');
 }finally{clearInterval(timer);await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
