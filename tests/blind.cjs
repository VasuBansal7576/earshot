const {chromium}=require('playwright-core');
const assert=require('assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 try{
  const p=await b.newPage({viewport:{width:320,height:740}});
  const faults=[],writes=[];
  p.on('pageerror',e=>faults.push(e.message));
  p.on('request',req=>{if(req.method()!=='GET')writes.push(req.method())});
  await p.goto(new URL('compare.html',process.argv[2]).href);
  for(const width of [320,390,1280]){
    await p.setViewportSize({width,height:740});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  }
  const seen=new Set();
  for(let i=0;i<3;i++){
    const name=await p.textContent('#place');seen.add(name);
    assert.equal(await p.isDisabled('[data-choice="0"]'),true);
    for(const item of [1,0]){
      await p.click('[data-listen="'+item+'"]');
      await p.waitForFunction(index=>heard[index],item,{timeout:20000});
    }
    assert.equal(await p.isEnabled('[data-choice="0"]'),true);
    await p.click('[data-choice="'+i+'"]');
    console.log(name,'OK');
  }
  assert.equal(seen.size,3);
  assert.equal(await p.locator('.result').count(),3);
  assert.match(await p.textContent('#verdict'),/Tied 1/);
  assert.deepEqual(writes,[]);assert.deepEqual(faults,[]);
  await p.click('#again');assert.equal(await p.textContent('#round'),'Pair 1 of 3');
  console.log('Blind session OK');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
