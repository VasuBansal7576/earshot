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
    const ready=()=>p.waitForFunction(()=>!!main.data&&main.data.length>=3);
    await ready();await shot('hero');
    assert.equal(await p.inputValue('#scene'),'14');
    assert.deepEqual(await p.evaluate(()=>[main.ctx===null,main.playing,main.data.length]),[true,false,6]);
    await p.click('#play');
    await p.waitForFunction(()=>main.time()>.5);
    const a=await p.evaluate(()=>main.time());
    await p.locator('#modes button').nth(1).click();
    await p.uncheck('#sim');await p.locator('#modes button').nth(2).click();
    const [after,channel,playing]=await p.evaluate(()=>[main.time(),main.channel,main.playing]);
    assert.ok(after>=a&&after<a+1&&playing&&channel===2);
    assert.equal(requests.length,6);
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
    for(const width of [320,360,390,540,640,720,840,960,1024,1280]){
      await p.setViewportSize({width,height:950});
      const full=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(full<=width+1,full+' > '+width);
      if(width===390)await shot('hero-mobile');
    }
    for(let i=0;i<30;i++){
      await p.selectOption('#scene',String(i));await ready();
      await p.waitForFunction(i=>current.id===i&&main.duration>5.8,i);
      assert.ok(await p.evaluate(()=>main.data.every(x=>x.every(Number.isFinite)&&x.some(n=>n!==0))));
    }
    assert.equal(new Set(requests).size,99);
    await p.click('#early summary');await p.click('#slow');
    await p.waitForFunction(()=>fault.currentTime>2.86);
    await p.click('#early summary');await p.waitForFunction(()=>fault.paused);
    assert.deepEqual(errors,[]);
    console.log('PASS 30 scenes and 99 MP3s, 10 sizes, archive player.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
