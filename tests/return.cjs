/* Check playback straight from the recovery ZIPs. No guest or audio device needed. */
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');
const study=require('../site/listen/return.json');

(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(origin));
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await browser.newPage({viewport:{width:1380,height:980},reducedMotion:'reduce'});
    p.setDefaultTimeout(16000);
    const calls=[],errors=[];
    let damaged=false,block=false,full=false;
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push('Unexpected request');
    });
    const bytes=/^bytes=(\d+)-(\d+)$/;
    await p.route('**/recovery/boot-*.zip',async route=>{
      const req=route.request();
      const id=Number(req.url().match(/boot-(\d)\.zip$/)[1]);
      const parts=bytes.exec(req.headers().range);
      assert(parts,'Expected a range request');
      const [,a,b]=parts.map(Number);
      const clip=Object.values(study.boots[id-1].clips).find(c=>c.at===a&&c.length===b+1-a);
      assert(clip,'Unexpected archive slice');
      calls.push([id,a,b]);
      if(full)return route.fulfill({status:200,body:'Host without range support'});
      if(block)return route.abort();
      if(!damaged)return route.continue();
      damaged=false;
      const response=await route.fetch(),body=await response.body();
      assert.equal(response.status(),206);
      assert.equal(body.length,b+1-a);
      body[0]^=2;
      await route.fulfill({response,body});
    });
    const play=p.locator('#play'), button=p.locator('#attempt button');
    const playing=()=>p.waitForFunction(()=>document.getElementById('play').textContent==='Pause');
    const ready=()=>p.waitForFunction(()=>document.getElementById('deck').getAttribute('aria-busy')==='false');
    const shot=name=>p.screenshot({path:path.join(folder,'return-'+name+'.png'),fullPage:true,animations:'disabled'});
    await p.goto(origin+'return.html');
    await ready();
    assert.equal(calls.length,0);
    assert.equal(await p.locator('#line option').count(),21);
    assert.equal(await p.locator('.datum').count(),12);
    assert.equal(await p.locator('#ledger h3').count(),4);
    assert(await button.first().isDisabled());
    await play.click();await playing();
    await p.waitForFunction(()=>+document.getElementById('seek').value>=180);
    assert.equal(calls.length,4);
    assert.deepEqual(calls.map(c=>c[0]).sort(),[1,1,2,2]);
    await p.locator('#conditions button').last().click();
    await p.locator('#versions button').last().click();
    assert(Number(await p.inputValue('#seek'))>165);
    assert(await button.first().isDisabled());
    await p.locator('#conditions button').first().click();
    await p.locator('#attempt button:enabled').last().click();
    await p.locator('#reveal').waitFor();
    assert.match(await p.innerText('#facts'),/Fresh start/);
    await p.check('#slow');await p.click('#jump');
    await p.waitForFunction(()=>+document.getElementById('seek').value>=750);
    await play.click();
    assert.equal(calls.length,4);
    const jumps=p.locator('#facts button');
    assert.equal(await jumps.count(),2);
    for(const i of [0,1]){
      const target=jumps.nth(i);
      const label=await target.getAttribute('aria-label');
      const seconds=Number(label.match(/at ([0-9.]+) seconds/)[1]);
      await target.click();await playing();
      assert.equal(await p.locator('#versions button').nth(i).getAttribute('aria-pressed'),'true');
      assert.equal(await p.locator('#conditions button').first().getAttribute('aria-pressed'),'true');
      const at=Number(await p.inputValue('#seek'))*.001;
      assert(at>=Math.max(0,seconds-.43)&&at<=seconds+.1);
      assert.match(await p.innerText('#status'),/Largest difference/);
      await play.click();
    }
    assert.equal(calls.length,4);
    await p.locator('#reveal details summary').click();
    const widths=[320,350,375,390,420,500,625,768,840,884,885,970,1060,1170,1380,1600];
    for(const width of widths){
      await p.setViewportSize({width,height:930});
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1&&
        [...document.querySelectorAll('button:enabled,select')].every(n=>!n.offsetWidth||n.getBoundingClientRect().right<=innerWidth+1)),'width '+width);
      if(width===390||width===1380)await shot(width);
    }
    await p.click('#again');
    assert.equal(await p.isVisible('#facts'),false);
    assert(await button.first().isDisabled());
    await p.locator('.datum button').last().click();
    assert.equal(await p.inputValue('#pair'),'1');
    assert.equal(await p.inputValue('#line'),study.cases.at(-1).name);
    await p.click('#jump');await playing();await play.click();
    assert.deepEqual(calls.slice(-4).map(c=>c[0]).sort(),[3,3,4,4]);
    await p.selectOption('#pair','0');
    damaged=true;await play.click();await ready();
    assert.match(await p.innerText('#status'),/did not match/);
    await play.click();await playing();await play.click();
    await p.selectOption('#pair','1');
    block=true;await play.click();await ready();block=false;
    assert.match(await p.innerText('#status'),/No audio played/);
    full=true;await play.click();await ready();full=false;
    assert.match(await play.innerText(),/Load \d+ MB/);
    await p.selectOption('#pair','0');
    assert(await p.isEnabled('#jump'));
    const lengths=await p.evaluate(async()=>{
      const data=await ReturnAudio.index(document.querySelector('main').dataset.proof);
      let checked=0;
      for(const pair of [[0,1],[3,2]])for(const c of data.cases){
        const tracks=await ReturnAudio.load(pair.map(i=>data.boots[i]),c,new AbortController().signal,false);
        if(tracks.length!==4)throw Error('Missing track');
        const levels=tracks.map(x=>{
          if(x.length!==192000)throw Error('Length mismatch');
          let v=0;
          for(const s of x){if(Math.abs(s)>.800001)throw Error('Peak');v+=s*s}
          return Math.sqrt(v/x.length);
        });
        if(!(Math.min(...levels)>0&&Math.max(...levels)-Math.min(...levels)<1e-7))throw Error('Level mismatch');
        checked++;
      }
      return checked;
    });
    assert.equal(lengths,42);
    await p.goto(origin+'return.html?take=r14-soft-600&test=2#listen');await ready();
    assert.equal(await p.inputValue('#line'),'r14-soft-600');
    assert.equal(await p.inputValue('#pair'),'1');
    await p.selectOption('#pair','0');
    assert.equal(new URL(p.url()).searchParams.get('test'),'1');
    await p.goto(origin+'return.html?take=unknown&test=2');await ready();
    assert.equal(await p.inputValue('#line'),study.cases[0].name);
    assert.equal(await p.inputValue('#pair'),'0');
    assert.deepEqual(errors,[]);
    console.log('PASS 42 blind comparisons from all 144 QNX takes, matched levels, on-demand range requests, corrupt and unavailable replay, keyboard controls and',widths.length,'widths.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
