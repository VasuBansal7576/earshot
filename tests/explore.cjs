// The guide must pause audio, work with the keyboard, and stay local even when searching.
'use strict';
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');

(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const page=await browser.newPage({viewport:{width:1400,height:920},reducedMotion:'reduce'});
    page.setDefaultTimeout(8000);
    const errors=[],resources=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
    await page.route('**/*',route=>{
      const url=route.request().url();
      if(!url.startsWith(origin)){errors.push(url);return route.abort()}
      resources.push(url.slice(origin.length));
      return route.continue();
    });
    await page.goto(origin+'?scene=7');
    await page.waitForFunction(()=>!waiting&&!!main.data);
    const open=page.locator('#explore-open'),box=page.locator('#explore');
    const search=page.locator('#explore-query'),answers=page.locator('#explore-items a:visible');
    const visible=()=>answers.evaluateAll(nodes=>nodes.map(a=>a.getAttribute('href')));
    const shot=name=>page.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    await page.click('#play');
    await page.waitForFunction(()=>main.playing&&main.time()>.2);
    await open.click();
    await box.waitFor();
    assert.ok(await page.evaluate(()=>!main.playing));
    assert.equal(await page.evaluate(()=>document.activeElement.id),'explore-query');
    assert((await visible()).includes('live.html'));
    await shot('explore');
    let seen=new Set();
    for(const b of await box.locator('[data-topic]').all()){
      await b.click();
      assert.equal(await b.getAttribute('aria-pressed'),'true');
      const active=()=>b.evaluate(el=>{
        const s=getComputedStyle(el);return [s.color,s.backgroundColor];
      });
      const hover=await active();
      await page.mouse.move(0,0);
      assert.deepEqual(await active(),hover,'Selected topic must retain its colors under the pointer');
      assert((await visible()).length>=5);
      for(const href of await visible())seen.add(href);
    }
    assert.deepEqual([...seen].sort(),(await box.locator('a').evaluateAll(ns=>ns.map(a=>a.getAttribute('href')))).sort());
    for(const [term,hit] of [
      ['QNX PAIr','live.html'],['whose voice',''],['Hörn','recordings.html'],
      ['microphone seats','table.html'],['solo marker','kitchen.html'],['checkpoint','return.html'],
      ['camera',''],['arm benchmark','compute.html'],['SCHEDULING','priority.html'],
      ['bLind form','session.html'],['@',''],['  1000   RESTARTS ','faults.html'],
      ['<svg onload=alert(1)>',''],['overlapping','\x23meeting'],['10 MB','focus.html']
    ]){
      await search.fill(term);
      const list=await visible();
      if(hit)assert(list.includes(hit),term+' '+JSON.stringify(list));
      else assert.deepEqual(list,[]);
      assert.equal(await box.locator('[aria-pressed=true]').count(),0);
    }
    await search.fill('');
    assert.equal(await box.locator('[aria-pressed=true]').count(),1);
    await page.keyboard.press('Escape');
    assert(!await box.isVisible());
    assert.equal(await page.evaluate(()=>document.activeElement.id),'explore-open');
    assert.equal(await page.inputValue('#scene'),'7');
    await open.press('Enter');
    await search.fill('AMI table');
    assert.deepEqual(await visible(),['#meeting']);
    await search.press('Enter');
    assert(!await box.isVisible());
    assert.equal(new URL(page.url()).hash,'#meeting');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'meeting');
    await page.evaluate(()=>scrollTo({top:0,behavior:'instant'}));
    await open.click();
    const sizes=[[320,660],[360,740],[375,730],[390,775],[420,740],[421,740],[500,680],[550,670],[551,670],[600,760],[675,800],[676,790],[768,850],[840,800],[841,740],[912,720],[920,720],[921,810],[1040,760],[1041,800],[1130,810],[1440,880],[844,390],[568,320]];
    for(const [width,height] of sizes){
      await page.setViewportSize({width,height});
      await page.locator('[data-topic=QNX]').click();
      for(const term of ['','voice']){
        await search.fill(term);
        const issues=await page.evaluate(()=>{
          const big=[];
          for(const el of document.querySelectorAll('header,header nav,#explore,#explore-topics,#explore-items,#explore-items a')){
            if(!el.getClientRects().length)continue;
            if(el.scrollWidth>el.clientWidth+1 || el.getBoundingClientRect().right>innerWidth+1)
              big.push(el.className||el.id||el.tagName);
          }
          const a=document.querySelector('header .brand').getBoundingClientRect();
          const b=document.querySelector('header nav').getBoundingClientRect();
          if(a.right>b.left)big.push('overlap');
          return big;
        });
        assert.deepEqual(issues,[],'overflow at '+width+' '+issues);
        if(width===390&&term)await shot('explore-mobile');
        if(width===320&&!term)await shot('explore-small');
        await answers.last().focus();
        assert(await answers.last().evaluate(el=>{
          const r=el.getBoundingClientRect();
          return r.top<innerHeight&&r.bottom>0;
        }));
      }
    }
    assert(!resources.some(url=>url.startsWith('live.html')||url.includes('.wasm')||url.startsWith('audio/lookup')));
    await search.fill('11'); // Does not rely on a result for this query.
    await page.locator('[data-topic=Voice]').click();
    assert.equal(await search.inputValue(),'');
    await search.fill('private summary');
    await search.press('Enter');
    await page.waitForURL('**/session.html');
    assert.deepEqual(errors,[]);
    console.log('PASS guide',seen.size,'unique destinations,',sizes.length,'viewports, paused playback, keyword filters, zero model fetches and keyboard navigation');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
