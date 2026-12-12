/* Switch every matched recording during playback, then re-count every chart. */
'use strict';
const assert=require('node:assert/strict');
const path=require('node:path');
const {chromium}=require('playwright-core');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const page=await browser.newPage({viewport:{width:1400,height:940},reducedMotion:'reduce'});
    page.setDefaultTimeout(12000);
    const errors=[],files=new Set();
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push(r.url());
      if(r.url().endsWith('.flac'))files.add(r.url());
    });
    const seek=page.locator('#seek'),play=page.locator('#play'),menu=page.locator('#scene');
    const position=async()=>Number(await seek.inputValue());
    const ready=()=>page.waitForFunction(()=>!document.getElementById('scene').disabled&&
      !document.getElementById('play').disabled);
    const playing=()=>page.waitForFunction(()=>document.getElementById('play').textContent.includes('Pause')&&
      +document.getElementById('seek').value>5);
    const view=async name=>page.screenshot({path:path.join(folder,'passing-'+name+'.png'),animations:'disabled',fullPage:true});
    await page.goto(origin+'passing.html');await ready();
    const data=await page.evaluate(()=>fetch('listen/passing.json').then(r=>r.json()));
    assert.equal(data.rooms.length,57);
    assert.equal(data.frames,95826);
    const selected=data.rooms.filter(r=>r.why.length);
    assert.equal(await menu.locator('option').count(),selected.length);
    assert.equal(files.size,0);
    await seek.fill('500');
    await page.click('#deck summary');
    await page.click('#pairs summary');
    for(const width of [320,345,360,390,420,485,640,765,840,841,890,941,1030,1180,1400]){
      await page.setViewportSize({width,height:940});
      const result=await page.evaluate(()=>({
        wider:document.documentElement.scrollWidth>innerWidth+1,
        bad:[...document.querySelectorAll('button')].filter(b=>b.scrollWidth>b.clientWidth+1).map(b=>b.textContent)
      }));
      assert.deepEqual(result,{wider:false,bad:[]},'width '+width+' '+JSON.stringify(result));
      if([390,1400].includes(width)){
        await page.click('#pairs summary');await view(width);await page.click('#pairs summary');
      }
    }
    await page.click('#deck summary');await page.click('#pairs summary');
    for(const item of selected){
      await menu.selectOption(String(item.id));assert.equal(await position(),0);
      await play.click();await playing();
      for(const [tag,tracks] of Object.entries(data.clips[item.id].tracks)){
        await page.click('[data-scene="'+tag+'"]');
        for(const [mode,file] of Object.entries(tracks)){
          const before=await position(),pick=page.locator('[data-mode="'+mode+'"]');
          await pick.click();assert.equal(await pick.getAttribute('aria-pressed'),'true');
          assert.equal(await page.getAttribute('#download','href'),file.path);
          const current=await position();
          assert.ok(current>=before&&current-before<130,mode+' seek changed');
          assert.match(await play.innerText(),/Pause/);
          assert.equal(await page.locator('#'+tag+'-strip i').count(),mode==='room'?0:
            data.timing[item.id][tag][mode].filter(([,s])=>s).length);
        }
      }
      await play.click();
      await page.click('#deck summary');
      assert.equal(await page.locator('#values td').count(),10);
      const actual=await page.locator('#values td').evaluateAll(rows=>rows.map(td=>td.firstChild.textContent));
      assert.deepEqual(actual,Object.keys(item.with.scores).flatMap(k=>['with','without'].map(t=>item[t].scores[k].toFixed(3))));
      await page.click('#deck summary');
    }
    assert.equal(files.size,selected.length*10);
    await page.check('#compare');await seek.fill('959');await play.click();
    await page.waitForFunction(()=>document.querySelector('[data-scene="with"]').getAttribute('aria-pressed')==='true');
    await playing();assert.ok(await position()<300);
    await play.click();await page.uncheck('#compare');
    for(const key of ['combined','front']){
      await page.selectOption('#method',key);
      for(const group of ['all','cafe','talk_with_friend']){
        await page.selectOption('#group',group);
        const rows=data.rooms.filter(r=>group==='all'||group===r.recipe);
        assert.equal(await page.locator('#plot circle').count(),rows.length+1);
        assert.equal(await page.locator('#point option').count(),rows.length);
        const counts=['higher','same','lower'].flatMap((_,i)=>['with','without'].map(tag=>String(rows.filter(
          r=>Math.sign(r[tag].scores[key]-r[tag].scores.speech)===1-i).length)));
        assert.deepEqual(await page.locator('#counts b').allTextContents(),counts);
        await page.selectOption('#point',String(rows.at(-1).id));
        assert.match(await page.innerText('#readout'),new RegExp(String(rows.at(-1).id)));
        await page.locator('#plot circle').first().click({force:true});
        await page.click('#pairs summary');
        assert.equal(await page.locator('#table tbody tr').count(),rows.length);
        await page.locator('#table button').last().click();
        assert.equal(await page.inputValue('#point'),String(rows.at(-1).id));
        await page.click('#pairs summary');
      }
    }
    await page.selectOption('#group','all');
    await page.selectOption('#point',String(selected[0].id));await page.click('#hear');
    assert.equal(await menu.inputValue(),String(selected[0].id));
    assert.equal(await page.getAttribute('[data-mode=front]','aria-pressed'),'true');
    assert.equal(await position(),0);
    // Fail a file check, retry, then switch scenes part way through loading.
    const key=data.clips[selected[0].id].tracks.with.speech.path;
    await page.route(origin+key,r=>r.fulfill({status:200,body:'short'}));
    await play.click();await page.getByText(/Could not check all ten/).waitFor();
    await page.unroute(origin+key);
    await play.click();await playing();await play.click();
    await page.reload();await ready();
    let release;
    const hold=new Promise(resolve=>{release=resolve});
    await page.route(origin+key,async r=>{await hold;await r.continue().catch(()=>{})});
    const got=page.waitForRequest(origin+key);
    await play.click();await got;
    await menu.selectOption(String(selected[1].id));release();
    await play.click();await playing();await play.click();
    assert.equal(await menu.inputValue(),String(selected[1].id));
    // Every detector run compares two independently prepared versions with
    // the published trace. Gray code changes one source per UI interaction.
    const evidence=await page.evaluate(()=>fetch('listen/openings.json').then(r=>r.json()));
    const sample=evidence.rooms[0],count=sample.tests.length;
    assert.equal(sample.id,78);assert.equal(count,2**sample.sources.length);
    const opened=async mask=>{
      await page.locator('#open-ready[data-mask="'+mask+'"] #open-play:enabled').waitFor();
      const {spans,checked,message}=await page.evaluate(()=>({
        spans:[...document.querySelectorAll('#open-bars span')].map(b=>
          [Math.round(10*parseFloat(b.style.left)),Math.round(10*parseFloat(b.style.width))]),
        checked:Array.from(document.querySelectorAll('#open-sources input')).reduce((n,b,j)=>n+((+b.checked)<<j),0),
        message:document.getElementById('open-message').textContent
      }));
      assert.equal(checked,mask);
      const bars=[],test=sample.tests[mask];let start=0,total=0;
      for(const [end,code] of test.kept){
        if(code){bars.push([start,end-start]);total+=end-start}
        start=end;
      }
      assert.equal(start,1000);assert.deepEqual(spans,bars);
      assert.ok(message.includes(total?total+' of 1,000':'No opening'),message);
    };
    await page.click('#open-answer summary');
    assert.match(await page.innerText('#open-result'),/All 32 combinations/);
    const bad=origin+sample.assets.mix_binaural.path;
    await page.route(bad,r=>r.fulfill({body:'bad'}));
    await page.click('#open-get');
    await page.getByText(/Could not reproduce this mix/).waitFor();
    assert.equal(await page.isVisible('#open-ready'),false);
    await page.unroute(bad);
    await page.click('#open-get');await opened(count-1);
    await page.click('#open-clear');await opened(0);
    let previous=0;
    const boxes=page.locator('#open-sources input');
    assert.equal(await boxes.count(),sample.sources.length);
    for(let j=1;j<count;j++){
      const m=j^(j>>1),bit=Math.log2(m^previous);
      assert.ok(Number.isInteger(bit));await boxes.nth(bit).click();
      await opened(m);previous=m;
    }
    await page.click('#open-reset');await opened(count-1);
    await boxes.first().focus();
    await page.keyboard.press('Space');await opened(count-2);
    assert.equal(await boxes.first().evaluate(b=>b===document.activeElement),true);
    await page.evaluate(()=>{
      const boxes=Array.from(document.querySelectorAll('#open-sources input'));
      for(let i=0;i<60;i++)boxes[i%boxes.length].click();
      document.getElementById('open-clear').click();
    });
    await opened(0);
    if(sample.smallest.length){await page.click('#open-few');await opened(sample.smallest[0])}
    await play.click();await playing();
    await page.fill('#open-seek','500');await page.click('#open-play');
    await page.waitForFunction(()=>Number(document.getElementById('open-seek').value)>600);
    assert.doesNotMatch(await play.innerText(),/Pause/);
    await page.check('#open-mute');
    assert.ok(+await page.inputValue('#open-seek')>=600);
    await play.click();await playing();
    assert.doesNotMatch(await page.innerText('#open-play'),/Pause/);
    await play.click();await page.click('#open-reset');await opened(count-1);
    for(const width of [320,345,390,490,685,765,840,841,940,1150,1400]){
      await page.setViewportSize({width,height:840});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1&&
        [...document.querySelectorAll('#open-lab button,#open-lab label')].every(
          el=>el.getBoundingClientRect().right<=innerWidth+1)),'clipped controls '+width);
      if(width===390||width===1400)await page.locator('#opening').screenshot({path:path.join(folder,'opening-'+width+'.png')});
    }
    assert.deepEqual(errors,[]);
    console.log('PASS',count,'source combinations in WebAssembly, both reconstructions, hash failure, seek, warning playback and player exclusion.');
    console.log('PASS',files.size,'matched tracks, QNX bars, paired repeats, six charts, 15 widths, cancelled fetch and retry');
  }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
