// Test the eight independent QNX recordings with networking disabled, then the public links.
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const crypto=require('node:crypto'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {takes}=require('../docs/evidence/field/word-choice.json');
const hash=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
(async()=>{
  const [base,folder]=process.argv.slice(2);
  assert.match(base,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const page=await browser.newPage({acceptDownloads:true,viewport:{width:1260,height:900},reducedMotion:'reduce'});
  page.setDefaultTimeout(9000);
  const errors=[];
  page.on('pageerror',e=>{console.error(e);errors.push(e.message)});
  page.on('request',r=>{
    if(!r.url().startsWith('file:')&&!r.url().startsWith(base)&&!r.url().startsWith('blob:'))
      errors.push(r.url().slice(0,100));
  });
  const check=async(p,name)=>{
    for(const width of [320,390,586,841,1080,1360]){
      await p.setViewportSize({width,height:940});
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+name+' '+width);
      if(width===390||width===1360)await p.screenshot({path:path.join(folder,name+'-'+width+'.png'),fullPage:true});
    }
  };
  try{
    await page.goto(base+'trace.html');
    await page.waitForSelector('#run:enabled');
    const options=page.locator('#choose-word a[data-word]');
    assert.deepEqual(await options.allTextContents(),takes.map(t=>t.chosen));
    await options.nth(1).click();
    await page.waitForSelector('#sentence:enabled');
    assert.match(await page.innerText('h1'),/advance/);
    await page.context().setOffline(true);
    for(const [i,t] of takes.entries()){
      const pathname=path.resolve('site/listen/words',t.chosen+'.html');
      await page.goto(pathToFileURL(pathname).href);
      await page.waitForSelector('#sentence:enabled');
      assert.equal(await page.locator('#line button').count(),30);
      assert.equal(await page.innerText('#line .selected'),t.chosen+(t.chosen==='advance'||t.chosen==='loose'?',':''));
      assert.match(await page.innerText('#caption'),new RegExp(t.pids[0]+'.*'+t.pids[1]));
      assert.ok((await page.innerText('#position')).includes(t.matched?'inside':'outside'));
      assert.equal(await page.locator('#totals b').nth(1).textContent(),t.fallback_ms+' ms');
      assert.equal(await page.locator('#totals b').nth(3).textContent(),String(t.late_ticks));
      await page.click('#solo');
      await page.waitForFunction(shot=>Math.abs(+document.querySelector('#stepper').value-shot)<6,t.first);
      await page.click('#run');
      await page.waitForFunction(()=>document.getElementById('center').value>0);
      assert.notEqual(await page.innerText('#sentence'),'Pause');
      await page.locator('#line .selected').click();
      await page.waitForSelector('#line .selected.speaking');
      await page.click('#sentence');
      assert.doesNotMatch(await page.innerText('#run'),/Pause/);
      await page.fill('#stepper',String(t.first));
      assert.match(await page.innerText('#source'),new RegExp('Block '+t.first+' · (Backup|Direct)','i'));
      await page.locator('#stepper').press('ArrowLeft');
      assert.equal(await page.inputValue('#stepper'),String(t.first-1));
      await page.locator('#stepper').press('ArrowRight');
      assert.equal(await page.inputValue('#stepper'),String(t.first));
      await page.locator('#stepper').press('End');
      assert.equal(await page.inputValue('#stepper'),'1399');
      await page.locator('#stepper').press('Home');
      assert.equal(await page.inputValue('#stepper'),'0');
      if(i===0||i===7){
        await check(page,'word-'+t.chosen);
        await page.locator('details summary').first().click();
        for(const id of ['wav','kev','rows']){
          const [file]=await Promise.all([page.waitForEvent('download'),page.click('#'+id)]);
          const location=await file.path();
          if(id==='wav')assert.equal(hash(location),t.waveform);
          if(id==='rows')assert.equal(fs.readFileSync(location,'utf8').trim().split('\n').length,1401);
          if(id==='kev')assert.ok(JSON.parse(fs.readFileSync(location)).traceEvents.some(e=>e.name==='BIG thread died'));
          await file.delete();
        }
      }
    }
    assert.deepEqual(errors,[]);
    console.log('PASS all word selections, offline replay, exact output and kernel downloads and keyboard controls.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
