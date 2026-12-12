/* Local files, an oscillator in place of a microphone, and three views per table.
 * The optional real guest path requires a separate --guest argument.
 */
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');

const {microphone,wav}=require('./table_media.cjs');

(async()=>{
  const [origin,folder,arg]=process.argv.slice(2);
  const guest=arg==='--guest';
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--use-fake-device-for-media-stream']});
  try{
    const page=await browser.newPage({viewport:{width:1350,height:920},reducedMotion:'reduce'});
    page.setDefaultTimeout(13500);
    const errors=[],requests=[],posts=[],mics=()=>page.evaluate(()=>recTest.requests.length);
    let permission=false,flaw=null;
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>requests.push(r.url()));
    await page.route('**/*',async route=>{
      const r=route.request(),url=r.url();
      if(!url.startsWith(origin)||url.includes('personal-test')){
        errors.push(url);return route.abort();
      }
      if(r.method()!=='GET'){
        if(!permission||url!==origin+'table'||r.method()!=='POST'){errors.push('Unexpected transmission '+url);return route.abort()}
        permission=false;
        const audio=r.postDataBuffer();
        assert.equal(r.headers()['content-type'],'application/octet-stream');
        assert.equal(audio.length%2304,0);
        const a=new Float32Array(audio.buffer,audio.byteOffset,audio.length/4);
        let peak=0;
        for(const v of a)peak=Math.max(peak,Math.abs(v));
        assert(Math.abs(peak-.44)<.00001);
        posts.push(audio.length/2304*3);
        if(!guest)return route.fulfill({status:409});
      }
      if(flaw&&url.endsWith('.delta')){
        const actual=await route.fetch();
        const x=await actual.body();x[6]^=1;flaw=null;
        return route.fulfill({response:actual,body:x});
      }
      return route.continue();
    });
    await page.addInitScript(microphone);
    const shot=name=>page.screenshot({path:path.join(folder,'table-'+name+'.png'),animations:'disabled',fullPage:true});
    const engine=name=>page.waitForFunction(t=>document.getElementById('engine').textContent===t,name);
    const ready=async name=>{
      await page.locator('#play:enabled').waitFor();
      assert.equal(await page.innerText('#engine'),name);
    };
    const active=()=>page.waitForFunction(()=>document.getElementById('play').textContent==='Pause'&&+document.getElementById('seek').value>8);
    const click=s=>page.click(s);
    const paused=()=>page.waitForFunction(()=>document.getElementById('play').textContent==='Play table');
    const key=()=>page.locator('[data-seat].target').getAttribute('data-seat');
    const guess=async()=>{
      await click('#play');await active();
      await click('[data-seat="2"]');
      await click('#guess');
      await page.waitForSelector('#answer');
      await click('#play');await paused();
      assert.equal(await page.locator('#numbers tr').count(),3);
      assert.equal(await page.locator('#numbers td').count(),9);
      assert.equal(await page.locator('#numbers tr.target').count(),1);
      assert.ok(!/NaN|Infinity/.test(await page.innerText('#numbers')));
      assert.match(await page.innerText('#answer'),(await key())==='2'?/You found/:/It was/);
    };
    const check=async blocks=>{
      const count=posts.length;
      assert(!await page.isDisabled('#run'));
      permission=true;
      await click('#run');
      await page.waitForFunction(()=>/blocks checked|disconnect any paired/.test(document.getElementById('receipt').textContent),null,{timeout:65000});
      assert.equal(posts.length,count+1);
      assert.equal(posts.at(-1),blocks);
      if(guest){
        await ready('Local QNX');
        assert.match(await page.innerText('#receipt'),new RegExp(blocks.toLocaleString('en-US')+' blocks checked'));
        assert.match(await page.innerText('#parity'),/uses the QNX estimate/);
        assert(await page.isDisabled('#run'));
      }else{
        assert.match(await page.innerText('#receipt'),/paired phone/);
        assert(!await page.isDisabled('#run'));
      }
    };
    await page.goto(origin+'table.html');
    await ready('QNX recording');
    assert.equal(await mics(),0);
    assert.equal(posts.length,0);
    assert(!await page.isVisible('#outcome'));
    assert(await page.isDisabled('#guess'));
    await shot('page');
    await click('#solo');
    await page.waitForFunction(()=>+document.getElementById('seek').value>30);
    assert(await page.isDisabled('#guess'));
    assert(await page.locator('#solo').evaluate(el=>{const s=getComputedStyle(el);return s.color!==s.backgroundColor}));
    await click('[data-seat="0"]');
    await page.keyboard.press('ArrowRight');
    assert.equal(await page.getAttribute('[data-seat="1"]','aria-pressed'),'true');
    await page.keyboard.press('End');
    assert.equal(await page.getAttribute('[data-seat="2"]','aria-pressed'),'true');
    await page.keyboard.press('Home');
    assert.equal(await page.getAttribute('[data-seat="0"]','aria-pressed'),'true');
    await active();
    await page.fill('#seek','355');
    for(const b of ['[data-mix="0"]','[data-seat="1"]','[data-seat="2"]']){
      await click(b);
      assert.equal(await page.getAttribute(b,'aria-pressed'),'true');
    }
    const where=Number(await page.inputValue('#seek'));
    assert(where>=355&&where<930);
    await click('#play');await paused();
    await click('#again');
    assert.equal(await page.inputValue('#seek'),'0');
    await guess();
    const seat=await key(),scores=await page.innerText('#numbers');
    await click('#retry');await active();
    assert.equal(await page.getAttribute('[data-seat].target','aria-pressed'),'true');
    await click('#play');await paused();
    for(const value of ['-6','6','0']){
      await page.selectOption('#level',value);
      await ready('QNX recording');
      assert.equal(await key(),seat);
      assert.equal(scores===await page.innerText('#numbers'),value==='0');
    }
    await shot('answer');
    assert(!await page.isVisible('#agree-row'));
    assert.equal(posts.length,0);
    await check(3000);
    await click('#shuffle');
    await ready('QNX recording');
    assert(!await page.isVisible('#outcome'));
    assert(await page.isDisabled('#guess'));
    await guess();
    assert.notEqual(await key(),seat);
    const widths=[320,349,360,366,375,390,420,440,475,476,551,675,768,820,840,841,890,990,991,1041,1180,1440];
    for(const width of widths){
      await page.setViewportSize({width,height:780});
      const check=await page.evaluate(()=>{
        const buttons=Array.from(document.querySelectorAll('[data-seat]'),e=>e.getBoundingClientRect());
        return document.documentElement.scrollWidth<=innerWidth+1&&
          buttons[0].right<=buttons[1].left+1&&buttons[1].right<=buttons[2].left+1&&
          [...document.querySelectorAll('button,table,select')].every(b=>!b.clientWidth||b.scrollWidth<=b.clientWidth+1);
      });
      assert(check,'Clipped or overlapping controls at '+width+' pixels');
      if([320,390,841].includes(width))await shot(String(width));
    }

    // A corrupt recording must fail closed and allow a fresh choice.
    flaw=true;
    await click('#shuffle');
    await engine('Unavailable');
    assert(await page.isDisabled('#play'));
    await click('#shuffle');
    await ready('QNX recording');
    await page.setViewportSize({width:390,height:830});
    await click('#personal summary');
    assert(await page.isDisabled('#record'));
    await page.setInputFiles('#clip',wav(1.99));
    await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('at least 2 seconds'));
    assert.equal(await mics(),0);
    await page.setInputFiles('#clip',wav(2.5,true));
    await engine('Unavailable');
    assert.match(await page.innerText('#notice'),/Too quiet/);
    await click('#erase');
    await ready('QNX recording');
    await click('#personal summary');
    const count=requests.length;
    await page.setInputFiles('#clip',wav(2.4));
    await ready('In this tab');
    assert.equal(await page.innerText('#voice-name'),'Your clip');
    await guess();
    assert(!requests.slice(count).some(url=>url.endsWith('/0.pcm')||url.endsWith('.delta')));
    assert.equal(posts.length,1);
    assert(await page.isDisabled('#run'));
    await page.check('#agree');
    await check(1200);
    assert.equal(posts.length,2);
    await page.selectOption('#level','-6');
    await ready('In this tab');
    assert(!await page.isChecked('#agree'));
    assert(await page.isDisabled('#run'));
    await click('#erase');
    await ready('QNX recording');
    assert(!await page.isVisible('#outcome'));
    assert.equal(await page.locator('#numbers tr').count(),0);
    assert.equal(await page.inputValue('#clip'),'');
    assert.equal(await page.inputValue('#level'),'0');
    await click('#personal summary');
    await page.setInputFiles('#clip',wav(7));
    await ready('In this tab');
    assert.match(await page.innerText('#time'),/6\.0 s/);
    await click('#erase');
    await ready('QNX recording');
    await click('#personal summary');
    assert.equal(await mics(),0);
    const start=async mode=>{
      await page.evaluate(m=>recTest.mode=m,mode);
      await page.check('#consent');
      await click('#record');
    };
    await start('denied');
    await page.waitForFunction(()=>document.getElementById('rec-state').textContent.includes('declined'));
    assert.equal(await mics(),1);
    assert(!await page.isChecked('#consent'));
    await start('wait');
    await page.waitForFunction(()=>!!recTest.reply);
    await click('#discard');
    await page.evaluate(()=>recTest.reply());
    const closed=()=>page.waitForFunction(()=>recTest.tracks.every(track=>track.readyState==='ended'));
    await closed();
    await start('ok');
    await page.waitForSelector('#record.active');
    await click('#personal summary');
    await closed();
    assert(!await page.isChecked('#consent'));
    await click('#personal summary');
    await start('ok');
    await page.waitForSelector('#record.active:enabled');
    await shot('recording');
    await click('#record');
    await closed();
    await ready('In this tab');
    await guess();
    assert.equal(posts.length,2);
    assert(!await page.isChecked('#agree'));
    await click('#erase');
    await ready('QNX recording');
    await click('#personal summary');
    await start('ok');
    await page.waitForSelector('#record.active');
    await closed();
    await ready('In this tab');
    assert.match(await page.innerText('#time'),/6\.0 s/);
    assert.equal(await mics(),5);
    await click('#erase');
    await ready('QNX recording');
    assert.equal(posts.length,2);
    assert(await page.evaluate(()=>recTest.requests.every(r=>!r.video&&r.audio.channelCount===1)));
    await page.evaluate(()=>Promise.all(recTest.signals.map(s=>s.close())));
    if(!guest){
      // Reconstruct all 54 public estimates in the actual browser worker.
      // Each case must verify input, Wasm output, QNX output and the scores.
      const count=await page.evaluate(async()=>{
        let played=0;
        const worker=new Worker('listen/table-worker.js');
        try{
          for(const order of EarshotTable.orders)for(const db of [-6,0,6]){
            const data=await new Promise((resolve,reject)=>{
              const timeout=setTimeout(()=>reject(Error('Stalled worker')),20000);
              worker.onerror=e=>{clearTimeout(timeout);reject(Error(e.message))};
              worker.onmessage=e=>{clearTimeout(timeout);resolve(e.data)};
              worker.postMessage({order,db});
            });
            if(data.error)throw Error(data.error+' '+order+' '+db);
            if(!(data.parity?.peak<.0001&&data.tracks.length===7&&data.scores.length===3))
              throw Error('Invalid replay '+order+' '+db);
            for(const samples of data.tracks){
              let energy=0;
              for(const v of samples){
                if(!(Math.abs(v)<.49))throw Error('Invalid peak');
                energy+=v*v;
              }
              if(Math.abs(Math.sqrt(energy/samples.length)-data.level)>1e-7||samples.length!==191872)
                throw Error('Mismatched playback');
            }
            played+=3;
          }
        }finally{worker.terminate()}
        return played;
      });
      assert.equal(count,54);
      assert.equal(posts.length,2);
      console.log('Reconstructed and level-checked all',count,'recorded views in the worker.');
    }
    assert.deepEqual(errors,[]);
    console.log('PASS table at',widths.length,'widths. Examples, shuffled seats, levels, playback, corrupt file, clip and memory reset. Synthetic audio denial, late consent, cancellation, finish and automatic stop. Two explicit checks',guest?'on local QNX.':'with a simulated busy guest.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
