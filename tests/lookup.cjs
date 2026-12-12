/* No model inference in the browser. Verify every rendered guess, audio
 * asset and episode against the separate recorded word study. */
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {chromium}=require('playwright-core');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const page=await browser.newPage({viewport:{width:1400,height:996},reducedMotion:'reduce'});
    page.setDefaultTimeout(10000);
    const errors=[],files=new Set();
    let requests=0;
    page.on('request',r=>{
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push(r.url());
      if(r.url().endsWith('lookup.json'))requests++;
      if(r.url().endsWith('.flac'))files.add(r.url());
    });
    page.on('pageerror',e=>errors.push(e.message));
    const ready=()=>page.waitForSelector('#deck');
    const play=page.locator('#play'),seek=page.locator('#seek');
    const view=async name=>page.screenshot({path:path.join(folder,'lookup-'+name+'.png'),animations:'disabled',fullPage:true});
    const playing=()=>page.waitForFunction(()=>document.getElementById('play').textContent.includes('Pause')&&
      +document.getElementById('seek').value>10);
    await page.goto(origin+'lookup.html');
    assert.equal(requests,0);
    assert.equal(files.size,0);
    assert.ok(await page.isHidden('#deck'));
    assert.ok(await page.isHidden('#findings'));
    await page.click('#show');await ready();
    assert.equal(requests,1);
    assert.equal(files.size,0);
    const data=await page.evaluate(()=>fetch('listen/lookup.json').then(r=>r.json()));
    const modes=['room','fit','speech','front','combined'];
    const labels={hit:'Hit',distractor:'Wrong choice',other:'Other text',none:'No words'};
    assert.equal(data.clips.length,24);
    assert.equal(await page.locator('#table a').count(),120);
    assert.equal(await page.locator('#silence p').count(),8);
    const firstGuess=data.clips.flatMap((row,i)=>modes.flatMap(k=>row.tracks[k].words.length?[[i,k]]:[]))[0];
    if(firstGuess){
      const [i,k]=firstGuess;
      await page.selectOption('#case',String(i));
      await page.click('[data-route='+k+']');
      await page.locator('#tokens button').first().click();
      await page.waitForSelector('#repeat[open]');
      await page.waitForFunction(()=>document.getElementById('rp-state').textContent.includes('Played twice'));
      assert.equal(await page.inputValue('#seek'),'0');
      await page.click('#repeat summary');
    }
    await view('wide');
    for(const [i,row] of data.clips.entries()){
      await page.selectOption('#case',String(i));
      assert.equal(await page.textContent('#full-question'),row.question);
      await play.click();await playing();
      for(const k of modes){
        await page.click('[data-route='+k+']');
        const t=row.tracks[k];
        assert.deepEqual(await page.locator('#tokens button').allTextContents(),t.words.map(w=>w.text));
        assert.equal(await page.textContent('#result strong'),labels[t.label]+'. ');
        assert.equal(await page.getAttribute('#file','href'),t.path);
        assert.ok((await page.textContent('#runtime')).includes((t.decode_ms/1000).toFixed(2)));
        assert.equal(await page.getAttribute('[data-route='+k+']','aria-pressed'),'true');
        assert.ok(+await seek.inputValue()>0);
      }
      await play.click();
      await seek.fill('760');
      await page.click('#reference summary');
      assert.ok((await page.innerText('#line')).includes(row.lead));
      assert.ok((await page.innerText('#answer')).includes(row.answers[0]));
    }
    assert.equal(files.size,120);
    assert.deepEqual(await page.locator('#table a').allTextContents(),
      data.clips.flatMap(row=>modes.map(k=>labels[row.tracks[k].label])));
    const pa=data.room_and_speech;
    const totals={all:24,speech:pa.speech_only,room:pa.room_only,neither:pa.neither,both:pa.both,
      wrong:data.clips.filter(r=>modes.some(k=>r.tracks[k].label==='distractor')).length,
      none:data.clips.filter(r=>modes.some(k=>r.tracks[k].label==='none')).length};
    for(const [key,n] of Object.entries(totals)){
      await page.selectOption('#filter',key);
      assert.equal(await page.locator('#questions a').count(),n);
      if(n)await page.locator('#questions a').first().click();
    }
    await page.click('#matrix summary');
    await page.locator('#table a').last().click();
    assert.equal(await page.inputValue('#case'),'23');
    assert.equal(await page.getAttribute('[data-route=combined]','aria-pressed'),'true');
    await page.click('#controls summary');await page.click('#reference summary');
    await page.click('#next');
    assert.equal(await page.inputValue('#case'),'0');
    await page.click('#previous');
    assert.equal(await page.inputValue('#case'),'23');
    await page.click('#reference summary');
    for(const w of [1440,1120,1024,910,841,840,700,575,480,430,393,375,360,320]){
      await page.setViewportSize({width:w,height:910});
      const over=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
      assert.equal(over,false,'Overflow at '+w);
      if(w===393)await view('phone');
    }
    await page.selectOption('#case','0');
    const path0=origin+data.clips[0].tracks.speech.path;
    await page.route(path0,route=>route.fulfill({body:'no audio',contentType:'audio/flac'}),{times:1});
    await play.click();
    await page.waitForFunction(()=>document.getElementById('status').textContent.includes('Could not'));
    assert.ok(await page.isHidden('#repeat'));
    await play.click();await playing();
    await page.click('#next');
    assert.equal(await seek.inputValue(),'0');
    assert.equal(await page.getAttribute('#deck','aria-busy'),'false');
    assert.deepEqual(errors,[]);
    await page.route('**/listen/lookup.json',route=>route.fulfill({json:{}}));
    await page.reload();await page.click('#show');
    await page.waitForFunction(()=>document.getElementById('error').textContent.includes('unavailable'));
    assert.ok(await page.isHidden('#findings'));
    console.log('PASS explicit reveal, 120 mono tracks and guesses, word replay, 7 filters, 14 widths, retry and reset');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
