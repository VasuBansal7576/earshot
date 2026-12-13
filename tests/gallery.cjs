// Exercise a real recorded-room launcher in a checkout or in the entry folder.
// Python starts isolated, without site packages. All browser audio stays muted.
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const {once}=require('node:events');
const fs=require('node:fs');
const {chromium}=require('playwright-core');

async function launch(kit){
  const cwd=kit?fs.realpathSync(kit):path.resolve(__dirname,'..');
  const command=kit?'Listen.command':'./Listen.command';
  const child=spawn('/bin/sh',[command,...(kit?[]:['--recordings']),'--no-open'],
    {cwd,stdio:['ignore','pipe','inherit']});
  const done=once(child,'exit');
  const io=createInterface({input:child.stdout});
  const limit=setTimeout(()=>child.kill('SIGTERM'),15000);
  const close=async()=>{
    clearTimeout(limit);
    io.close();
    if(child.exitCode===null&&!child.signalCode)child.kill('SIGINT');
    await done;
  };
  for await (const line of io){
    if(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(line)){
      clearTimeout(limit);
      return {origin:line,close};
    }
  }
  await close();
  throw Error('The recorded room did not open');
}

module.exports=async(browser,kit)=>{
  const {origin,close}=await launch(kit);
  const context=await browser.newContext({viewport:{width:1260,height:900},reducedMotion:'reduce'});
  const page=await context.newPage(),errors=[];
  page.setDefaultTimeout(12000);
  page.on('pageerror',e=>errors.push(e.message));
  page.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
  await page.route('**/*',route=>{
    if(route.request().url().startsWith(origin))return route.continue();
    errors.push(route.request().url().slice(0,100));return route.abort();
  });
  try{
    await page.goto(origin);
    await page.waitForFunction(()=>!!main.data&&!waiting);
    assert.equal(await page.isVisible('#local-cta'),false);
    assert.equal(await page.locator('body').getAttribute('data-local'),null);
    await page.click('#explore-open');
    await page.fill('#explore-query','phone');
    assert(await page.isVisible('#explore-items a[href="taps.html"]'));
    assert(!await page.isVisible('#explore-items a[href="live.html"]'));
    await page.click('#explore-close');
    await page.click('#play');
    await page.waitForFunction(()=>main.playing&&main.time()>.2);
    await page.click('#play');
    const movie=await page.evaluate(async()=>{
      const movie=document.createElement('video');
      movie.muted=true;
      movie.src='listen/cafe.mp4';
      await movie.play();
      const at=movie.duration/2;
      await new Promise((resolve,reject)=>{
        movie.onseeked=resolve;movie.onerror=reject;
        movie.currentTime=at;
      });
      movie.pause();return [movie.videoWidth,Math.abs(movie.currentTime-at)];
    });
    assert.ok(movie[0]>0&&movie[1]<.3);
    await page.goto(origin+'studio.html');
    await page.waitForSelector('#play:enabled');
    await page.click('[data-mix="birds"]');
    await page.click('#bounce');
    await page.waitForSelector('#save[href]');
    const list=await page.evaluate(async()=>{
      const urls=['/direction/FINDINGS.md','/listen/front.wasm','/docs/evidence/field/RESULTS.md'];
      return Promise.all(urls.map(async url=>{
        const got=await fetch(url);
        return got.ok&&(await got.arrayBuffer()).byteLength>0;
      }));
    });
    assert.ok(list.every(Boolean));
    // No live endpoints in the Python-only gallery or its archived copy.
    const calls=[];
    page.on('websocket',ws=>calls.push(ws.url()));
    await page.goto(origin+'kitchen.html');
    await page.waitForSelector('#go:enabled');
    await page.waitForSelector('#readout:visible');
    assert.equal(await page.isVisible('#live'),false);
    await page.click('#hear-mark');
    await page.waitForFunction(()=>+document.getElementById('where').value>2100);
    await page.click('#go');
    await page.click('#personal summary');
    await page.setInputFiles('#clip',require('./table_media.cjs').wav(3));
    await page.waitForSelector('#device:visible');
    assert.equal(await page.isVisible('#restart'),false);
    assert.equal(await page.isVisible('#readout'),false);
    const model=path.resolve(__dirname,'../models/downloads/small/checkpoints/last.pt');
    if(fs.existsSync(model)){
      await page.click('#manual summary');
      await page.setInputFiles('#model',model);
      await page.click('#separate');
      await page.waitForSelector('#readout:visible');
      assert.equal(await page.innerText('#engine'),'In this browser');
    }
    await page.click('#erase');
    await page.getByText('Example reader',{exact:true}).waitFor();
    await page.waitForSelector('#readout:visible');
    await page.goto(origin+'passing.html#opening');
    await page.click('#open-get');
    await page.waitForSelector('#open-play:enabled');
    await page.click('#open-few');
    await page.waitForSelector('#open-ready[data-mask="1"] #open-play:enabled');
    assert.match(await page.innerText('#open-message'),/340 of 1,000/);
    await page.goto(origin+'recordings.html#books');
    await page.waitForSelector('#books-panel:visible');
    await page.locator('#books-list button').first().click();
    await page.waitForSelector('#go:enabled');
    assert.match(await page.innerText('#creator'),/LibriSpeech/);
    await page.goto(origin+'lookup.html');
    await page.click('#show');
    await page.click('#play');
    await page.waitForFunction(()=>+document.getElementById('seek').value>15);
    await page.click('#play');
    await page.goto(origin+'return.html');
    await page.click('#play');
    await page.waitForFunction(()=>+document.getElementById('seek').value>100);
    await page.click('#play');
    await page.goto(origin+'endurance.html');
    await page.waitForSelector('#report:visible');
    assert.deepEqual(calls,[]);
    await page.goto(origin+'listen/words/tempest.html');
    await page.waitForSelector('#sentence:enabled');
    assert.equal(await page.locator('#line button').count(),30);
    assert.deepEqual(errors,[]);
    console.log('PASS '+(kit?'archived':'checkout')+' gallery, speech, video seek, FLAC mixdown, restart, WASM and evidence');
  }finally{
    await context.close();await close();
  }
};
module.exports.launch=launch;
if(require.main===module){
  (async()=>{
    const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
    try{await module.exports(browser,process.argv[2]?.startsWith('http:')?null:process.argv[2])}
    finally{await browser.close()}
  })().catch(e=>{console.error(e);process.exitCode=1});
}
