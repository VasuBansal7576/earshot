// Muted playback of every archived example and a check for links into private runs.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'), path=require('node:path');
const data=require('../site/data.json');

(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await b.newPage({viewport:{width:1280,height:960},reducedMotion:'reduce'});
    p.setDefaultTimeout(10000);
    let expectedFailure=false;
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    p.on('response',r=>{if(r.status()>=400 && !(expectedFailure && r.status()===503))errors.push([r.status(),r.url()])});
    p.on('request',r=>{if(!r.url().startsWith(origin)) errors.push(r.url())});
    await p.goto(origin+'lab.html');
    await p.waitForSelector('.law-card');
    assert.equal(await p.locator('.scene-btn').count(),10);
    assert.equal(await p.locator('#numbers-tbody tr').count(),data.numbers.length);
    assert.match(await p.innerText('#hero-subtitle'),/earlier build/);
    for(const width of [320,360,390,540,640,760,860,960,1040,1280]){
      await p.setViewportSize({width,height:960});
      const actual=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(actual<=width+1,'overflow at '+width+' => '+actual);
      if([390,1280].includes(width))await p.screenshot({path:path.join(folder,'archive-'+width+'.png')});
    }
    const urls=await p.locator('a[href]').evaluateAll(a=>[...new Set(a.map(x=>x.href.split('#')[0]))]);
    assert.ok(urls.length>=12);
    for(const url of urls){
      assert.ok(url.startsWith(origin));
      assert.ok(!url.includes('/out/'));
      const r=await p.request.get(url);
      assert.equal(r.status(),200,url);
      assert.ok((await r.body()).length>60);
    }
    const play=p.locator('#play-btn');
    // An unavailable asset must leave a usable retry button.
    const asset=origin+data.scenes.find(s=>s.id==='cafe').tracks.original.url;
    expectedFailure=true;
    await p.route(asset,r=>r.fulfill({status:503,body:'try again'}),{times:1});
    await play.click();
    await p.waitForFunction(()=>document.querySelector('#decode-status').innerText==='Error');
    assert.ok(await play.isEnabled());
    expectedFailure=false;
    const count=new Set();
    for(const scene of data.scenes){
      await p.locator('[data-scene="'+scene.id+'"]').click();
      await p.waitForFunction(id=>{
        const s=window.__earshotAudio.state;
        return s.sceneId===id&&document.querySelector('#decode-status').innerText==='Decoded';
      },scene.id);
      await play.click();
      await p.waitForFunction(()=>window.__earshotAudio.state.isPlaying&&window.__earshotAudio.state.offset>0);
      for(const [k,track] of Object.entries(scene.tracks)){
        if(!track?.url) continue;
        count.add(track.url);
        if(!['original','earshot','empathy','empathyUnaided'].includes(k))continue;
        await p.locator('#mode-btn-'+k).click();
        assert.equal(await p.evaluate(()=>window.__earshotAudio.state.mode),k);
      }
      if(scene.tracks.empathyNatural?.url){
        await p.locator('#msbg-natural-btn').click();
        assert.equal(await p.evaluate(()=>window.__earshotAudio.state.msbgLevel),'natural');
        await p.locator('#msbg-matched-btn').click();
      }
      if(scene.tracks.speech?.url){
        await p.locator('#slider-voice').press('Home');
        assert.equal(await p.evaluate(()=>window.__earshotAudio.state.voiceDb),-60);
      }
      await play.click();
      assert.equal(await p.evaluate(()=>window.__earshotAudio.state.isPlaying),false);
    }
    const seen=await p.evaluate(()=>window.__earshotAudio.state);
    assert.deepEqual(new Set(seen.decodedUrls),count);
    assert.equal(seen.residualKeys.length,3);
    await play.click();
    await p.waitForFunction(()=>window.__earshotAudio.state.isPlaying);
    const clips=p.locator('.law-audio-el');
    assert.equal(await clips.count(),3);
    for(let i=0;i<3;i++){
      await clips.nth(i).evaluate(a=>a.play());
      await p.waitForFunction(i=>{
        const audio=[...document.querySelectorAll('audio')];
        return audio[i].currentTime>0 && !audio[i].paused && audio.filter(a=>!a.paused).length===1
          && !window.__earshotAudio.state.isPlaying;
      },i);
    }
    await play.click();
    await p.waitForFunction(()=>window.__earshotAudio.state.isPlaying&&[...document.querySelectorAll('audio')].every(a=>a.paused));
    await p.evaluate(()=>window.dispatchEvent(new Event('pagehide')));
    assert.equal(await p.evaluate(()=>window.__earshotAudio.state.isPlaying),false);
    assert.deepEqual(errors,[]);
    console.log('PASS',urls.length,'local documents,',count.size,'decoded tracks, 3 fault captures, retry, mutual exclusion and 10 widths');
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
