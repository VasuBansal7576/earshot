// Requires the local listening room, Chrome and playwright-core. All playback muted.
const {chromium}=require('playwright-core');
const assert=require('assert/strict');
(async()=>{
 const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
 try{
  const p=await b.newPage({viewport:{width:320,height:800}});
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
  async function layout(){
   for(const width of [320,390,1280]){
    await p.setViewportSize({width,height:800});
    const dims=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);
    assert.ok(dims[0]<=width+1,p.url()+' '+dims);
   }
  }
  await p.goto(new URL('results.html',process.argv[2]).href);
  assert.equal(await p.locator('#checks details').count(),18);
  assert.equal(await p.locator('#types tr').count(),20);
  await p.locator('details').first().evaluate(el=>el.open=true);
  await p.locator('#checks summary').last().click();
  assert.ok(await p.locator('#checks details[open] p').last().isVisible());
  await layout();
  console.log('Measurement tables and all 18 controls pass');
  if(process.argv.includes('--tables'))return;
  assert.match(await p.innerText('#soak'),/1,000,000/);
  assert.match(await p.innerText('#talkers'),/200/);
  await p.click('a[href="faults.html"]');
  await p.waitForFunction(()=>!document.getElementById('panel').disabled);
  assert.match(await p.innerText('#headline'),/1,000,000/);
  const longest=await p.innerText('#readout');
  for(const kind of ['kill','hang','inject_siren','cpu_storm','loud_attack']){
   await p.selectOption('#kind',kind);
   const count=await p.locator('#event option').count();
   assert.ok(count>0);
   await p.selectOption('#event',String(count-1));
   assert.match(await p.innerText('#summary'),/request/);
   assert.match(await p.innerText('#readout'),/source/);
  }
  await p.locator('#range').fill('0');
  await p.locator('#cursor').fill('0');
  assert.match(await p.innerText('#readout'),/first tick/);
  await p.locator('#longest').click();
  assert.equal(await p.innerText('#readout'),longest);
  await layout();
  assert.match(await p.innerText('#headline'),/61.0 ms/);
  assert.match(await p.locator('a[href$="faults.csv"]').getAttribute('href'),/revision\/soak/);
  for(const a of await p.locator('a[href*="evidence/"]').all()){
   assert.ok((await p.request.get(await a.evaluate(n=>n.href))).ok());
  }
  await p.click('#original');
  await p.waitForFunction(()=>!document.getElementById('panel').disabled);
  assert.match(await p.innerText('#headline'),/137.8 ms/);
  await layout();
  console.log('Both fault recordings, downloads and timing controls pass');
  await p.goto(new URL('index.html?scene=26',process.argv[2]).href);
  assert.equal(await p.inputValue('#scene'),'26');
  await p.click('#remix');
  await p.waitForFunction(()=>!document.getElementById('play').disabled);
  assert.equal(await p.inputValue('#room'),'kitchen_26');
  assert.ok(await p.isVisible('#upload-panel'));
  await p.click('#ab');
  assert.equal(await p.inputValue('#scene'),'26');
  assert.deepEqual(errors,[]);
  console.log('Two-way link for Kitchen 26 passes');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
