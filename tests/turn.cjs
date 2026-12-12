/* Muted playback. Runs one local stereo example through the actual VM only with --guest. */
'use strict';
const {chromium}=require('playwright-core'),assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
  const [origin,folder,...options]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[],writes=[];
  try{
    const p=await browser.newPage({viewport:{width:1366,height:940},reducedMotion:'reduce'});
    p.setDefaultTimeout(8500);
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('request',r=>{
      if(!r.url().startsWith(origin))errors.push('Unexpected external request');
      if(r.method()!=='GET'){
        if(r.url()!==origin+'follow'||r.method()!=='POST')errors.push('Unexpected write');
        writes.push(r.postDataBuffer()?.length);
      }
    });
    const source=origin+'turn.html';
    const shot=name=>p.screenshot({path:path.join(folder,'turn-'+name+'.png')});
    const wait=()=>p.waitForSelector('#play:not([disabled])');
    const index=await (await p.request.get(origin+'listen/turn-data.json')).json();
    assert.ok(index.clips.length>=3);
    await p.goto(source);
    await wait();
    assert.equal(await p.locator('#outcome-rows tr').count(),3);
    for(const width of [320,360,375,390,420,465,510,550,620,740,840,860,928,1030,1100,1220,1366]){
      await p.setViewportSize({width,height:940});
      const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
      assert.ok(dims[0]<=width+1,JSON.stringify(dims));
      const overlaps=await p.evaluate(()=>[...document.querySelectorAll('button:not([hidden])')].filter(b=>b.clientWidth&&b.scrollWidth>b.clientWidth+1).map(b=>b.id||b.dataset.route));
      assert.deepEqual(overlaps,[]);
      if([390,1366].includes(width))await shot('layout-'+width);
    }
    for(const [i,item] of index.clips.entries()){
      if(i)await p.selectOption('#which',String(i));
      await wait();
      assert.equal(await p.textContent('#detail'),item.description);
      assert.equal(await p.textContent('#stage'),'Facing A');
      await p.click('#play');
      await p.waitForFunction(()=>+document.querySelector('#time').value>.08);
      await p.click('#jump');
      await p.waitForFunction(()=>document.querySelector('#stage').textContent==='Facing B');
      for(const key of ['room','ahead','follow','target']){
        const b=p.locator('[data-route='+key+']');
        assert.equal(await b.isEnabled(),Object.hasOwn(item.files,key));
        if(!item.files[key])continue;
        await b.click();
        assert.equal(await b.getAttribute('aria-pressed'),'true');
        assert.ok(Number(await p.inputValue('#time'))>=item.first/16000);
        if(!i&&key==='follow')await shot('follow');
      }
      await p.click('#play');
      assert.equal(await p.textContent('#play'),'Play');
      await p.click('#again');
      assert.equal(await p.inputValue('#time'),'0');
    }
    assert.deepEqual(writes,[]);
    const clip=index.clips[0];
    assert.ok(clip.helped&&clip.files.follow);
    const wav=path.resolve('site',clip.files.room.path);
    await p.selectOption('#when',String(clip.first/16000));
    await p.setInputFiles('#file',wav);
    assert.deepEqual(writes,[]);
    assert.match(await p.textContent('#private-status'),/Nothing has been sent/);
    await p.click('#erase');await wait();
    assert.equal(await p.inputValue('#file'),'');
    await p.setInputFiles('#file',{name:'empty.wav',mimeType:'audio/wav',buffer:Buffer.from('bad')});
    await p.click('#run');
    await p.waitForFunction(()=>/decode/.test(document.querySelector('#private-status').textContent));
    assert.deepEqual(writes,[]);
    await p.click('#erase');await wait();
    for(const code of [422,409,503]){
      await p.route('**/follow',r=>r.fulfill({status:code,body:''}),{times:1});
      await p.setInputFiles('#file',wav);await p.click('#run');await wait();
      assert.match(await p.textContent('#private-status'),/No confident|already processing|No complete/);
      await p.click('#erase');await wait();
    }
    // Release a simulated response only after the user has cleared their file.
    let finish;
    const late=new Promise(resolve=>{finish=resolve});
    await p.route('**/follow',async r=>{await late;await r.fulfill({status:422,body:''}).catch(()=>{})},{times:1});
    await p.setInputFiles('#file',wav);
    await Promise.all([p.waitForRequest('**/follow'),p.click('#run')]);
    await p.click('#erase');finish();await wait();
    assert.match(await p.textContent('#private-status'),/cleared/);
    assert.equal(writes.length,4);
    if(options.includes('--guest')){
      await p.setInputFiles('#file',wav);
      const [result]=await Promise.all([p.waitForResponse('**/follow',{timeout:100000}),p.click('#run')]);
      assert.equal(result.status(),200);
      assert.equal(result.headers()['cache-control'],'no-store');
      await wait();
      assert.match(await p.textContent('#private-status'),/QNX blocks returned in order/);
      await p.click('[data-route=follow]');
      assert.ok(await p.isHidden('[data-route=target]'));
      assert.ok(await p.isHidden('[data-route=ahead]'));
      await p.click('#play');await p.click('#jump');
      assert.equal(await p.textContent('#stage'),'After the turn');
      await shot('own-file');
      await p.click('#erase');await wait();
      assert.ok(await p.isVisible('[data-route=target]'));
      assert.equal(writes.length,5);
    }
    const published=await browser.newPage();
    await published.route('**/turn.html',async r=>{
      const response=await r.fetch();
      await r.fulfill({response,body:(await response.text()).replace(' data-local="1"','')});
    });
    await published.goto(source);
    await published.waitForSelector('#play:not([disabled])');
    assert.ok(await published.isHidden('#personal')&&await published.isHidden('#open-local'));
    assert.deepEqual(errors,[]);
    console.log('PASS',index.clips.length,'turns, all routes, muted switching, 17 widths, stale replies and public page. QNX',options.includes('--guest'));
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
