'use strict';
const {chromium}=require('playwright-core');
const path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const [origin,folder]=process.argv.slice(2);
 assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 try {
  const p=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
  p.setDefaultTimeout(8000);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(r.method()!=='GET'||r.url().startsWith('http')&&!r.url().startsWith(origin))errors.push(r.url())});
  const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
  const ready=async()=>{
    await p.locator('#play:enabled').waitFor();assert.deepEqual(errors,[]);
  };
  const render=async()=>{
    await p.click('#bounce');
    await p.locator('#save[href]').waitFor();
    assert.deepEqual(errors,[]);
    return p.evaluate(async()=>{
      const raw=await (await fetch(document.getElementById('save').href)).arrayBuffer();
      const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw))).join(':');
      const samples=new Float32Array(raw,44);
      const peak=samples.reduce((p,x)=>Math.max(p,Math.abs(x)),0);
      return {hash,peak,n:samples.length};
    });
  };
  await p.goto(origin+'studio.html');await ready();
  const inOrder=await p.evaluate(()=>n===96000&&Array.from({length:2},(_,ear)=>{
    let d=0;
    for(let i=0;i<n;i++){
      let v=channels[20][ear][i];
      for(let k=0;k<20;k++)v+=channels[k][0][i];
      d=Math.max(d,Math.abs(v-original[i*2+ear]));
    }return d;
  }));
  assert.ok(inOrder&&Math.max(...inOrder)<1e-6);
  await p.click('[data-mix="birds"]');await p.selectOption('#profile','2');
  await p.click('#keep');
  const link=await p.getAttribute('#mix-link','href');
  const saved=await render();
  assert.ok(saved.n===192000&&saved.peak<=.501188&&saved.peak>0);
  await shot('studio');
  await p.click('#audition');
  await p.waitForFunction(()=>Number(document.getElementById('seek-print').value)>38);
  await p.click('#audition-in');await p.click('#audition-out');
  await p.click('#play');
  assert.equal(await p.locator('#audition').textContent(),'Play mix');
  await p.click('#play');
  for(const w of [320,360,390,540,600,640,810,930,1024,1280,1440]){
    await p.setViewportSize({width:w,height:900});
    const width=await p.evaluate(()=>document.documentElement.scrollWidth);
    assert.ok(width<=w+1,width+' > '+w);
    if(w===390)await shot('studio-mobile');
  }
  await p.click('#ch2');
  assert.equal(await p.getAttribute('#save','href'),null);
  await p.click('#restore');
  assert.equal(await p.inputValue('#ch2'),'9');
  assert.equal(await p.getAttribute('#mix-link','href'),link);
  await p.click('#clear-settings');
  assert.ok(await p.isHidden('#restore'));
  await p.goto(new URL(link,origin).href);await ready();
  assert.equal(await p.inputValue('#profile'),'2');
  assert.equal(await p.inputValue('#ch2'),'9');
  assert.deepEqual(await render(),saved);
  await p.click('[data-mix="mute"]');
  await p.selectOption('#profile','0');
  assert.equal((await render()).peak,0);
  await p.click('[aria-label="Solo Birds"]');
  assert.ok((await render()).peak>0);
  await p.goto(origin+'studio.html?scene=3&mix=0'+'z'.repeat(42));await ready();
  assert.equal(await p.inputValue('#ch2'),'0');
  assert.match(await p.locator('#ack').textContent(),/Invalid/);
  assert.deepEqual(errors,[]);
  console.log('PASS 11 layouts, scene reconstruction',inOrder,'reproducible stereo WAV link, saved settings, solo and mute, stale/invalid mix rejection');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
