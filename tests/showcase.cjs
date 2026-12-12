// Capture the recorded (public) app without mocking or modifying page content.
// The only edits are rectangular crops at the application section boundaries.
'use strict';
const assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
const fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright-core');
const {launch}=require('./gallery.cjs');

(async()=>{
  const folder=path.resolve(process.argv[2]);
  fs.mkdirSync(folder);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  let server;
  try{
    server=await launch();
    const {origin}=server;
    const p=await browser.newPage({viewport:{width:1440,height:1120},reducedMotion:'reduce'});
    const items=[],errors=[];
    p.setDefaultTimeout(9000);
    p.on('pageerror',e=>errors.push(e.message));
    p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
    await p.route('**/*',route=>{
      const r=route.request();
      if(r.url().startsWith(origin)&&r.method()==='GET')return route.continue();
      errors.push(r.url().slice(0,60));return route.abort();
    });
    const open=async(file,ready)=>{
      await p.goto(origin+file);
      await p.waitForSelector(ready);
      await p.evaluate(()=>document.fonts.ready);
      assert.equal(await p.locator('body').getAttribute('data-local'),null);
    };
    const shot=async(file,first,last,alt,pad=0)=>{
      await p.mouse.move(5,5);
      await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      const rect=await p.evaluate(([a,b,edge])=>{
        const position=selector=>document.querySelector(selector).getBoundingClientRect();
        const top=Math.max(0,Math.floor(position(a).top+scrollY-edge));
        const bottom=Math.min(document.documentElement.scrollHeight,Math.ceil(position(b).bottom+scrollY+edge));
        return {x:0,y:top,width:innerWidth,height:bottom-top};
      },[first,last,pad]);
      assert.ok(rect.height>=440&&rect.height<1500&&rect.width===1440,JSON.stringify(rect));
      const data=await p.screenshot({path:path.join(folder,file),animations:'disabled',fullPage:true,clip:rect});
      assert.equal(data.readUInt32BE(16),rect.width);
      assert.equal(data.readUInt32BE(20),rect.height);
      const url=p.url().slice(origin.length);
      assert.ok(!url.includes('127.0.0.1'));
      items.push({file,url,alt,width:rect.width,height:rect.height,
                  sha256:createHash('sha256').update(data).digest('hex')});
      console.log(file,rect.width,rect.height);
    };
    await open('index.html?scene=14','#listen');
    await p.waitForFunction(()=>!!main.data&&!waiting);
    await shot('01-room.png','body','.under',
      'Kitchen 14 asks how soon they can send for him. The player offers Original, Earshot and fitting alone, with simulated moderate hearing loss.',22);
    await open('turn.html','#play:enabled');
    await p.click('#jump');
    await p.click('[data-route="follow"]');
    await p.waitForFunction(()=>document.querySelector('#stage').textContent==='Facing B');
    await shot('02-turn.png','body','#listen',
      'The listener has turned to face reader B. Follow A tries to keep the first voice audible using the start of this recording.');
    await open('listen/words/tempest.html','#sentence:enabled');
    const data=require('../docs/evidence/field/word-choice.json').takes.find(t=>t.chosen==='tempest');
    await p.fill('#stepper',String(data.first));
    assert.match(await p.innerText('#source'),/Backup/i);
    await p.click('#position');
    await shot('03-word.png','body','#totals',
      'Earshot stopped the main speech worker during the word “tempest”. The recording shows the first backup block and reports one late interval.',24);
    await open('trace.html','#run:enabled');
    await p.click('#reset');
    await p.fill('#center','36');
    assert.match(await p.innerText('#probe'),/Backup/);
    await p.click('main .eyebrow');
    await shot('04-kernel.png','main .eyebrow','.instrument',
      'A separate recording shows a worker restart during “sail”. Four virtual CPU lanes line up with the output decisions in QNX.',14);
    await open('faults.html?run=field#stall','#stall-play:enabled');
    await shot('05-delay.png','#stall','#stall',
      'Compare the saved recording with two playback simulations at actual host packet arrival times. Orange marks waiting for more audio.');
    await open('compute.html','#plots .plot');
    await p.click('[data-stop="90"]');
    await shot('06-speed.png','#playground','#playground',
      'Four QNX boots compare the same speech model with two implementations. The line marks a 4.5 millisecond time limit.',18);
    await open('taps.html','#spot:visible');
    await shot('07-phone.png','body','#tour',
      'Follow eleven changes on the controller. Each tap plays part of the same QNX kitchen recording, ending with a real worker restart.',12);
    assert.deepEqual(errors,[]);
    fs.writeFileSync(path.join(folder,'captions.json'),JSON.stringify(items,null,2)+'\n');
  }finally{
    if(server)await server.close();
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
