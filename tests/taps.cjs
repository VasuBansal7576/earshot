// Recorded captures only. No guest traffic, microphone or audible playback.
'use strict';
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
const {pathToFileURL}=require('node:url');

async function standalone(browser,folder,index){
  const file=path.resolve(folder,'Earshot-phone.html');
  execFileSync('world/.venv/bin/python',['web/phone_copy.py',file]);
  const origin=pathToFileURL(file).href;
  const ctx=await browser.newContext({viewport:{width:390,height:850},offline:true,reducedMotion:'reduce'});
  const p=await ctx.newPage(),errors=[];
  p.setDefaultTimeout(12000);
  try{
    p.on('pageerror',err=>errors.push(err.message));
    p.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,110))});
    p.on('request',r=>{
      const url=r.url();
      if(url!==origin&&!/^(data|blob):/.test(url))errors.push(url.slice(0,110));
    });
    await p.goto(origin);
    await p.waitForSelector('#spot:visible');
    assert.equal(await p.locator('#step option').count(),11);
    await p.click('#restart');
    await p.waitForFunction(()=>document.querySelector('#snapshot').textContent.includes('tap 11'));
    await p.click('#spot');
    await p.waitForFunction(()=>document.querySelector('#play').textContent==='Pause tap');
    await p.click('#play');
    await p.click('#notes summary');
    const links=await p.evaluate(async()=>Promise.all([...document.querySelectorAll('.links a')].map(async a=>{
      const data=await (await fetch(a.href)).arrayBuffer();
      const digest=await crypto.subtle.digest('SHA-256',data);
      return [a.download,Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')];
    })));
    assert.deepEqual(links.map(r=>r[0]),['capture.json','trace.jsonl.gz','in.wav','out.wav']);
    for(const [name,sha] of links)assert.equal(sha,index.files[name].sha256);
    await p.click('#credits summary');
    assert.match(await p.innerText('#credits'),/LibriSpeech/);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    assert.deepEqual(errors,[]);
    console.log('PASS offline phone replay and four exact downloads without network access.');
  }finally{await ctx.close()}
}
(async()=>{
  const [base,folder]=process.argv.slice(2);
  const index=require('../site/listen/controller/index.json');
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const p=await browser.newPage({viewport:{width:1380,height:998},reducedMotion:'reduce'});
  p.setDefaultTimeout(9700);
  const errors=[],audio=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('websocket',ws=>errors.push(ws.url()));
  p.on('request',r=>{
    if(r.url().startsWith('blob:'))return;
    if(!r.url().startsWith(base)||r.method()!=='GET')errors.push(r.url());
    if(r.url().endsWith('.wav'))audio.push(r.url());
  });
  const shot=name=>p.screenshot({path:path.join(folder,'taps-'+name+'.png'),animations:'disabled'});
  const text=id=>p.innerText('#'+id);
  const aim=async i=>{
    await p.selectOption('#step',String(i));
    await p.locator('#spot:visible').waitFor();
    const shot=await p.evaluate(async()=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',
      await (await fetch(document.getElementById('phone').src)).arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join(''));
    assert.equal(shot,index.files[index.steps[i].before].sha256);
    const s=await p.locator('#screen').boundingBox(),b=await p.locator('#spot').boundingBox();
    const tap=index.steps[i];
    assert.ok(Math.abs(s.x+s.width*tap.x/390-b.x-b.width/2)<1);
    assert.ok(Math.abs(s.y+s.height*tap.y/844-b.y-b.height/2)<1);
    assert.ok(b.x>=-1&&b.x+b.width<=p.viewportSize().width+1);
    assert.ok(b.width>=40&&b.height>=34);
  };
  const start=()=>p.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause'));
  try{
    await p.goto(base+'taps.html');
    await p.locator('#spot:visible').waitFor();
    assert.equal(await p.locator('#step option').count(),11);
    for(let i=0;i<11;i++)await aim(i);
    assert.deepEqual(audio,[]);
    await p.click('#restart');
    assert.equal(await p.inputValue('#step'),'10');
    await p.click('#prev');assert.match(await text('receipt'),/Armed only/);
    await p.click('#next');assert.match(await text('receipt'),new RegExp(index.restart.replacement));
    await shot('stop');
    const url=base+index.files['out.wav'].path;
    await p.route(url,async route=>{
      const response=await route.fetch();
      const body=await response.body();
      body[3000]^=1;
      await route.fulfill({response,body});
    },{times:1});
    await p.click('#spot');await p.waitForSelector('#error');
    assert.match(await text('error'),/complete recording/);
    await p.click('#spot');await start();
    await p.waitForFunction(at=>+document.querySelector('#seek').value>=at,index.stop);
    await p.waitForFunction(()=>document.getElementById('snapshot').textContent.includes('After tap 11'));
    assert.ok(await p.isHidden('#spot'));
    await p.click('#play');
    const block=+await p.inputValue('#seek');
    assert.ok(block>=index.stop);
    await p.locator('#mix button').first().click();
    await p.click('#play');await start();
    assert.ok(+await p.inputValue('#seek')>=block);
    assert.ok(await p.locator('#next').isDisabled());
    await p.click('#prev');
    assert.equal(await text('play'),'Play this tap');
    await p.click('#run');
    await p.waitForFunction(()=>document.querySelector('#run').textContent==='Pause all');
    await p.fill('#seek',String(index.stop));
    await p.waitForFunction(()=>document.querySelector('#step').value==='10');
    await p.fill('#seek','6480');
    await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('complete'));
    assert.equal(await p.inputValue('#seek'),'6499');
    await p.locator('#mix button').last().click();
    await p.fill('#seek','124');
    await p.locator('#seek').press('ArrowRight');
    assert.equal(await p.inputValue('#seek'),'125');
    await p.click('#play');await start();
    const state=+await p.inputValue('#seek');
    assert.ok(state>=125&&state<320);
    await p.click('#play');
    await p.locator('#volume').fill('2');
    assert.equal(await text('level'),'2%');
    for(const width of [320,360,390,550,768,810,811,895,975,976,1024,1380]){
      await p.setViewportSize({width,height:926});
      for(const i of [10,7,0]){
        await aim(i);
        assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'overflow '+width);
      }
      if([390,1380].includes(width)){
        await p.evaluate(()=>scrollTo(0,0));await shot(width);
      }
    }
    await p.click('#notes summary');
    assert.match(await text('totals'),/6,500/);
    assert.equal(await p.locator('#notes [download]').count(),3);
    assert.equal(createHash('sha256').update(fs.readFileSync('site/'+index.files['out.wav'].path)).digest('hex'),index.files['out.wav'].sha256);
    assert.deepEqual(errors,[]);
    console.log('PASS 11 control actions, actual screenshots, delayed audio load, damaged input, retry, seek, resume, receipt and 12 viewports.');
    await standalone(browser,folder,index);
  }catch(e){await shot('failure');console.error(errors,await text('status'));throw e}
  finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
