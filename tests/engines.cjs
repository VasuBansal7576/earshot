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
   await page.click('#explore-open');
   await page.fill('#explore-query','kernel');
   assert(await page.isVisible('#explore-items a[href="trace.html#choose-word"]'));
   await page.click('#explore-close');
   await page.selectOption('#agenda','controls');
   await page.click('#meeting-words summary');
   await page.locator('#meeting-lines button').filter({hasText:'four or five'}).click();
   await page.waitForFunction(()=>document.querySelector('#meeting-go').textContent.includes('Pause'));
   await page.locator('#meeting-versions button').nth(1).click();
   await page.click('#meeting-go');
   await page.click('#repeat summary');
   await page.locator('#meeting-lines button').filter({hasText:'four or five'}).click();
   await page.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Table'));
   await page.click('#rp-play');
   assert.ok(await page.evaluate(()=>silentConnections>2&&!main.playing));
 },
 'offline.html':async page=>{
   for(const key of ['listen','front','alarm','crash']){
     await page.click('[data-mode="'+key+'"]');
     await page.locator('#play:enabled').waitFor();
     await page.click('#play');
     await page.waitForFunction(()=>document.querySelector('#play span').textContent==='Pause');
     await page.click('#play');
     if(key==='crash'){
       await page.click('#heard-none');
       await page.click('#jump');
       assert.match(await page.innerText('#spot-result'),/no change/);
       assert.ok(!await page.isVisible('#your-spot'));
     }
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
   await require('./personal.cjs').runSample(page);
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
   await page.click('[data-take="combined"]');
   await page.fill('#conversation-seek','550');
   assert.match(await page.innerText('#conversation-readout'),/Siren/);
   await page.click('#conversation-play');
   await page.waitForFunction(()=>+document.getElementById('conversation-seek').value>570);
   await page.click('[data-take="speech"]');
   await page.click('#conversation-play');
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'table.html':async page=>{
   await page.locator('#play:enabled').waitFor();
   assert.equal(await page.innerText('#engine'),'QNX recording');
   await page.click('#solo');
   await page.waitForFunction(()=>+document.getElementById('seek').value>15);
   await page.click('[data-seat="0"]');
   await page.click('#guess');
   await page.waitForSelector('#outcome');
   assert.equal(await page.locator('#numbers tr').count(),3);
   assert.match(await page.innerText('#parity'),/browser and QNX/);
   await page.click('#retry');
   assert.equal(await page.getAttribute('[data-seat].target','aria-pressed'),'true');
   await page.click('#play');
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'kitchen.html':async page=>{
   await page.locator('#go:enabled').waitFor();
   await page.locator('#readout:visible').waitFor();
   assert.equal(await page.textContent('#engine'),'QNX recording');
   await page.click('#go');
   await page.waitForFunction(()=>+document.getElementById('where').value>100);
   await page.click('#layers [data-route="1"]');
   await page.click('#layers [data-route="2"]');
   await page.click('#go');
   assert.ok(Number(await page.inputValue('#where'))>100);
   await page.selectOption('#attempt','0');
   await page.locator('#go:enabled').waitFor();
   assert.equal(await page.innerText('#pin'),'No signal');
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'return.html':async page=>{
   await page.locator('#play:enabled').waitFor();
   await page.click('#play');
   await page.waitForFunction(()=>+document.getElementById('seek').value>90);
   await page.locator('#versions button').last().click();
   await page.locator('#attempt button:enabled').last().click();
   await page.locator('#reveal:visible').waitFor();
   assert.ok(await page.evaluate(()=>silentConnections>0));
   await page.click('#play');
 },
 'lookup.html':async page=>{
   await page.click('#show');
   await page.click('#play');
   await page.waitForFunction(()=>+document.getElementById('seek').value>10);
   await page.click('[data-route=front]');
   await page.click('#play');
   assert.ok(Number(await page.inputValue('#seek'))>10);
   await page.click('#matrix summary');
   assert.equal(await page.locator('#table a').count(),120);
   assert.ok(await page.evaluate(()=>silentConnections>=5));
 },
 'endurance.html':async page=>{
   await page.waitForSelector('#report');
   await page.fill('#window','200');
   assert.match(await page.innerText('#period'),/Tail/);
   await page.selectOption('#clock','chrome');
   await page.selectOption('#length','first');
   assert.equal(await page.locator('#bars .bar').count(),4);
   await page.check('#failed');
   assert.ok(await page.locator('#card details:visible').count()>=3);
 },
 'passing.html':async page=>{
   await page.locator('#scene:enabled').waitFor();
   await page.fill('#seek','500');
   await page.click('#play');
   await page.waitForFunction(()=>+document.getElementById('seek').value>510);
   await page.click('[data-scene="without"]');
   await page.click('[data-mode="combined"]');
   await page.click('#play');
   assert.ok(Number(await page.inputValue('#seek'))>510);
   assert.equal(await page.locator('#plot circle').count(),58);
   assert.ok(await page.evaluate(()=>silentConnections>=10));
   await page.click('#open-get');
   await page.locator('#open-play:enabled').waitFor({timeout:20000});
   await page.click('#open-clear');
   await page.locator('#open-ready[data-mask="0"]').waitFor();
   await page.click('#open-reset');
   await page.locator('#open-play:enabled').waitFor();
   await page.click('#open-play');
   await page.waitForFunction(()=>+document.getElementById('open-seek').value>100);
   await page.click('#open-play');
 },
 'session.html':async page=>{
   await page.check('input[value="C"]');
   await page.click('#begin');
   assert.equal(await page.locator('#options button').count(),0);
   await page.click('#play');
   await page.locator('#options button').first().waitFor({timeout:16000});
   assert.equal(await page.locator('#options button').count(),4);
   await page.locator('#options button').last().click();
   assert.match(await page.innerText('#count'),/form c \/ 2 of 24/i);
   await page.click('#end');
   await page.click('#discard');
   assert.ok(await page.isVisible('#welcome'));
   assert.equal(await page.innerText('#question'),'');
 },
 'taps.html':async page=>{
   await page.locator('#spot:visible').waitFor();
   await page.click('#restart');
   await page.waitForFunction(()=>document.querySelector('#snapshot').textContent.includes('tap 11'));
   await page.click('#spot');
   await page.waitForFunction(()=>document.querySelector('#play').textContent==='Pause tap');
   await page.click('#play');
   assert.ok(await page.evaluate(()=>silentConnections>0));
 },
 'recordings.html?clip=378257':async page=>{
   await page.locator('#model-clip:visible').waitFor();
   await page.click('#model-details summary');
   assert.equal(await page.locator('#model-criteria li').count(),5);
   await page.click('#go');
   await page.waitForFunction(()=>+document.getElementById('point').value>.06);
   await page.click('[data-route="1"]');
   await page.click('#go');
   assert.equal(await page.getAttribute('[data-route="1"]','aria-pressed'),'true');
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
  const names=process.env.EARSHOT_ENGINE_VIEWS?.split(',')||Object.keys(checks);
  assert.ok(names.length&&names.every(view=>Object.hasOwn(checks,view))&&new Set(names).size===names.length);
  for(const engine of [webkit,firefox]){
    const browser=await engine.launch({headless:true});
    try{
      for(const view of names){
        const exercise=checks[view];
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
  assert.equal(log.length,2*names.length);
  assert.equal(log.filter(r=>r.errors.length).length,0);
  console.log('PASS',log.length,'muted WebKit and Firefox checks at three desktop window widths.');
})().catch(e=>{console.error(e);process.exitCode=1});
