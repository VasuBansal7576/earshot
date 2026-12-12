const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
 const [origin,folder]=process.argv.slice(2);
 assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 try{
  const p=await browser.newPage({viewport:{width:1440,height:940},reducedMotion:'reduce'});
  p.setDefaultTimeout(8000);
  const errors=[];
  p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
  const text=id=>p.locator('#'+id).textContent();
  const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
  const layout=async widths=>{
    for(const width of widths) {
      await p.setViewportSize({width,height:940});
      const w=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(w<=width+1,w+' > '+width);
    }
  };
  const manifest=await (await p.request.get(origin+'listen/crash/index.json')).json();
  for(const t of manifest.takes){
    await p.goto(origin+'index.html?take='+t.id+'#fault');
    await p.waitForSelector('#hear-fail:enabled');
    await shot('handoff-start');
    assert.equal(await p.locator('#words button').count(),30);
    assert.ok(!await p.isVisible('#answer-handoff'));
    await p.click('#hear-fail');
    await p.waitForFunction(()=>Number(document.getElementById('block').value)>65);
    await p.click('#hear-in');
    assert.ok(Number(await p.inputValue('#block'))>=65);
    await p.click('#hear-out');await p.click('#hear-fail');
    await p.click('#lift');await p.click('#quarter');
    await p.waitForFunction(()=>document.getElementById('active-stage').textContent.includes('Backup'));
    await shot('handoff-'+t.id);
    await p.waitForFunction(()=>document.getElementById('hear-fail').textContent.includes('Resume'));
    assert.equal(await p.locator('#narrow i[data-step="1"]').count(),t.small);
    assert.match(await text('cover'),new RegExp(t.small*6+' ms'));
    await p.locator('#words button').nth(14).click();
    await p.waitForFunction(()=>Number(document.getElementById('block').value)>=650);
    assert.ok(Number(await p.inputValue('#block'))<750);
    await p.click('#hear-fail');
    await p.fill('#block',String(t.first));
    assert.match(await text('active-stage'),/Backup/);
    await p.click('#inspect-handoff summary');
    for(const link of await p.locator('.downloads a').all())assert.equal((await p.request.get(await link.evaluate(a=>a.href))).status(),200);
    await layout([320,360,375,390,430,510,640,720,840,920,960,1280]);
    await p.click('#from-clip');
    await p.waitForSelector('#run:enabled');
    assert.match(await text('caption'),new RegExp(String(t.pids[0])));
    await p.fill('#zoom','4');await p.click('#run');
    await p.waitForFunction(()=>document.getElementById('probe').textContent.includes('Backup'));
    await shot('handoff-trace');
    await p.click('#run');
    const at=await p.inputValue('#center');
    await p.focus('#scope');await p.keyboard.press('ArrowRight');
    assert.ok(Number(await p.inputValue('#center'))>Number(at));
    await p.click('#reset');
    assert.equal(await p.inputValue('#center'),'0');
    await p.waitForSelector('#quiz:visible');
    const answer=label=>p.locator('#answers').getByRole('button',{name:label,exact:true}).click();
    await answer(t.id==='word'?'Main':'Backup');
    assert.match(await text('why'),new RegExp('Block '+(t.first-1)+' finished'));
    assert.match(await text('probe'),new RegExp('Block '+(t.first-1)+' · Main'));
    assert.equal(await p.locator('#answers button:enabled').count(),0);
    await p.click('#next-step');
    assert.equal(await p.evaluate(()=>document.activeElement.id),'question');
    await answer(t.small*6+' ms');
    assert.match(await text('probe'),new RegExp('Block '+t.first+' · Backup'));
    await p.click('#next-step');
    assert.ok(await p.isVisible('#hint a[download]'));
    await answer(t.id==='word'?'Yes':'No');
    assert.match(await text('why'),t.id==='word'?/16\.308 ms. 3 intervals/:/11\.992 ms. All/);
    assert.match(await text('verdict'),t.id==='word'?/3 of 3/:/2 of 3/);
    await layout([320,390,500,720,960,1440]);
    await shot('handoff-lesson-'+t.id);
    await p.click('#next-step');
    assert.equal(await p.locator('#answers button:enabled').count(),3);
    assert.ok(!await p.isVisible('#feedback'));
    await layout([320,390,500,720,960,1440]);
    assert.deepEqual(errors,[]);
    console.log('PASS',t.id,t.received,'blocks, downshift',t.first,'restore',t.last,'kernel and clip in sync, A/B and word seek');
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
