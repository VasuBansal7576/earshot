/* Muted browser tests. --public exercises the original publisher URL.
 * All recording fixtures are synthetic or from the public demo. */
'use strict';
const {chromium}=require('playwright-core');
const path=require('node:path'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
  const [origin,folder,mode]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const external=mode==='--public', localFile=path.join(folder,'fake-mic.wav');
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const p=await b.newPage({viewport:{width:1430,height:960},reducedMotion:'reduce'});
  p.setDefaultTimeout(12000);
  const errors=[],calls=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('request',r=>{if(r.url().startsWith('http'))calls.push([r.method(),r.url()])});
  p.on('requestfailed',r=>{if(!r.failure()?.errorText?.includes('ABORTED'))console.log('request failed',new URL(r.url()).origin,r.failure())});
  const contents=id=>p.locator('#'+id).textContent();
  const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
  const wait=async()=>{
    await p.waitForFunction(()=>!document.getElementById('issue').hidden ||
      !document.getElementById('save').hidden,undefined,{timeout:65000});
    assert.deepEqual(errors,[]);
    assert.equal(await p.isVisible('#issue'),false,await contents('issue'));
  };
  const preview=()=>p.waitForFunction(()=>!document.getElementById('play').disabled);
  const sizes=async active=>{
    for(const width of [320,360,375,390,412,540,550,580,768,840,841,960,1120,1430]){
      await p.setViewportSize({width,height:width>800?960:844});
      const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
      assert.ok(dims[0]<=width+1,'Overflow at '+width+' · '+dims);
      if(width===390)await shot(active?'focus-phone-mix':'focus-phone');
    }
  };
  const info=async()=>p.evaluate(async()=>{
    const get=async id=>(await fetch(document.getElementById(id).href));
    const csv=(await (await get('csv')).text()).trimEnd().split('\n');
    const data=await (await get('export')).arrayBuffer();
    const h=new DataView(data),x=new Float32Array(data,44);
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',x)),v=>v.toString(16).padStart(2,'0')).join('');
    return {float:h.getUint16(20,true),sr:h.getUint32(24,true),n:x.length,rows:csv.length-1,digest,
      peak:x.reduce((a,v)=>Math.max(a,Math.abs(v)),0)};
  });
  try{
    if(external)await p.route('**/focus.html',async route=>{
      const response=await route.fetch();
      await route.fulfill({response,body:(await response.text()).replace(' data-local="1"','')});
    });
    await p.goto(origin+'focus.html');
    await preview();
    assert.equal(await contents('result'),'Café');
    assert(!calls.some(([,s])=>s.includes('/model/')||!s.startsWith(origin)));
    if(!external){await shot('focus');await sizes(false)}
    await p.click('#separate');
    await wait();
    const initial=await info();
    assert.ok(initial.peak>0&&initial.peak<=10**(-6/20));
    assert.equal(initial.n,1400*192);
    assert.equal(initial.rows,1400);
    assert.equal(initial.sr,16000);
    assert.equal(initial.float,3);
    assert.match(await contents('proof-details'),/38e9c07a39d9/);
    assert.ok(await p.isVisible('#jump'));
    console.log(external?'public':'local',initial.digest,await contents('proof-details'));
    if(external){
      assert(calls.some(([,s])=>s.startsWith('https://huggingface.co/')));
      assert(calls.every(([v])=>v==='GET'));
      return;
    }
    await shot('focus-mix');await sizes(true);
    await p.click('#repeat summary');
    await p.selectOption('#rp-length','1');
    await p.selectOption('#rp-speed','.65');
    await p.locator('#rp-at').press('End');
    assert.match(await contents('rp-span'),/7\.40 s . 8\.40 s/);
    await p.locator('#repeat').dispatchEvent('toggle');
    await p.locator('#rp-at').press('ArrowLeft');
    assert.match(await contents('rp-span'),/7\.39 s/);
    await p.click('#rp-play');
    await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Room'));
    await p.click('#rp-play');
    await p.click('#rp-twice');
    await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · My mix'));
    await p.click('#rp-twice');
    assert.equal((await info()).digest,initial.digest);
    for(const width of [320,390,540,800,950,1430]){
      await p.setViewportSize({width,height:895});
      await p.locator('#repeat').scrollIntoViewIfNeeded();
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      if(width===390||width===1430)await shot('repeat-'+width);
    }
    await p.click('#repeat summary');
    await p.click('#play');
    await p.waitForFunction(()=>+document.querySelector('#scrub').value>80);
    const position=+await p.inputValue('#scrub');
    await p.click('#modes button:last-child');
    assert.match(await contents('subtitle'),/subtracting/);
    await p.click('#modes button:nth-child(2)');
    await p.locator('#roomDB').fill('-38');
    await p.locator('#speechDB').fill('8');
    await p.selectOption('#profile','2');
    await wait();
    assert.match(await contents('proof-details'),/174 samples/);
    assert.notEqual((await info()).digest,initial.digest);
    assert.ok(+await p.inputValue('#scrub')>position);
    await p.click('#match');
    await p.click('#jump');
    await p.click('#back');
    await p.click('#play');
    await p.click('#reset');
    await wait();
    assert.equal((await info()).digest,initial.digest);
    await p.click('#new');
    for(const label of ['kitchen','street','applause','office']){
      await p.selectOption('#scene',label);
      await preview();
      assert.equal((await contents('result')).toLowerCase(),label);
    }
    await p.selectOption('#scene','across');
    await preview();
    assert.ok(await p.isChecked('#centered'));
    await p.click('#separate');await wait();
    const aimed=await info();
    assert.match(await contents('proof-details'),/Direction and speech/);
    assert.ok(aimed.peak>0&&aimed.n===192000);
    await shot('focus-across');
    await p.click('#new');await p.uncheck('#centered');
    await p.click('#separate');await wait();
    assert.notEqual((await info()).digest,aimed.digest);
    await p.click('#new');
    await p.selectOption('#scene','aside');
    await preview();
    assert.ok(await p.isChecked('#centered'));
    await p.setInputFiles('#file',path.join(folder,'speaker.wav'));
    await preview();
    await p.check('#centered');
    const downloaded=calls.length;
    await p.click('#separate');
    await p.locator('#issue').waitFor();
    assert.match(await contents('issue'),/stereo channels/);
    assert.equal(calls.length,downloaded);
    await p.setInputFiles('#file',localFile);
    await preview();
    assert.equal(await contents('result'),'Your recording');
    await p.click('#separate');await p.click('#cancel');
    assert.equal(await p.isVisible('#done'),false);
    await p.locator('#manual summary').click();
    await p.setInputFiles('#weights',{name:'last.pt',mimeType:'application/octet-stream',buffer:Buffer.alloc(129)});
    await p.click('#separate');
    await p.locator('#issue').waitFor();
    assert.match(await contents('issue'),/checkpoint/);
    await p.selectOption('#model','big');
    await p.setInputFiles('#weights',path.resolve('models/downloads/big/checkpoints/last.pt'));
    await p.click('#separate');
    await wait();
    assert.match(await contents('proof-details'),/f31c7401/);
    assert.ok((await info()).peak>0);
    await p.click('#repeat summary');await p.click('#rp-twice');
    await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · My mix'));
    await p.click('#clear');
    assert.ok(await p.locator('#repeat').isHidden());
    assert.equal(await p.locator('#rp-signal').evaluate(c=>c.width),0);
    assert.equal(await contents('rp-span'),'');
    assert.equal(await p.getAttribute('#export','href'),null);
    assert.equal(await p.inputValue('#file'),'');
    assert(await p.isDisabled('#play'));
    assert(calls.every(([v,s])=>v==='GET'&&s.startsWith(origin)&&!s.includes('fake-mic')));
    assert.deepEqual(errors,[]);
    console.log('PASS two models, speech in front, no audio uploads, local checkpoint, rejection, cancellation, clear, A/B, gain reset, 7 sources, exports, 14 sizes');
  }catch(e){
    console.error(await contents('issue'),errors);
    await shot('focus-error');
    throw e;
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
