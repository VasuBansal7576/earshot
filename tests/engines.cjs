/* Repeat central listening flows in two more desktop browser engines.
 * Silence only the last Web Audio connection. Do not fake time, decoding,
 * signal data, gains within the app, render calculations or a microphone. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {webkit,firefox}=require('playwright-core');

function silence(){
  const native=AudioNode.prototype.connect;
  const outputs=new WeakMap();
  AudioNode.prototype.connect=function(destination,...ports){
    if(destination===this.context.destination && this.context instanceof AudioContext){
      const ctx=this.context;
      if(!outputs.has(ctx)){
        const blocked=ctx.createGain();
        blocked.gain.value=0;
        native.call(blocked,destination);
        outputs.set(ctx,blocked);
      }
      native.call(this,outputs.get(ctx),...ports);
      ++window.silentConnections;
      return destination;
    }
    return native.call(this,destination,...ports);
  };
  const play=HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play=function(){
    this.muted=true;
    return play.call(this);
  };
  window.silentConnections=0;
}

async function sizes(page){
  for(const width of [360,768,1100]){
    await page.setViewportSize({width,height:860});
    const [full,inner]=await page.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
    assert.ok(full<=inner+1,full+' > '+inner);
  }
}

const checks={
 'index.html':async page=>{
   await page.waitForFunction(()=>main.data?.length===2);
   assert.equal(await page.inputValue('#scene'),'14');
   await page.click('#play');
   await page.waitForFunction(()=>main.playing&&main.time()>.15);
   await page.locator('#modes button').nth(1).click();
   assert.ok(await page.evaluate(()=>main.playing&&main.time()>.1));
   await page.click('#play');
   await page.selectOption('#agenda','controls');
   await page.click('#meeting-words summary');
   await page.locator('#meeting-lines button').filter({hasText:'four or five'}).click();
   await page.waitForFunction(()=>document.querySelector('#meeting-go').textContent.includes('Pause'));
   await page.locator('#meeting-versions button').nth(1).click();
   await page.click('#meeting-go');
   assert.ok(await page.evaluate(()=>silentConnections>2&&!main.playing));
 },
 'offline.html':async page=>{
   for(const key of ['listen','front','alarm','crash']){
     await page.click('[data-mode="'+key+'"]');
     await page.locator('#play:enabled').waitFor();
     await page.click('#play');
     await page.waitForFunction(()=>document.querySelector('#play span').textContent==='Pause');
     await page.click('#play');
   }
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'studio.html':async page=>{
   await page.locator('#play:enabled').waitFor();
   await page.click('[data-mix="birds"]');
   await page.click('#bounce');await page.locator('#save[href]').waitFor();
   const stats=await page.evaluate(async()=>{
     const buf=await (await fetch(document.getElementById('save').href)).arrayBuffer();
     const pcm=new Float32Array(buf,44);
     return {n:pcm.length,peak:pcm.reduce((a,v)=>Math.max(a,Math.abs(v)),0)};
   });
   assert.ok(stats.n>=190000&&stats.peak>0&&stats.peak<.50119);
 },
 'focus.html#across':async page=>{
   await page.locator('#separate:enabled').waitFor();
   assert.ok(await page.isChecked('#centered'));
   await page.click('#separate');
   await page.waitForFunction(()=>!document.getElementById('save').hidden||!document.getElementById('issue').hidden,null,{timeout:60000});
   assert.ok(!await page.isVisible('#issue'),await page.textContent('#issue'));
   assert.match(await page.textContent('#proof-details'),/Direction and speech/);
   await page.click('#play');
   await page.waitForFunction(()=>+document.getElementById('scrub').value>10);
   await page.click('#play');
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'front.html':async page=>{
   await page.locator('#play:enabled').waitFor();
   assert.equal(await page.locator('.cells button').count(),180);
   await page.click('#play');
   await page.waitForFunction(()=>+document.getElementById('position').value>20);
   await page.click('[data-path=front]');
   await page.click('#play');
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'compare.html#presets':async page=>{
   await page.locator('#presets').waitFor();
   await page.locator('#listen-set:enabled').waitFor();
   assert.ok(!await page.isVisible('#test'));
   await page.click('#listen-set');
   await page.waitForFunction(()=>Number(document.querySelector('#audition-seek').value)>30);
   assert.ok(await page.evaluate(()=>silentConnections>=6));
   await page.click('#listen-set');
 }
};
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const log=[];
  for(const engine of [webkit,firefox]){
    const browser=await engine.launch({headless:true});
    try{
      for(const [view,exercise] of Object.entries(checks)){
        const page=await browser.newPage({viewport:{width:1024,height:860},reducedMotion:'reduce'});
        page.setDefaultTimeout(10000);
        const errors=[],name=engine.name()+'-'+view.split('.')[0];
        page.on('pageerror',e=>errors.push(e.message));
        page.on('request',r=>{
          if(r.method()!=='GET'||r.url().startsWith('http')&&!r.url().startsWith(origin))errors.push(r.url());
        });
        await page.addInitScript(silence);
        await page.route('**/status',r=>r.fulfill({json:{available:false}}));
        const started=Date.now();
        try{
          await page.goto(origin+view);
          assert.equal(await page.evaluate(()=>window.silentConnections),0);
          await exercise(page);
          await sizes(page);
        }catch(e){
          errors.push(e.message);
          const status=await page.locator('#message,#issue,#alert,#error,#status').allTextContents();
          if(status.length)errors.push(status.join(' ').slice(0,220));
          await page.screenshot({path:path.join(folder,name+'-failure.png')}).catch(()=>{});
        }
        console.log(errors.length?'FAIL':'PASS',name,errors);
        log.push({engine:engine.name(),version:browser.version(),view,ms:Date.now()-started,errors});
        fs.writeFileSync(path.join(folder,'engines.json'),JSON.stringify(log,null,2)+'\n');
        await page.close();
      }
    }finally{await browser.close()}
  }
  assert.equal(log.length,12);assert.equal(log.filter(r=>r.errors.length).length,0);
  console.log('PASS 12 muted WebKit and Firefox checks at three desktop window widths.');
})().catch(e=>{console.error(e);process.exitCode=1});
