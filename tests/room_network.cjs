/* Hold or fail real, local assets. No microphone, clock or decoded buffer mocks. */
'use strict';
const assert=require('node:assert/strict');

module.exports=async(browser,origin)=>{
  const p=await browser.newPage({viewport:{width:390,height:844},reducedMotion:'reduce'});
  p.setDefaultTimeout(8000);
  const errors=[],seen=new Map(),stalls=new Map();
  p.on('pageerror',e=>errors.push(e.message));
  function hold(name){
    let finish;
    const promise=new Promise(resolve=>{finish=resolve});
    stalls.set(name,promise);
    return ()=>{stalls.delete(name);finish()};
  }
  const stalled=hold('14s-2.mp3'),first=hold('14s-1.mp3'),old=hold('8s-0.mp3');
  const ready=()=>p.waitForFunction(()=>!waiting&&!loading&&main.slots[main.channel]===channel());
  const playing=()=>p.waitForFunction(()=>main.playing&&main.slots[main.channel]===channel());
  const playingTime=()=>p.evaluate(()=>main.time());
  const select=i=>p.locator('#modes button').nth(i).click();
  try{
    await p.route('**/audio/room/*.mp3',async route=>{
      const name=route.request().url().split('/').pop();
      seen.set(name,(seen.get(name)||0)+1);
      if(stalls.has(name))await stalls.get(name);
      if(name==='14-2.mp3'&&seen.get(name)===1)
        return route.fulfill({status:404,body:'Unavailable optional mix'});
      if(name==='26s-0.mp3'&&seen.get(name)===1)
        return route.fulfill({contentType:'audio/mpeg',body:'corrupt fixture'});
      await route.continue().catch(e=>{if(!/abort|closed/i.test(e.message))errors.push(e.message)});
    });
    await p.goto(origin+'?scene=14');
    await p.waitForFunction(()=>main.tracks.size===1&&waiting);
    assert.deepEqual([...seen.keys()].sort(),['14s-0.mp3','14s-1.mp3']);
    await p.click('#play');
    await p.waitForFunction(()=>loading);
    await p.click('#play');
    first();
    await p.waitForFunction(()=>main.tracks.size===2);
    assert.ok(await p.evaluate(()=>!loading&&!main.playing&&!waiting));
    await p.click('#play');await playing();
    await p.waitForFunction(()=>main.time()>.15);
    const at=await playingTime();
    await select(2);
    await p.waitForFunction(()=>loading&&!main.playing);
    assert.ok((await playingTime())>=at);
    await p.fill('#seek','410');
    await select(0);await playing();
    assert.ok((await playingTime())>2.4);
    stalled();
    await p.waitForFunction(()=>main.tracks.size===3);
    assert.equal(await p.evaluate(()=>main.slots[main.channel]),3);
    assert.equal(seen.get('14s-2.mp3'),1);
    await p.click('#play');
    await p.uncheck('#sim');await ready();
    await select(2);
    await p.waitForFunction(()=>!waiting&&document.getElementById('status').textContent.includes('retry'));
    await select(0);await ready();
    await p.click('#play');await playing();
    await select(2);await playing();
    assert.equal(seen.get('14-2.mp3'),2);
    assert.equal(seen.get('14-0.mp3'),1);
    await p.click('#play');
    await p.check('#sim');await ready();
    await p.selectOption('#scene','8');
    await p.waitForFunction(()=>current.id===8&&main.tracks.size===1);
    await p.selectOption('#scene','26');
    await p.waitForFunction(()=>!waiting&&document.getElementById('status').textContent.includes('retry'));
    await p.click('#play');await playing();
    old();
    await p.waitForFunction(()=>main.time()>.15);
    assert.equal(await p.evaluate(()=>main.id),26);
    assert.deepEqual(await p.evaluate(()=>main.slots),[3,4]);
    assert.equal(seen.get('26s-0.mp3'),2);
    assert.equal(seen.get('26s-1.mp3'),1);
    // A back/forward cache visit may reuse the decoded pair. A real navigation
    // must stop playback and drop the references to audio and in-flight loads.
    const hide=persisted=>p.evaluate(stored=>window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:stored})),persisted);
    await hide(true);
    assert.deepEqual(await p.evaluate(()=>[main.playing,main.tracks.size,!!main.ctx]),[false,2,true]);
    await p.click('#play');await playing();
    await hide(false);
    assert.ok(await p.evaluate(()=>main.controller.signal.aborted&&!main.playing&&!main.tracks.size&&
      !main.requests.size&&!main.buffers&&!main.data&&!main.ctx&&!main.decoder));
    assert.deepEqual(errors,[]);
    console.log('PASS opening pair, delayed playback, cancel, seek, missing mix, corrupt MP3, retry, scene change and disposal');
  }finally{
    stalled();first();old();
    await p.close();
  }
};
