/* Exercise the local desktop and narrow layouts with muted Chrome.
 * The microphone only ever receives the bundled kitchen fixture. */
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');

(async () => {
  const [origin,folder,mode] = process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const fake = path.resolve(folder, 'fake-mic.wav');
  assert.ok(fs.existsSync(fake));
  const browser = await chromium.launch({channel:'chrome', headless:true, args:[
    '--mute-audio', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
    '--use-file-for-fake-audio-capture='+fake
  ]});
  const problems = [];
  try {
    const p = await browser.newPage({viewport:{width:1440,height:950}, reducedMotion:'reduce'});
    p.setDefaultTimeout(7000);
    p.on('pageerror',e=>problems.push(e.message));
    p.on('console',m=>{if(m.type()==='error')problems.push(m.text())});
    p.on('request',req=>{if(req.url().startsWith('http')&&!req.url().startsWith(origin)) problems.push('External request')});
    const text = id => p.locator('#'+id).innerText();
    const count = n => p.waitForFunction(n=>Number(document.getElementById('count').textContent.replaceAll(',',''))>=n,n);
    const shot = async name => p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    const size = async (w, h) => {
      await p.setViewportSize({width:w,height:h});
      const width = await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(width<=w+1,width+' wider than '+w);
    };
    const ready = async () => p.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    await p.goto(origin+'live.html');
    try {
      await ready();
      assert.equal(await p.locator('#bank .track').count(),20);
      await shot('live-start');
      for(const w of [320,360,390,550,720,840,860,1024,1280]) {
        await size(w,820);
        if(w===390) await shot('live-mobile');
      }
      await size(1440,950);
      await p.selectOption('#source','microphone');
      assert.ok(await p.isDisabled('#start'));
      assert.ok(!await p.isChecked('#remember'));
      await p.selectOption('#source','recording');
      assert.ok(await p.isDisabled('#start'));
      await p.selectOption('#source','talk_with_friend');
      assert.deepEqual(problems,[]);
      console.log('PASS 9 viewport sizes, private local session, no automatic mic access');
      if (mode === '--layout') return;
      await p.click('#reset');
      await p.click('#start');
      await count(100);
      await p.click('[data-preset="nature"]');
      await p.waitForFunction(()=>document.getElementById('track2').value==='4');
      assert.ok(await p.isVisible('#bank'));
      await p.locator('#track2').focus();
      await p.keyboard.press('ArrowRight');
      await p.waitForTimeout(460);
      assert.equal(await p.inputValue('#track2'),'5');
      await p.click('#multi');
      await p.click('[data-preset="cafe"]');
      await p.evaluate(()=>scrollTo(0,0));
      await count(370);
      await shot('live-active');
      await p.click('[data-test="hang_ai"]');
      await p.waitForFunction(()=>document.getElementById('event').textContent.includes('resumed'));
      console.log(await text('event'));
      await p.click('[data-test="kill_ai"]');
      await p.waitForFunction(()=>document.getElementById('event').textContent.includes('Confirmed restart'));
      console.log(await text('event'));
      await count(1375);
      console.log('playback underruns',await text('shorts'),'peak',await text('peak'));
      await p.click('#rewind');
      assert.match(await text('receipt-title'),/8.0/);
      await p.click('#listen-in');
      await p.waitForFunction(()=>document.getElementById('replay').currentTime>.18);
      await p.click('#listen-out');
      const wave = await p.evaluate(async()=>{
        const get = id => fetch(document.getElementById(id).href).then(r=>r.arrayBuffer());
        const [a,b]=await Promise.all([get('save-in'),get('save-out')]);
        const left=new Float32Array(a,44),right=new Float32Array(b,44);
        return [left.length,right.length,left.some((v,i)=>v!==right[i]),right.every(x=>Number.isFinite(x)&&Math.abs(x)<.501188)];
      });
      assert.deepEqual(wave,[1333*192,1333*192,true,true]);
      await p.click('#forget');
      assert.ok(!await p.isVisible('#replay'));
      console.log('PASS live fallback, acknowledged faults, 1333-block input and output replay, erase');
      for(const name of ['readers','meeting_brief','meeting_finance','meeting_controls','recording','microphone']) {
        await ready();
        await p.selectOption('#source',name);
        if(name==='recording') await p.setInputFiles('#file',fake);
        if(name==='microphone') await p.check('#headphones');
        await p.click('#start');
        await count(120);
        if(name==='readers'){
          await p.click('[data-speaker="b"]'); await p.click('[data-speaker="auto"]');
          await p.waitForFunction(()=>document.getElementById('lane').textContent==='Voice focus');
        } else if(name.startsWith('meeting_')){
          assert.ok(await p.isEnabled('#trials'));
        } else assert.ok(await p.isDisabled('#trials'));
        if(name==='microphone'){
          assert.ok(await p.isDisabled('#rewind'));
          await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))});
          await p.waitForFunction(()=>document.getElementById('hint').textContent.includes('tab was hidden'));
          await p.evaluate(()=>delete document.hidden);
          assert.ok(!await p.isChecked('#headphones'));
        } else await p.click('#start');
        console.log('PASS',name,await text('hint'));
      }
      await p.locator('#delay summary').click();
      for(const [id,filename] of [['speaker','speaker'],['bud','earbud']]) {
        await p.setInputFiles('#'+id+'-file',path.join(folder,filename+'.wav'));
      }
      await p.click('#measure');
      await p.waitForFunction(()=>document.getElementById('delay-result').textContent.includes('Route difference'));
      assert.match(await text('delay-result'),/\+191\.0 ms/);
      console.log('PASS synthetic click pair analysis. No physical measurement.');
      assert.deepEqual(problems,[]);
    } catch(error) {
      console.error(await text('connection'), await text('hint'), await text('event'), await text('count'), problems);
      await shot('live-error');
      throw error;
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
