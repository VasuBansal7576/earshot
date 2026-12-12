/* Exercise the local desktop and narrow layouts with muted Chrome.
 * Supply a real, clocked MediaStream at the permission boundary, sourced
 * from the bundled kitchen recording. No OS input permission is needed. */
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
      assert.equal(await p.isChecked('#reserve'),false);
      assert.equal(await p.isChecked('#adaptive'),true);
      await p.check('#reserve');
      assert.ok(await p.isVisible('#reserve-note'));
      assert.equal(await p.inputValue('#reserve-ms'),'480');
      for(const length of ['120','720','480']){
        await p.selectOption('#reserve-ms',length);
        assert((await p.innerText('#reserve-note')).includes(length+' ms'));
      }
      await p.uncheck('#adaptive');
      assert.ok(!await p.isVisible('#reserve-control'));
      assert.ok(!await p.isChecked('#reserve'));
      await p.check('#adaptive');
      await p.check('#reserve');
      await p.selectOption('#source','microphone');
      assert.ok(await p.isDisabled('#reserve'));
      assert.ok(!await p.isVisible('#reserve-control'));
      assert.ok(!await p.isChecked('#reserve'));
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
      assert.ok(await p.isDisabled('#reserve'));
      assert.equal(await p.getAttribute('#ab-qnx','aria-pressed'),'true');
      await p.click('#ab-room');
      assert.match(await text('ab-note'),/half amplitude/);
      await p.click('#ab-qnx');
      await p.waitForFunction(()=>document.getElementById('startup').textContent.endsWith(' ms'));
      assert.ok(parseFloat(await text('startup'))<200);
      await p.click('[data-preset="nature"]');
      await p.waitForFunction(()=>document.getElementById('track2').value==='4');
      assert.ok(await p.isVisible('#bank'));
      await p.check('#show-effect');
      await p.waitForSelector('#effect-2');
      assert.equal(await p.locator('#bank small:visible').count(),20);
      assert.match(await text('effect-2'),/−6 → .+dB +\/ +\+6 → .+dB/);
      assert.equal(await p.locator('#track2').getAttribute('aria-describedby'),'effect-2');
      await p.uncheck('#show-effect');
      assert.equal(await p.locator('#bank small:visible').count(),0);
      assert.equal(await p.locator('#track2').getAttribute('aria-describedby'),null);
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
      assert.equal(await p.isVisible('#ab'),false);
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
      await p.click('#repeat summary');
      await p.waitForFunction(()=>document.querySelector('#replay').paused);
      await p.selectOption('#rp-length','4');
      await p.locator('#rp-at').press('End');
      assert.equal(await text('rp-span'),'4.00 s – 8.00 s');
      await p.click('#rp-play');
      await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Room'));
      await shot('live-repeat');
      await p.click('#listen-in');
      assert.equal(await text('rp-play'),'Play both');
      await p.click('#rp-twice');
      await p.click('#forget');
      assert.equal(await p.locator('#rp-signal').evaluate(c=>c.width),0);
      assert.equal(await text('rp-span'),'');
      assert.ok(!await p.isVisible('#replay'));
      console.log('PASS live fallback, acknowledged faults, 1333-block input and output replay, erase');
      await ready();
      await p.selectOption('#source','front_near');
      assert.ok(await p.isChecked('#forward'));
      await p.click('#start');
      await count(150);
      assert.ok(await p.isDisabled('#multi') && await p.isDisabled('#forward'));
      await p.waitForFunction(()=>document.getElementById('lane').textContent==='Face forward');
      await shot('live-forward');
      await p.click('#start');
      await ready();
      await p.check('#combined');
      await p.click('#start');
      await p.waitForFunction(()=>document.getElementById('lane').textContent==='Speech in front',null,{timeout:30000});
      assert.ok(await p.isDisabled('#combined'));
      await count(150);
      await shot('live-combined');
      await p.click('#start');
      await ready();
      await p.selectOption('#source','recording');
      assert.ok(!await p.isChecked('#combined'));
      await p.setInputFiles('#file',path.join(folder,'speaker.wav'));
      await p.check('#forward');
      await p.click('#start');
      await p.waitForFunction(()=>document.getElementById('hint').textContent.includes('stereo channels'));
      await ready();
      assert.ok(await p.isEnabled('#forward'));
      console.log('PASS QNX spatial selection and recovery from a mono file');
      await p.selectOption('#source','microphone');
      assert.ok(!await p.isVisible('#combined')&&await p.isDisabled('#combined'));
      await p.evaluate(async base64=>{
        const ctx=new AudioContext({sampleRate:16000});
        const bytes=Uint8Array.from(atob(base64),v=>v.charCodeAt(0));
        const buffer=await ctx.decodeAudioData(bytes.buffer);
        window.micTest={ctx,buffer,tracks:[],mode:'denied'};
        navigator.mediaDevices.getUserMedia=async constraints=>{
          const t=window.micTest;
          t.requested=constraints;
          if(t.mode==='denied')throw new DOMException('Permission denied','NotAllowedError');
          if(t.mode==='delayed')await new Promise(resolve=>{t.release=resolve});
          await ctx.resume();
          const input=ctx.createBufferSource(),dest=ctx.createMediaStreamDestination();
          input.buffer=buffer;input.loop=true;
          input.connect(dest);input.start();
          t.tracks.push(dest.stream.getAudioTracks()[0]);
          return dest.stream;
        };
      },fs.readFileSync(fake).toString('base64'));
      await p.check('#headphones');
      await p.click('#start');
      await p.waitForFunction(()=>document.getElementById('hint').textContent.includes('No microphone permission'));
      assert.ok(await p.isDisabled('#start'));
      await p.evaluate(()=>window.micTest.mode='delayed');
      await p.check('#headphones');
      await p.click('#start');
      await p.waitForFunction(()=>!!window.micTest.release);
      await p.click('#start');
      await p.evaluate(()=>window.micTest.release());
      await p.waitForFunction(()=>window.micTest.tracks[0]?.readyState==='ended');
      assert.ok(!await p.isChecked('#headphones'));
      assert.equal(await text('count'),'0');
      await p.evaluate(()=>window.micTest.mode='granted');
      console.log('PASS denied and cancelled permission. A late MediaStream was stopped.');
      for(const name of ['readers','meeting_brief','meeting_finance','meeting_controls','recording','microphone']) {
        await ready();
        await p.selectOption('#source',name);
        if(name==='recording') await p.setInputFiles('#file',fake);
        const ahead={meeting_brief:480,meeting_finance:720,meeting_controls:120}[name];
        if(ahead){
          await p.check('#reserve');
          await p.selectOption('#reserve-ms',String(ahead));
        }
        if(name==='microphone') await p.check('#headphones');
        await p.click('#start');
        await count(120);
        if(ahead){
          await p.waitForFunction(()=>document.getElementById('startup').textContent.endsWith(' ms'));
          const startup=parseFloat(await text('startup'));
          assert.ok(startup>=ahead*.6&&startup<=ahead+500, startup);
          assert.ok(parseFloat(await text('queue'))>ahead*.45);
          assert.ok(await p.isDisabled('#reserve'));
          assert.ok(await p.isDisabled('#reserve-ms'));
          console.log('PASS recording buffer started after',startup,'ms');
        }
        if(name==='readers'){
          await p.click('[data-speaker="b"]'); await p.click('[data-speaker="auto"]');
          await p.waitForFunction(()=>document.getElementById('lane').textContent==='Voice focus');
        }
        assert.equal(await p.isVisible('#ab'),name!=='microphone',name);
        assert.equal(await p.isVisible('#follow-audio'),name!=='microphone',name);
        if(name!=='microphone')assert.equal(await p.getAttribute('#ab-qnx','aria-pressed'),'true');
        const disabled=['recording','microphone'].includes(name);
        if(disabled||name==='readers'||name.startsWith('meeting_')||name.startsWith('front_')){
          assert(await p.isHidden('#inspect'));
          assert(await p.isDisabled('#inspect'));
        }
        assert.equal(await p.locator('#trials').evaluate(x=>x.disabled),disabled,name);
        assert.deepEqual(await p.locator('#trials button').evaluateAll(list=>list.map(b=>b.matches(':disabled'))),[disabled,disabled],name);
        for(const button of ['kill_ai','hang_ai'])
          assert.equal(await p.isDisabled('[data-test="'+button+'"]'),disabled,name);
        if(name==='microphone'){
          assert.ok(!await p.isChecked('#reserve'));
          assert.ok(!await p.isVisible('#reserve-control'));
          assert.equal(await text('connection'),'Microphone on');
          assert.match(await text('in-level'),/^-?\d+\.\d dBFS$/i);
          assert.equal(await p.evaluate(()=>micTest.requested.audio.autoGainControl),false);
          assert.ok(await p.isDisabled('#rewind'));
          await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'))});
          await p.waitForFunction(()=>document.getElementById('hint').textContent.includes('tab was hidden'));
          await p.evaluate(()=>delete document.hidden);
          assert.ok(!await p.isChecked('#headphones'));
          assert.deepEqual(await p.evaluate(()=>micTest.tracks.map(t=>t.readyState)),['ended','ended']);
          await p.evaluate(()=>micTest.ctx.close());
          assert.equal(await text('in-level'),'—');
          assert.equal(await text('out-level'),'—');
          assert.ok(!await p.isVisible('#replay'));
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
