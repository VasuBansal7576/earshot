/* Open the portable experiment on disk with the network disabled. */
'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright-core');
const {microphone,wav}=require('./table_media.cjs');

async function check(page){
  const ready=()=>page.locator('#play:enabled').waitFor();
  await ready();
  assert.equal(await page.innerText('#engine'),'QNX recording');
  assert(await page.isHidden('#private-local'));
  await page.click('#play');
  await page.waitForFunction(()=>+document.getElementById('seek').value>22);
  await page.click('[data-seat="0"]');
  await page.click('#guess');
  await page.waitForSelector('#answer');
  await page.click('#play');
  assert.equal(await page.locator('#numbers tr').count(),3);
  assert(await page.isHidden('#local'));
  await page.click('#personal summary');
  await page.setInputFiles('#clip',wav(2.4));
  await ready();
  assert.equal(await page.innerText('#engine'),'In this tab');
  await page.click('#erase');
  await ready();
  assert.equal(await page.innerText('#engine'),'QNX recording');
  assert(!await page.locator('#numbers tr').count());
  await page.click('#credits summary');
  assert.match(await page.innerText('#credits'),/Regents of the University of California/);
  assert.equal(await page.locator('a:not([href^="#"])').count(),0);
}

async function run(file){
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--use-fake-device-for-media-stream']});
  try{
    const url=pathToFileURL(path.resolve(file)).href;
    const page=await browser.newPage({offline:true,reducedMotion:'reduce',serviceWorkers:'block'});
    page.setDefaultTimeout(12000);
    const errors=[];
    await page.addInitScript(microphone);
    page.on('request',r=>{
      if(r.url()!==url&&!/^(blob:|data:)/.test(r.url()))errors.push(r.url().slice(0,120));
    });
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,240))});
    try{
      await page.goto(url);
      await check(page);
      assert.equal(await page.evaluate(()=>recTest.requests.length),0);
      await page.click('#personal summary');
      await page.evaluate(()=>recTest.mode='ok');
      await page.check('#consent');
      await page.click('#record');
      await page.waitForSelector('#record.active:enabled');
      await page.click('#record');
      await page.waitForFunction(()=>document.getElementById('engine').textContent==='In this tab');
      assert(await page.evaluate(()=>recTest.tracks.length===1&&recTest.tracks[0].readyState==='ended'));
      await page.evaluate(()=>recTest.signals[0].close());
      await page.click('#erase');
      await page.locator('#play:enabled').waitFor();
      assert.deepEqual(errors,[]);
    }catch(e){
      console.error(errors,(await page.locator('#notice,#rec-state').allTextContents()));
      throw e;
    }
    console.log('PASS complete table offline from disk. Recording, playback, private import, synthetic Web Audio capture and deletion.');
  }finally{await browser.close()}
}
if(require.main===module)run(process.argv[2]).catch(e=>{console.error(e);process.exitCode=1});
module.exports=check;
