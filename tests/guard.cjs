'use strict';
const {chromium}=require('playwright-core');
const path=require('node:path');
const assert=require('node:assert/strict');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try {
    const p=await browser.newPage({viewport:{width:1430,height:950},reducedMotion:'reduce'});
    p.setDefaultTimeout(6000);
    const errors=[],external=[];
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{if(r.method()!=='GET'||r.url().startsWith('http')&&!r.url().startsWith(origin)) external.push(r.url())});
    const text=id=>p.locator('#'+id).textContent();
    const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    const ready=async()=>{
      await p.locator('.scope[aria-busy=false]').waitFor();
      assert.deepEqual(errors,[]);
      assert.equal(await p.isVisible('#issue'),false,await text('issue'));
    };
    const choose=async(kind,snr)=>{
      await p.selectOption('#kind',kind);
      if(snr!=null) await p.locator('#snr').evaluate((e,n)=>{e.value=n;e.dispatchEvent(new Event('input'))},snr);
      await ready();
    };
    await p.goto(origin+'guard.html');
    await ready();
    assert.equal(await text('result'),'Smoke pattern detected.');
    assert.match(await text('subtitle'),/30 ms/);
    assert.ok((await text('play')).includes('Play'));
    await shot('guard');
    for(const width of [320,360,375,390,414,540,620,810,841,960,1024,1280]){
      await p.setViewportSize({width,height:900});
      const w=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(w<=width+1,w+' > '+width);
      if(width===390)await shot('guard-mobile');
    }
    await p.setViewportSize({width:1400,height:950});
    await p.click('#jump');
    assert.equal(await text('pos'),'0.690 s');
    await p.click('#play'); await p.waitForFunction(()=>Number(document.querySelector('#scrub').value)>173);
    await p.click('#raw');
    const before=Number(await p.inputValue('#scrub'));
    await p.click('#routed');
    await p.click('#play');
    assert.ok(Number(await p.inputValue('#scrub'))>=before);
    await p.click('#restart');assert.equal(await text('pos'),'0.000 s');
    await p.click('#left');await ready();
    assert.equal(await p.getAttribute('#left','aria-pressed'),'true');
    await choose('music');
    assert.equal(await text('result'),'The room stayed muted.');
    await p.click('[data-scene="chime"]');await ready();
    assert.match(await text('result'),/false opening/);
    await p.click('[data-scene="yelp"]');await ready();
    assert.match(await text('result'),/missed/);
    await choose('horn',6);
    assert.match(await text('result'),/Horn detected/);
    await p.uncheck('#horn');await ready();
    assert.match(await text('result'),/off/);
    await choose('co',-6);
    const check=await p.evaluate(async()=>{
      const get=id=>fetch(document.getElementById(id).href);
      const data=new Float32Array(await (await get('out')).arrayBuffer(),44);
      const records=(await (await get('trace')).text()).trim().split('\n');
      return [data.length,data.every(x=>Number.isFinite(x)&&Math.abs(x)<.501188),data.some(x=>x!==0),records.length,records.some(x=>x.includes('CO pattern')),records.some(x=>x.includes('Unclassified tone'))];
    });
    assert.deepEqual(check,[1400*192,true,true,1401,true,true]);
    await p.setInputFiles('#file',path.join(folder,'fake-mic.wav'));
    await p.waitForFunction(()=>document.querySelector('#kind').value==='custom');await ready();
    assert.ok((await text('fileinfo')).includes('fake-mic.wav'));
    await p.click('#forget');await ready();
    assert.ok(!(await text('fileinfo')).includes('fake-mic.wav'));
    await p.setInputFiles('#file',{name:'bad.flac',mimeType:'audio/flac',buffer:Buffer.from('invalid')});
    await p.locator('#issue').waitFor();
    assert.equal(await p.isDisabled('#play'),true);
    assert.equal(await p.getAttribute('#out','href'),null);
    await choose('wail');
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    console.log('PASS 12 layouts, muted playback and switching, exact CSV, no requests with file data, false/missed cases, reject invalid input and recover');
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
