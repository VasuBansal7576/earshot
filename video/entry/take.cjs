/* Acceptance exercise against the actual guest. Keep the raw frames and tap
   coordinates. No simulated input stream, mock state or browser speakers. */
'use strict';
const {chromium}=require('../../tests/node_modules/playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {performance}=require('node:perf_hooks');
const {setTimeout:wait}=require('node:timers/promises');

async function main(){
 const folder=process.argv[2],base='http://127.0.0.1:7001';
 const browser=await chromium.launch({channel:'chrome',headless:true,
     args:['--mute-audio','--disable-background-networking']});
 const shots=path.join(folder,'phone');
 fs.mkdirSync(shots);
 const events=[],readings=[],errors=[];
 try{
  const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,isMobile:true,hasTouch:true});
  page.on('pageerror',error=>errors.push(error.message));
  page.setDefaultTimeout(5000);
  await page.goto(base+'/');
  await page.waitForFunction(()=>document.querySelector('#hdr-conn-txt').textContent.trim()==='LIVE');
  const cur=async()=>{
   const res=await page.request.get(base+'/stats',{timeout:1700});
   const out=await res.json();
   await res.dispose();
   assert.equal(out.engine,'onnxruntime');
   assert.equal(out.streaming,1);
   return out;
  };
  const first=await cur();
  assert.equal(first.preset,'raw');
  const start=performance.now();
  const time=()=>(performance.now()-start)/1000;
  const after=t=>wait(Math.max(0,(t-time())*1000));
  const receipt=async()=>{
    const s=await cur();
    // Source counters bracket this input on the actual playback timeline.
    // Only the guest log establishes when a particular sample was published.
    return Object.fromEntries(['source_sessions','source_blocks','blocks','preset',
      'profile','g_voice_db','g_rest_db','tracks','ai_pid','ai_ready_pid',
      'small_pid','action_serial'].map(k=>[k,s[k]]));
  };
  const tap=async(t,selector,field,value)=>{
    await after(t);
    const target=page.locator(selector);
    const {x,y,width,height}=await target.boundingBox();
    const before=await receipt();
    const ev={tap:time(),x:x+width/2,y:y+height/2,width,height,selector,before};
    assert.ok(ev.x>0&&ev.x<390&&ev.y>0&&ev.y<844,JSON.stringify(ev));
    await target.tap();
    if(field){
     for(let i=0;i<24;i++){
      const s=await cur();
      if(s[field]===value){ev.accepted=time();ev.expected={[field]:value};break;}
      await wait(32);
     }
     assert.ok(ev.accepted,selector);
    }
    if(selector.startsWith('[data-tab='))assert.ok(await target.evaluate(b=>b.classList.contains('active')));
    ev.after=await receipt();
    ev.done=time();
    assert.ok(ev.before.source_blocks<=ev.after.source_blocks);
    assert.equal(ev.after.source_sessions,first.source_sessions);
    events.push(ev);
  };
  let run=true;
  const status=(async()=>{
   while(run){
    const s=await cur();
    readings.push({time:time(),state:s});
    await wait(90);
   }
  })();
  const camera=(async()=>{
    const frames=[];
    while(run){
     const a=time();
     const data=await page.screenshot({type:'png',scale:'device',timeout:2500});
     const b=time();
     const name=String(frames.length).padStart(5,'0')+'.png';
     fs.writeFileSync(path.join(shots,name),data);
     frames.push({name,t:(a+b)/2,open:a,close:b,sha256:crypto.createHash('sha256').update(data).digest('hex')});
     await after(a+.078);
    }
    return frames;
  })();
  let frames;
  try{
   await tap(2.75,'[data-quick="voice"][data-val="6"]','g_voice_db',6);
   await tap(5.25,'[data-quick="rest"][data-val="-20"]','g_rest_db',-20);
   await tap(7.35,'[data-preset="nature"]','preset','nature');
   await tap(9.65,'[data-preset="cafe"]','preset','cafe');
   await tap(12.65,'[data-tab="fit"]');
   await tap(13.80,'[data-profile="mild"]','profile','mild');
   await tap(15.20,'[data-profile="sloping"]','profile','sloping');
   await tap(16.85,'[data-profile="moderate"]','profile','moderate');
   await tap(22.42,'[data-tab="chaos"]');
   const target='[data-chaos="kill_ai"]';
   await tap(25.04,target);
   await page.waitForSelector(target+'.armed');
   const armed=await cur();
   assert.equal(armed.ai_pid,first.ai_pid);
   assert.equal(armed.action_serial,first.action_serial);
   await tap(27.03,target,'action_serial',first.action_serial+1);
   await page.waitForFunction(()=>document.querySelector('#chaos-receipt').textContent.includes('Main worker restarted'));
   const result=await cur();
   assert.equal(result.action,1);
   assert.equal(result.action_pid,first.ai_pid);
   assert.equal(result.action_rc,0);
   assert.notEqual(result.ai_pid,first.ai_pid);
   assert.ok(result.ai_pid>1&&result.ai_pid===result.ai_ready_pid);
   assert.equal(result.small_pid,first.small_pid);
   assert.equal(result.small_pid,result.small_ready_pid);
   assert.equal(result.restarts,first.restarts+1);
   assert.ok(result.source_blocks>armed.source_blocks);
   await after(32.3);
  } finally {
   run=false;
   [frames]=await Promise.all([camera,status]);
  }
  assert.equal(errors.length,0,JSON.stringify(errors));
  assert.ok(frames.length>=115);
  assert.ok(readings.every(x=>x.state.source_sessions===first.source_sessions));
  assert.ok(readings.some(x=>x.state.preset==='nature'&&x.state.tracks===1));
  assert.ok(readings.some(x=>x.state.g_voice_db===6&&x.state.g_rest_db===-20));
  fs.writeFileSync(path.join(shots,'take.json'),JSON.stringify({
      origin:new Date(performance.timeOrigin+start).toISOString(),viewport:[390,844],
      dpr:2,engine:first.engine,start:first.source_sessions,events,frames,readings
  })+'\n');
  console.log('Recorded',frames.length,'phone frames and',readings.length,'live readings');
 } finally {
  await browser.close();
 }
}

main().catch(err=>{console.error(err);process.exitCode=1;});
