// Open the single-file mixer on disk with HTTP disabled.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium,webkit,firefox}=require('playwright-core');
async function ready(page){
  await page.waitForFunction(()=>!document.getElementById('surface').hidden||
    document.getElementById('message').textContent.startsWith('Could not'));
  assert(await page.isVisible('#surface'),await page.textContent('#message'));
}
async function example(page){
  await ready(page);
  assert.equal(await page.textContent('#room-name'),'Park / 03');
  assert.match(await page.textContent('#origin'),/QNX/);
  assert.equal(await page.inputValue('#ch17'),'4');
  assert.equal(await page.inputValue('#ch2'),'-22');
  await page.click('[data-mix="birds"]');
  assert.equal(await page.inputValue('#ch2'),'9');
  await page.click('#bounce');
  await page.locator('#save[href]').waitFor();
  assert.match(await page.textContent('#howmuch'),/dBFS/);
  await page.click('#back');
  assert.equal(await page.inputValue('#ch2'),'-22');
  assert.equal(await page.getAttribute('#save','href'),null);
}
async function wav(page,filename){
  await page.click('#bounce');
  await page.locator('#save[href]').waitFor();
  const [download]=await Promise.all([page.waitForEvent('download'),page.click('#save')]);
  await download.saveAs(filename);
  return fs.readFileSync(filename);
}
async function sizes(page){
  for(const width of [320,345,360,390,450,520,599,601,720,810,931,1024,1160,1460]){
    await page.setViewportSize({width,height:920});
    const actual=await page.evaluate(()=>document.documentElement.scrollWidth);
    assert(actual<=width+1,actual+' > '+width);
  }
}
async function offline(browser){
  const context=await browser.newContext({offline:true,serviceWorkers:'block',reducedMotion:'reduce',acceptDownloads:true});
  const page=await context.newPage(),errors=[];
  page.setDefaultTimeout(15000);
  page.on('pageerror',e=>errors.push(e.message));
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,160))});
  page.on('request',r=>{if(!/^(file|data|blob):/.test(r.url()))errors.push(r.url().slice(0,130))});
  return {context,page,errors};
}
async function suite(file){
  for(const engine of [chromium,webkit,firefox]){
    const browser=await engine.launch(engine===chromium?{channel:'chrome',args:['--mute-audio'],headless:true}:{headless:true});
    try{
      const {context,page,errors}=await offline(browser);
      await page.goto(pathToFileURL(file).href);
      try{
        await example(page);
        await sizes(page);
        assert.deepEqual(errors,[]);
        console.log('PASS',engine.name(),browser.version(),'offline Park stereo, WASM, 14 widths and reset');
      }catch(e){console.error(errors);throw e}
      finally{await context.close()}
    }finally{await browser.close()}
  }
}
module.exports={example,ready,wav,sizes,offline};
if(require.main===module)suite(path.resolve(process.argv[2])).catch(e=>{console.error(e);process.exitCode=1});
