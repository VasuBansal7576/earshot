/* Compare every view with the long-run record served from the local gallery. */
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {chromium}=require('playwright-core');

(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const page=await browser.newPage({viewport:{width:1360,height:900},reducedMotion:'reduce'});
    page.setDefaultTimeout(10000);
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push(r.url());
    });
    await page.goto(origin+'endurance.html');
    await page.waitForSelector('#report');
    const d=await page.evaluate(()=>fetch('listen/endurance.json').then(r=>r.json()));
    assert.equal(d.live.blocks,1000000);
    assert.equal(d.segments.length,201);
    const text=id=>page.locator('#'+id).innerText();
    const format=x=>x.toLocaleString('en-US',{maximumFractionDigits:3});
    const ms=x=>format(x)+' ms';
    const table=sel=>page.locator(sel+' tbody tr').evaluateAll(rows=>
      rows.map(r=>[...r.children].map(x=>x.textContent)));
    const range=page.locator('#window');
    const modes=['default','short','reserve','deep'];
    const rows=await table('#players');
    for(const [i,key] of modes.entries()){
      const v=d.live.monitors[key];
      assert.deepEqual(rows[i].slice(1),[ms(v.startup_ms),format(v.stops),
        ms(v.waiting_ms),format(v.discarded),d.live.passed[key]?'Pass':'Fail']);
      assert.equal(d.segments.reduce((s,r)=>s+r.players[i][1],0),v.waiting_ms*16);
    }
    const largest=Math.max(...d.segments.map(r=>r.maxUs));
    await page.click('#largest');
    assert.equal(d.segments[+await range.inputValue()].maxUs,largest);
    const waiting=r=>r.players.reduce((n,a)=>n+a[1],0);
    const longest=Math.max(...d.segments.map(waiting));
    assert.equal(await page.isDisabled('#waiting'),!longest);
    if(longest){
      await page.click('#waiting');
      assert.equal(waiting(d.segments[+await range.inputValue()]),longest);
      await page.click('#next');
      assert.ok(waiting(d.segments[+await range.inputValue()])>0);
    }
    const view=async name=>page.screenshot({path:path.join(folder,'endurance-'+name+'.png'),
      animations:'disabled',fullPage:true});
    await view('wide');
    const values=await page.evaluate(()=>{
      const slider=document.getElementById('window'),out=[];
      for(let i=0;i<201;i++){
        slider.value=i;
        slider.dispatchEvent(new Event('input'));
        out.push(document.getElementById('selected').textContent);
      }
      return out;
    });
    values.forEach((s,i)=>assert.ok(s.includes(ms(d.segments[i].maxUs/1000))));
    assert.match(await text('period'),/Tail/);
    await range.press('ArrowLeft');
    assert.match(await text('period'),/99:30/);
    await page.click('#raster',{position:{x:1,y:1}});
    assert.equal(await range.inputValue(),'0');
    for(const clock of ['soak','quiet','fresh','arm','chrome']){
      await page.selectOption('#clock',clock);
      for(const span of ['full','first']){
        await page.selectOption('#length',span);
        const labels=await page.locator('#bars .bar .row span').allTextContents();
        const raw=d.replays[clock][span];
        assert.deepEqual(labels,['short','reserve','deep','gradual'].map(k=>
          ms(raw[k].startup_ms)+' + '+ms(raw[k].waiting_ms)));
        const widths=await page.locator('#bars .track').evaluateAll(a=>a.map(t=>
          [...t.children].reduce((s,n)=>s+n.getBoundingClientRect().width,0)/t.getBoundingClientRect().width));
        assert.ok(widths.every(x=>x<=1.001&&x>=0));
        assert.ok(Math.max(...widths)>.999);
      }
    }
    for(const k of ['late','restart','worst','hostLate','hostWorst','repeats','zero','order']){
      await page.selectOption('#quantity',k);
      assert.deepEqual(await page.locator('#runs span').allTextContents(),['soak','quiet','fresh','arm'].map(name=>
        (['worst','hostWorst'].includes(k)?ms:format)(d.runs[name][k])));
    }
    await page.check('#failed');
    assert.equal(await page.locator('#card details:visible').count(),
      d.card.rows.filter(r=>r.results.includes('FAIL')).length);
    await page.uncheck('#failed');
    assert.equal(await page.locator('#card details:visible').count(),18);
    await page.evaluate(()=>document.querySelectorAll('details').forEach(x=>x.open=true));
    const details=await page.locator('#card .pair p').allTextContents();
    assert.equal(details.length,36);
    d.card.rows.flatMap(r=>r.details).forEach((s,i)=>assert.ok(details[i].endsWith(s)));
    for(const w of [1440,1200,1024,980,841,840,820,768,600,576,575,500,412,390,360,320]){
      await page.setViewportSize({width:w,height:886});
      const issues=await page.evaluate(()=>{
        const nodes=[...document.querySelectorAll('input,select,button,table,tr,summary,.bar,#timeline')];
        return [document.documentElement.scrollWidth>innerWidth,...nodes.filter(n=>{
          const r=n.getBoundingClientRect();
          return r.width&&(r.x< -1||r.right>innerWidth+1);
        }).map(n=>n.outerHTML.slice(0,55))];
      });
      assert.deepEqual(issues,[false],'Overflow at '+w+': '+issues);
      if(w===390)await view('phone');
    }
    assert.deepEqual(errors,[]);
    await page.goto(origin+'endurance.html#rebuild');
    await page.waitForSelector('#report');
    assert.ok(await page.locator('#rebuild').evaluate(e=>Math.abs(e.getBoundingClientRect().top)<70));
    await page.route('**/listen/endurance.json',route=>route.fulfill({json:{live:{}}}));
    await page.reload();
    await page.waitForSelector('#error:not(:empty)');
    assert.ok(await page.isHidden('#report'));
    assert.ok(await range.isDisabled());
    assert.deepEqual(errors,[]);
    console.log('PASS 201 reporting groups, 4 observers, 10 replays, 8 metrics, 36 results, 16 widths, deep linking and unavailable evidence');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
