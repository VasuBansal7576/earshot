/* The personal path uses only an existing permitted reader or an oscillator.
 * A real QNX stream requires the explicit --guest option on the loopback app. */
'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const {createHash}=require('node:crypto');
const {chromium}=require('playwright-core');
const {microphone,wav}=require('./table_media.cjs');
const study=require('../docs/evidence/field/kitchen/summary.json');
const [origin,folder,mode]=process.argv.slice(2);
const guest=mode==='--guest';
const hash=x=>createHash('sha256').update(x).digest('hex');
assert(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(origin));
(async()=>{
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--use-fake-device-for-media-stream']});
  try{
    const p=await browser.newPage({viewport:{width:1390,height:970},reducedMotion:'reduce'});
    const errors=[],sockets=[],commands=[],takes=[];
    p.setDefaultTimeout(18500);
    p.on('pageerror',e=>errors.push(e.message));
    let corrupted=false,armed=false;
    p.on('websocket',ws=>{
      sockets.push(ws.url());
      if(!guest||!armed)errors.push('Unwanted connection');
      const u=new URL(ws.url());assert.equal(u.host,new URL(origin).host);
      if(u.pathname==='/control'){
        ws.on('framesent',({payload})=>commands.push(JSON.parse(payload)));
        return;
      }
      assert.equal(u.pathname+u.search,'/listen?source=recording&take=kitchen');
      const take={audio:[],responses:[]};takes.push(take);
      ws.on('framesent',({payload})=>{
        if(typeof payload==='string')assert.equal(payload,'inspect 1000');
        else take.audio.push(Buffer.from(payload));
      });
      ws.on('framereceived',({payload})=>{if(typeof payload==='string')take.responses.push(JSON.parse(payload))});
    });
    await p.route('**/*',async r=>{
      const url=r.request().url();
      if(!url.startsWith(origin)||r.request().method()!=='GET'||url.includes('personal-test')){
        errors.push('Unexpected request '+url);return r.abort();
      }
      if(corrupted&&url.endsWith('r14-even-400.json')){
        corrupted=false;return r.fulfill({body:'{}',contentType:'application/json'});
      }
      return r.continue();
    });
    await p.addInitScript(microphone);
    const shot=key=>p.screenshot({path:path.join(folder,'kitchen-'+key+'.png'),animations:'disabled',fullPage:true});
    const ready=async()=>{await p.locator('#go:enabled').waitFor();await p.locator('#desk[aria-busy=false]').waitFor()};
    const changed=async()=>p.waitForFunction(()=>document.getElementById('go').textContent.includes('Pause')&&
      +document.getElementById('where').value>100);
    const width=async w=>{
      await p.setViewportSize({width:w,height:875});
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1&&
        Array.from(document.querySelectorAll('button')).every(b=>
          !b.offsetWidth||b.getBoundingClientRect().right<=innerWidth+1)),'clipped '+w);
    };
    const download=async id=>{
      const [d]=await Promise.all([p.waitForEvent('download'),p.click('#'+id)]);
      return fs.readFileSync(await d.path());
    };
    await p.goto(origin+'kitchen.html');await ready();
    await p.locator('#readout').waitFor();
    await shot('initial');
    for(const r of study.trials.filter(r=>r.index===14)){
      await p.selectOption('#level',String(r.voice_db));await ready();
      await p.selectOption('#attempt',String(r.target_ms/6));await ready();
      assert.equal(await p.innerText('#change'),(r.delta>0?'+':'')+r.delta.toFixed(1)+' dB');
      assert.equal(await p.isVisible('#hear-mark'),r.at!==null);
      assert.equal(await p.innerText('#pin'),r.at===null?'No signal':'Signal '+(r.at/1000).toFixed(3)+' s');
      assert((await p.innerText('#counters')).startsWith(r.lanes[2]+' main · '+r.lanes[1]+' backup · '+r.lanes[0]));
      if(r.at!==null)assert.equal(await p.innerText('#headline'),'The worker was replaced.');
    }
    await p.selectOption('#level','0');await ready();
    await p.selectOption('#attempt','400');await ready();
    await p.click('#hear-mark');await changed();
    assert(+await p.inputValue('#where')>1700);
    await p.check('#slow');
    for(const k of [0,2,1,0,1])await p.click('[data-route="'+k+'"]');
    await p.click('#go');await p.uncheck('#slow');
    await p.click('#decision summary');
    const record=await download('save-out');
    assert.equal(hash(record),study.files['r14-even-400.wav']);
    assert.equal(JSON.parse(await download('save-log')).take.blocks,1000);
    await p.click('#decision summary');
    corrupted=true;
    await p.reload();
    await p.locator('#retry:visible').waitFor();
    assert.equal(await p.isVisible('#readout'),false);
    await p.click('#retry');await ready();await p.locator('#readout').waitFor();
    await p.click('#personal summary');
    assert(await p.isDisabled('#record'));
    assert.equal(await p.evaluate(()=>recTest.requests.length),0);
    await p.check('#consent');await p.click('#record');
    await p.waitForFunction(()=>document.getElementById('rec-state').textContent.includes('declined'));
    assert.equal(await p.evaluate(()=>recTest.requests.length),1);
    await p.evaluate(()=>recTest.mode='ok');
    await p.check('#consent');await p.click('#record');
    await p.waitForFunction(()=>document.getElementById('rec-time').value>0);
    await p.click('#discard');
    assert(await p.evaluate(()=>recTest.tracks.every(t=>t.readyState==='ended')));
    await p.setInputFiles('#clip',wav(3,true));
    await p.waitForFunction(()=>document.getElementById('message').textContent.includes('too quiet'));
    await p.setInputFiles('#clip',wav(2.75));
    await p.locator('#device').waitFor();await ready();
    assert.equal(await p.innerText('#who'),'Your recording');
    assert(await p.isDisabled('#restart'));assert(await p.isDisabled('#result-name'));
    assert.equal(await p.isVisible('#readout'),false);
    await p.click('[data-route="2"]');await p.click('#go');await changed();await p.click('#begin');await p.click('#go');
    await p.fill('#where','3650');await p.click('#from-here');
    assert.equal(await p.inputValue('#mark'),'608');
    const sizes=[320,360,375,390,420,480,600,700,810,850,851,910,990,1024,1152,1240,1500];
    for(const w of sizes){await width(w);if(w===390||w===1240)await shot('my-line-'+w)}
    await p.click('#manual summary');
    await p.setInputFiles('#model',{name:'bad.pt',mimeType:'application/octet-stream',buffer:Buffer.alloc(900)});
    await p.click('#separate');await ready();assert.equal(await p.isVisible('#readout'),false);
    await p.setInputFiles('#model',[]);
    await p.click('#separate');await ready();
    assert.equal(await p.textContent('#engine'),'In this browser',await p.innerText('#message'));
    assert.equal(await p.isVisible('#meter'),false);
    await p.click('#decision summary');
    const room=await download('save-in');
    assert.equal(room.length,768044);
    await p.click('#decision summary');
    await p.click('#go');await changed();await p.click('#go');
    assert.deepEqual(sockets,[]);
    if(guest){
      armed=true;
      const run=async id=>{await p.check('#allow');await p.click('#'+id);await ready()};
      await p.check('#allow');await p.click('#restart');
      await p.waitForFunction(()=>document.getElementById('progress').value>=40);
      await p.click('#stop');await ready();
      assert.equal(commands.length,0);assert.equal(await p.isChecked('#allow'),false);
      assert.match(await p.innerText('#message'),/cancelled/);
      await run('steady');
      assert.equal(await p.innerText('#headline'),'No restart requested.',await p.innerText('#message'));
      assert.equal(await p.isDisabled('#restart'),true);
      await run('restart');
      assert.equal(await p.innerText('#headline'),'The worker was replaced.',await p.innerText('#message'));
      assert.equal(await p.isChecked('#allow'),false);
      assert.deepEqual(commands,[{t:'chaos',action:'kill_ai'}]);
      assert.equal(takes.length,3);
      for(const take of takes){assert.equal(take.audio.length,1);assert(take.audio[0].equals(room.subarray(44)))}
      assert.notEqual(takes[2].responses.at(-1).replacement.old,takes[2].responses.at(-1).replacement.new);
      await p.click('#decision summary');
      const log=JSON.parse(await download('save-log'));
      assert.ok(log.verified&&log.target_ms===3648);
      assert.equal(log.take.ticks.filter((r,i,a)=>!i||r[0]!==a[i-1][0]).length,1000);
      console.log('Real return',await p.innerText('#detail'),await p.innerText('#counters'));
      await shot('local');armed=false;
    }
    await p.click('#erase');await ready();await p.locator('#readout').waitFor();
    assert.equal(await p.textContent('#who'),'Example reader');
    assert.equal(await p.inputValue('#clip'),'');assert.equal(await p.inputValue('#model'),'');
    assert.equal(await p.isVisible('#device'),false);
    for(const w of sizes){await width(w);if(w===390)await shot('mobile')}
    assert.deepEqual(errors,[]);
    console.log('PASS all twelve kitchen takes, file checks, waveform, preset levels, probe, denied and stopped mic fixture, local browser model, export and erase at',sizes.length,'widths.',guest?'Three consented guest tests with a public reader, one worker restart.':'No guest used.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
