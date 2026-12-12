const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await browser.newPage({viewport:{width:1440,height:950},reducedMotion:'reduce'});
    p.setDefaultTimeout(9000);
    const errors=[],requests=[];
    p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
    p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
    p.on('request',r=>{if(/audio\/room\/\d+s?-\d\.mp3$/.test(r.url()))requests.push(r.url())});
    const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    await p.goto(origin);
    const ready=()=>p.waitForFunction(()=>!waiting&&!!main.data&&main.slots[main.channel]===channel());
    await ready();await shot('hero');
    assert.equal(await p.inputValue('#scene'),'14');
    assert.deepEqual(await p.evaluate(()=>[main.ctx===null,main.playing,main.slots,main.data===main.buffers]),
      [true,false,[3,4],true]);
    assert.equal(requests.length,2);
    const opening=await p.evaluate(()=>performance.getEntriesByType('resource')
      .filter(r=>/audio\/room\/14s?-\d\.mp3$/.test(r.name)).map(r=>r.decodedBodySize));
    assert.deepEqual(opening,[73484,73484]);
    console.log('Initial comparison',opening.reduce((a,b)=>a+b,0),'bytes. No live audio context.');
    await p.click('#play');
    await p.waitForFunction(()=>main.time()>.5);
    const a=await p.evaluate(()=>main.time());
    await p.locator('#modes button').nth(1).click();
    await p.uncheck('#sim');await p.locator('#modes button').nth(2).click();
    await ready();
    await p.waitForFunction(()=>main.playing);
    const [after,selected,playing]=await p.evaluate(()=>[main.time(),main.slots[main.channel],main.playing]);
    assert.ok(after>=a&&after<a+1&&playing&&selected===2);
    assert.equal(requests.length,4);
    await p.fill('#seek','850');await p.click('#again-two');
    assert.ok(await p.evaluate(()=>main.time()>2.9&&main.time()<3.9));
    await p.click('#play');assert.ok(await p.evaluate(()=>!main.playing));
    await p.click('#replay');await p.fill('#seek','970');
    await p.waitForFunction(()=>main.playing&&mode===1&&pair);
    await p.fill('#seek','990');
    await p.waitForFunction(()=>ended&&!main.playing);
    await p.click('#play');await p.waitForFunction(()=>main.playing&&mode===0);
    await p.click('[data-hear="mix"]');
    await p.waitForFunction(()=>document.getElementById('duet-player').currentTime>.2);
    assert.ok(!await p.evaluate(()=>main.playing));
    await p.click('#play');await p.waitForFunction(()=>main.playing);
    assert.ok(await p.evaluate(()=>document.getElementById('duet-player').paused));
    await p.click('#play');
    console.log('PASS same-clock A/B, paired transitions, loss simulation, two-second rewind, media arbitration.');
    for(const name of ['brief','finance','controls']){
      await p.selectOption('#agenda',name);
      const live=await p.getAttribute('#meeting-live','href');
      assert.equal(live,'live.html#meeting_'+name);
      await p.click('#meeting-go');
      await p.waitForFunction(()=>Number(document.querySelector('#meeting-seek').value)>15);
      const previous=Number(await p.inputValue('#meeting-seek'));
      await p.locator('#meeting-versions button').nth(1).click();
      const at=Number(await p.inputValue('#meeting-seek'));
      assert.ok(at>=previous&&at<previous+80);
      assert.match(await p.textContent('#meeting-status'),/2,000/);
      assert.equal(await p.getAttribute('#meeting-wav','href'),'listen/meeting/'+name+'-earshot.wav');
      await p.locator('#meeting-versions button').nth(2).click();
      await p.fill('#meeting-seek','505');
      await p.click('#meeting-go');
      assert.ok(Number(await p.inputValue('#meeting-seek'))>=505);
      await p.locator('#meeting-details summary').click();
      assert.ok(await p.isVisible('#meeting-answer'));
      if(name==='controls')await shot('meeting');
      await p.click('#meeting-words summary');
      assert.equal(await p.locator('#meeting-lines button').count(),{brief:12,finance:3,controls:9}[name]);
      const cue={brief:'Designing',finance:'project finance',controls:'four or five'}[name];
      const line=p.locator('#meeting-lines button').filter({hasText:cue});
      await line.press('Enter');
      await p.waitForFunction(()=>document.querySelector('#meeting-go').textContent.includes('Pause'));
      await p.waitForFunction(cue=>[...document.querySelectorAll('#meeting-lines .speaking')]
        .some(el=>el.textContent.includes(cue)),cue);
      assert.equal(await p.getAttribute('#meeting-versions button:nth-child(3)','aria-pressed'),'true');
      await p.click('#meeting-go');
      if(name==='controls'){
        await p.fill('#meeting-seek','532');
        assert.equal(await p.locator('#meeting-lines .word-now').count(),2);
        await p.locator('#meeting-versions button').first().click();
        assert.equal(await p.locator('#meeting-lines .word-now').count(),2);
        await p.evaluate(()=>document.querySelector('#meeting-lines').dispatchEvent(new WheelEvent('wheel')));
        assert.ok(!await p.isChecked('#words-follow'));
        await p.check('#words-follow');
        await shot('read-along');
        await p.click('#repeat summary');
        await line.click();
        await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Table'));
        await p.waitForFunction(()=>document.querySelector('#meeting-lines .word-now'));
        await shot('meeting-repeat');
        await p.click('#rp-play');
        assert.equal(await p.textContent('#rp-play'),'Play both');
        await p.selectOption('#rp-length','1');
        await p.selectOption('#rp-speed','.65');
        await p.click('#rp-play');
        await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('Second · Earshot'));
        await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('Played twice'));
        await p.click('#rp-twice');
        await p.waitForFunction(()=>document.querySelector('#rp-state').textContent.includes('First · Earshot'));
        await p.click('#repeat summary');
        await p.waitForFunction(()=>document.querySelector('#rp-mark').hidden);
        assert.equal(await p.locator('#meeting-lines .word-now').count(),2);
      }
    }
    await p.click('#meeting-go');await p.click('#play');
    await p.waitForFunction(()=>main.playing&&document.querySelector('#meeting-go').textContent.includes('Resume'));
    await p.click('#play');
    console.log('PASS 3 AMI meetings, synchronized lines, simultaneous speakers, QNX and headset reference.');
    await p.evaluate(()=>scrollTo({top:0,behavior:'instant'}));
    for(const width of [320,360,390,540,640,720,840,960,1024,1280]){
      await p.setViewportSize({width,height:950});
      const full=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(full<=width+1,full+' > '+width);
      if(width===390)await shot('hero-mobile');
      if(width===320||width===390){
        await p.locator('#meeting-words').scrollIntoViewIfNeeded();
        assert.ok(await p.evaluate(()=>{
          const list=document.querySelector('#meeting-lines');
          return list.scrollWidth<=list.clientWidth+1;
        }));
        if(width===390)await shot('read-along-mobile');
        await p.evaluate(()=>scrollTo({top:0,behavior:'instant'}));
      }
    }
    for(let i=0;i<30;i++){
      await p.selectOption('#scene',String(i));await ready();
      await p.waitForFunction(i=>current.id===i&&main.duration>5.8,i);
      for(const condition of [false,true]){
        await p.locator('#sim').setChecked(condition);
        for(const button of await p.locator('#modes button').all()){
          await button.click();await ready();
        }
      }
      assert.ok(await p.evaluate(()=>main.data.length===6&&main.data===main.buffers&&
        main.data.every(x=>x.sampleRate===16000&&x.numberOfChannels===2&&x.duration===main.duration&&
          [0,1].every(i=>x.getChannelData(i).every(Number.isFinite)&&x.getChannelData(i).some(n=>n!==0)))));
      assert.equal(await p.textContent('#prompt'),await p.evaluate(i=>prompts[i][0],i));
      assert.ok(await p.isVisible('#simlabel'));
      assert.ok(await p.isVisible('#reveal summary'));
      await p.click('#reveal summary');
      assert.equal(await p.textContent('#answer'),await p.evaluate(i=>prompts[i][1],i));
    }
    assert.equal(new Set(requests).size,180);
    assert.equal(await p.locator('#chart button').count(),30);
    await p.locator('#chart').scrollIntoViewIfNeeded();
    await shot('room-results');
    await p.setViewportSize({width:390,height:886});
    await p.locator('#chart').scrollIntoViewIfNeeded();
    await shot('room-results-mobile');
    for(const width of [320,390,760,840,920,921,1200]){
      await p.setViewportSize({width,height:950});
      assert.ok(await p.locator('#chart button').evaluateAll(items=>items.every(el=>{
        const {width,height}=el.getBoundingClientRect();
        return width>=24&&height>=44;
      })));
    }
    assert.match(await p.innerText('#score-count'),/scenes/);
    assert.match(await p.textContent('#score-pairs'),/bootstrap/);
    await p.click('#best');await ready();
    assert.ok(await p.evaluate(()=>current.id===ordered.at(-1).id));
    await p.click('#worst');await ready();
    assert.ok(await p.evaluate(()=>current.id===ordered[0].id));
    await p.click('[data-aid="mild"]');
    await p.click('#paired button[data-scene="cafe"]');
    assert.match(await p.textContent('#paired-result'),/Café/);
    await p.click('#early summary');await p.click('#slow');
    await p.waitForFunction(()=>fault.currentTime>2.86);
    await p.click('#early summary');await p.waitForFunction(()=>fault.paused);
    assert.deepEqual(errors,[]);
    console.log('PASS 30 scenes, questions, 180 MP3s, profile and score drilldown, 10 sizes, archive player.');
    await require('./room_network.cjs')(browser,origin);
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
