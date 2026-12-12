/* Compare every decoded sample, channel, saved setting and rendered WAV
 * before and after saving an independently usable HTML mixer. Synthetic audio. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright-core');
const {ready,wav,sizes,offline}=require('./remix_file.cjs');
async function state(page){
  return page.evaluate(async()=>{
    const sha=async x=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',x))).join('.');
    return {n,lev:levels.slice(),solo,profile:+document.getElementById('profile').value,
      frame:Math.round(offset*16000),source:await sha(original),
      groups:await Promise.all(channels.flat().map(x=>sha(x)))};
  });
}
async function main(){
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({headless:true,channel:'chrome',args:['--mute-audio']});
  try{
    const p=await browser.newPage({reducedMotion:'reduce',acceptDownloads:true});
    const failures=[];
    p.on('pageerror',e=>failures.push(e.message));
    p.on('request',r=>{
      if(r.method()!=='GET'||(r.url().startsWith('http')&&!r.url().startsWith(origin))||r.url().includes('private-1051'))
        failures.push(r.url());
    });
    p.setDefaultTimeout(16000);
    await p.goto(origin+'studio.html?scene=3');
    await p.locator('#play:enabled').waitFor();
    const save=async tag=>{
      if(!await p.isVisible('#make-project'))await p.click('#save-project summary');
      await p.click('#make-project');
      await p.locator('#take-project[href]').waitFor();
      const [dl]=await Promise.all([p.waitForEvent('download'),p.click('#take-project')]);
      assert.equal(dl.suggestedFilename(),'Earshot-mixer.html');
      const dest=path.join(folder,tag+'.html');
      await dl.saveAs(dest);
      return dest;
    };
    const {context,page,errors}=await offline(browser);
    for(const kind of ['scene','private']){
      if(kind==='private')await require('./personal.cjs').runSample(p);
      else{
        await p.click('[data-mix=birds]');
        await p.locator('#ch17').fill('6');
      }
      await p.selectOption('#profile','2');
      await p.locator('#seeker').fill('375');
      const before=await state(p);
      const rendered=await wav(p,path.join(folder,'before-'+kind+'.wav'));
      const file=await save('copy-'+kind);
      assert(!fs.readFileSync(file,'utf8').includes('private-1051'));
      await p.selectOption('#profile','0');
      assert(await p.isHidden('#take-project'));
      await page.goto(pathToFileURL(file).href);
      await ready(page);
      assert.deepEqual(errors,[]);
      assert.deepEqual(await state(page),before);
      assert.equal(await page.isVisible('#example-credits'),false);
      assert.equal(await page.evaluate(()=>document.getElementById('example-credits').hidden),kind==='private');
      assert.deepEqual(await wav(page,path.join(folder,'after-'+kind+'.wav')),rendered);
      await page.click('#play');
      await page.waitForFunction(()=>playing);
      await page.click('#play');
      await page.click('[data-mix="mute"]');
      assert((await page.evaluate(()=>levels.every(x=>x===-60))));
      await page.click('#back');
      assert.deepEqual(await state(page),before);
      await sizes(page);
      if(kind==='scene'){
        await page.evaluate(()=>scrollTo(0,0));
        await page.screenshot({path:path.join(folder,'remix.png')});
      }
      console.log('PASS',kind,before.n,'frames, restored seek, 20 estimates, stereo room, remainder and identical rendered WAV');
    }
    // Changing the mix during the template fetch must never yield a stale link.
    await p.reload();
    await p.locator('#play:enabled').waitFor();
    await p.click('#save-project summary');
    let release;
    const hold=new Promise(resolve=>{release=resolve});
    await p.route('**/remix-template.json',async route=>{await hold;await route.continue()});
    const waiting=p.waitForRequest('**/remix-template.json');
    await p.click('#make-project');
    await waiting;
    await p.click('[data-mix="speech"]');
    const loaded=p.waitForResponse('**/remix-template.json');
    release();await loaded;
    await p.waitForFunction(()=>!document.getElementById('make-project').disabled);
    assert.equal(await p.getAttribute('#take-project','href'),null);
    await p.unroute('**/remix-template.json');
    const src=path.join(folder,'copy-private.html');
    const raw=fs.readFileSync(src,'utf8');
    const at=raw.indexOf('id="recording" type="application/octet-stream">')+200;
    const damaged=raw.slice(0,at)+(raw[at]==='f'?'e':'f')+raw.slice(at+1);
    const dest=path.join(folder,'corrupt-mix.html');
    fs.writeFileSync(dest,damaged);
    await page.goto(pathToFileURL(dest).href);
    await page.waitForFunction(()=>document.getElementById('message').textContent.startsWith('Could not'));
    assert(await page.isHidden('#surface'));
    assert.deepEqual(errors,[]);
    assert.deepEqual(failures,[]);
    await context.close();
    console.log('PASS no network, no file names, corrupt audio, pending save and stale links.');
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
