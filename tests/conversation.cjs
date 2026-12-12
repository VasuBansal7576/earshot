/* All examples decoded and switched on the same muted Web Audio time base. */
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {chromium}=require('playwright-core');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await browser.newPage({viewport:{width:1370,height:930},reducedMotion:'reduce'});
    p.setDefaultTimeout(10000);
    const errors=[],audio=new Set();
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',r=>{
      if(!r.url().startsWith(origin)||r.method()!=='GET')errors.push(r.url());
      if(r.url().includes('/audio/conversation/'))audio.add(r.url());
    });
    const index=await (await p.request.get(origin+'listen/conversation.json')).json();
    assert.equal(index.primary.n,57);
    assert.equal(index.all.n,170);
    await p.goto(origin+'front.html#conversation');
    const body=p.locator('#conversation');
    await body.waitFor();
    const pick=p.locator('#conversation-scene'),play=p.locator('#conversation-play');
    const seek=p.locator('#conversation-seek');
    const position=async()=>Number(await seek.inputValue());
    const playing=()=>p.waitForFunction(()=>document.querySelector('#conversation-play').textContent.includes('Pause')&&
      Number(document.querySelector('#conversation-seek').value)>4);
    const shot=name=>body.screenshot({path:path.join(folder,'comparison-'+name+'.png'),animations:'disabled'});
    assert.equal(await body.locator('.conversation-group').count(),6);
    assert.equal(await pick.locator('option').count(),index.clips.length);
    assert.equal(audio.size,0);
    assert.match(await p.innerText('#conversation-siren'),/73\.4%/);
    await p.click('[data-take="combined"]');
    assert.equal(await p.locator('#conversation-strip i').count(),1);
    assert.match(await p.innerText('#conversation-readout'),/Selected mix · 4.04 s/);
    await seek.fill('500');
    assert.match(await p.innerText('#conversation-readout'),/Siren · room restored/);
    await p.click('[data-take="target"]');
    assert.equal(await p.locator('#conversation-strip i').count(),0);
    await seek.fill('0');assert.equal(audio.size,0);
    for(const width of [320,345,360,390,410,470,540,620,720,840,841,920,1030,1200,1370]){
      await p.setViewportSize({width,height:930});
      const [inner,full,bad]=await p.evaluate(()=>[innerWidth,document.documentElement.scrollWidth,
        [...document.querySelectorAll('#conversation button')].filter(b=>b.scrollWidth>b.clientWidth+1).map(b=>b.textContent)]);
      assert.ok(full<=inner+1,full+' > '+inner);
      assert.deepEqual(bad,[]);
      if(width===390||width===1370)await shot(width);
    }
    for(const [i,item] of index.clips.entries()){
      if(i)await pick.selectOption(String(i));
      assert.equal(await position(),0);
      await play.click();await playing();
      for(const [key,file] of Object.entries(item.files)){
        const btn=p.locator('[data-take="'+key+'"]');
        const before=await position();
        await btn.click();
        assert.equal(await btn.getAttribute('aria-pressed'),'true');
        assert.equal(await p.getAttribute('#conversation-file','href'),file.path);
        const after=await position();
        assert.ok(after>=before&&after<before+100);
      }
      await play.click();
      await p.click('#scene-scores summary');
      const texts=await p.locator('#room-scores b').allTextContents();
      assert.deepEqual(texts,Object.values(item.scores).map(x=>x.toFixed(3)));
    }
    assert.equal(audio.size,index.clips.length*6);
    await p.check('#conversation-loop');
    await seek.fill('970');await play.click();
    await p.waitForFunction(()=>Number(document.querySelector('#conversation-seek').value)<800);
    await playing();
    await p.click('#play');
    await p.waitForFunction(()=>document.querySelector('#conversation-play').textContent.includes('Resume'));
    await play.click();await playing();
    await p.waitForFunction(()=>document.querySelector('#play').getAttribute('aria-label')==='Play');
    await play.click();
    await pick.selectOption('0');
    const target=index.clips[0].files.target.path;
    await p.route('**/'+target,r=>r.fulfill({status:200,body:'truncated'}),{times:1});
    await play.click();
    await p.waitForFunction(()=>document.getElementById('conversation-status').textContent.includes('retry'));
    await play.click();await playing();
    await play.click();
    assert.deepEqual(errors,[]);
    await p.route('**/conversation-timing.json',r=>r.fulfill({json:{frames:95826,clips:{}}}));
    await p.reload();
    await p.click('[data-take="speech"]');
    assert.match(await p.innerText('#conversation-readout'),/unavailable/);
    await play.click();await playing();await play.click();
    assert.deepEqual(errors,[]);
    console.log('PASS',audio.size,'synchronized FLAC clips, derived scores, loop, one player, corrupt file, recovery and 15 viewport widths.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
