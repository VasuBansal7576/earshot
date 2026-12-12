/* Exercise the real multichannel model in a worker on a generated stereo clip.
 * Abort all outbound HTTP. The only publisher URL gets the local verified copy. */
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const {chromium}=require('playwright-core');
function recording(){
  const len=96*120,b=Buffer.alloc(44+4*len);
  b.write('RIFF');b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);
  for(const [off,v] of [[20,1],[22,2],[32,4],[34,16]])b.writeUInt16LE(v,off);
  b.writeUInt32LE(16000,24);b.writeUInt32LE(64000,28);
  b.write('data',36);b.writeUInt32LE(4*len,40);
  for(let i=0;i<len;i++)for(let ear=0;ear<2;ear++)
    b.writeInt16LE(Math.round(4800*Math.sin((i+ear*13)*.30)+1700*Math.cos(i*.08)),44+4*i+2*ear);
  return {name:'private-1051.wav',mimeType:'audio/wav',buffer:b};
}
async function runSample(p){
  await p.locator('#play:enabled').waitFor();
  if(!await p.isVisible('#personal-file'))await p.locator('#personal > summary').click();
  await p.setInputFiles('#personal-file',recording());
  await p.click('#personal-start');
  await p.waitForFunction(()=>document.getElementById('personal-cancel').hidden,null,{timeout:45000});
  const message=await p.textContent('#personal-status');
  assert.match(message,/20 estimates ready/);
  assert.equal(await p.inputValue('#room'),'private');
  assert.equal(await p.getAttribute('#mix-link','href'),null);
  assert.equal(await p.inputValue('#personal-file'),'');
  assert.ok(await p.evaluate(()=>n===96*120&&original.length===n*2&&channels.slice(0,20)
    .every(a=>a[0].length===n&&a[0].every(Number.isFinite)&&a[0].some(x=>x!==0))));
  await p.click('[data-mix=speech]');
  assert.equal(await p.inputValue('#ch17'),'4');
  await p.click('[aria-label="Solo Speech"]');
  await p.click('#bounce');
  await p.locator('#save[href]').waitFor();
  const result=await p.evaluate(async()=>{
    const wav=await (await fetch(document.getElementById('save').href)).arrayBuffer();
    const x=new Float32Array(wav,44);
    return {count:x.length,peak:x.reduce((a,v)=>Math.max(a,Math.abs(v)),0),
      input:await EarshotBank.digest(original),
      edited:await EarshotBank.digest(x),speech:await EarshotBank.digest(channels[17][0])};
  });
  assert.equal(result.count,96*120*2);
  assert(result.peak>0&&result.peak<.50119);
  assert.equal(result.input,'f48de826a7a4ab6cb582817307cb7ecd8c942020fd61f81a7868cc81216972fe');
  assert.equal(result.speech,'80a1d5958e376ca4fa49d86f89891a658f1516a5b598011545857291e35b9b2c');
  assert.equal(result.edited,'3e51d2d87b1659b768eaa3a423e934abee4c9b28fbfb621bf87a95ff748dec65');
  console.log('Local 20 estimates',result);
  return result;
}
exports.runSample=runSample;
exports.recording=recording;

async function main(){
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const source=JSON.parse(fs.readFileSync('site/listen/models/big5.json')).url;
  const weights='models/downloads/big5/checkpoints/last.pt';
  const browser=await chromium.launch({headless:true,channel:'chrome',args:['--mute-audio']});
  try{
    const errors=[],calls=[];
    const p=await browser.newPage({viewport:{width:1280,height:960},reducedMotion:'reduce'});
    p.setDefaultTimeout(15000);
    p.on('pageerror',e=>errors.push(e.message));
    let refuse=false,external=false;
    await p.route(/^https?:/,async route=>{
      const req=route.request(),url=req.url();
      calls.push(url);
      if(req.method()!=='GET'||req.postDataBuffer()||url.includes('private-1051')||(!url.startsWith(origin)&&url!==source)){
        errors.push('Unexpected '+url);return route.abort();
      }
      if(url===source){
        assert(!req.headers().referer);
        return refuse?route.abort():route.fulfill({headers:{'Access-Control-Allow-Origin':'*'},body:fs.readFileSync(weights)});
      }
      if(external&&url.endsWith('/studio.html')){
        const response=await route.fetch();
        return route.fulfill({response,body:(await response.text()).replace(' data-local="1"','')});
      }
      return route.continue();
    });
    const snap=key=>p.screenshot({path:path.join(folder,key+'.png')});
    await p.goto(origin+'studio.html');
    await p.locator('#play:enabled').waitFor();
    await p.locator('#personal > summary').click();
    await p.locator('#personal-advanced > summary').click();
    const selected=await p.inputValue('#room');
    assert.deepEqual(calls.filter(u=>u===source||u.includes('/model/')),[]);
    await p.setInputFiles('#personal-file',recording());
    await p.setInputFiles('#personal-model',{name:'no.pt',mimeType:'application/octet-stream',buffer:Buffer.alloc(2)});
    await p.click('#personal-start');
    await p.waitForFunction(()=>document.getElementById('personal-status').textContent.includes('Wrong file'));
    assert.equal(await p.inputValue('#room'),selected);
    assert(await p.isEnabled('#play'));
    await p.click('#personal-reset');
    await p.click('#personal-forget');
    await p.click('#personal-example');
    await p.waitForFunction(()=>document.querySelector('#personal-meter').value>0);
    await p.click('#personal-cancel');
    assert.match(await p.textContent('#personal-status'),/Cancelled/);
    assert.equal(await p.inputValue('#room'),selected);
    await p.click('#personal-example');
    await p.waitForFunction(()=>document.querySelector('#personal-meter').value>0);
    await p.selectOption('#room','cafe');
    await p.locator('#play:enabled').waitFor();
    assert(await p.isHidden('#personal-cancel'));
    assert.equal(await p.inputValue('#room'),'cafe');
    await p.click('#personal-advanced > summary');
    await p.setInputFiles('#personal-file',recording());
    for(const width of [320,340,360,390,428,512,596,600,601,680,701,724,768,869,910,1000,1300]){
      await p.setViewportSize({width,height:944});
      const w=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert(w<=width+1,w+' > '+width);
      if(width===390||width===1300){
        await p.locator('#personal').evaluate(e=>e.scrollIntoView({block:'center'}));
        await snap('studio-personal-'+width);
      }
    }
    const local=await runSample(p);
    await p.click('#play');await p.waitForFunction(()=>playing);
    await p.click('#personal-return');
    await p.locator('#play:enabled').waitFor();
    assert(await p.evaluate(()=>!playing&&n===96000&&!document.getElementById('save').hasAttribute('href')));
    assert.equal(await p.inputValue('#room'),'cafe');
    assert(!calls.includes(source));
    assert(calls.some(s=>s===origin+'model/big5'));
    external=true;
    await p.goto(origin+'studio.html');
    await p.locator('#play:enabled').waitFor();
    assert(!await p.isVisible('#upload-panel'));
    await p.locator('#personal > summary').click();
    refuse=true;
    await p.setInputFiles('#personal-file',recording());
    await p.click('#personal-start');
    await p.waitForFunction(()=>document.getElementById('personal-cancel').hidden);
    assert.match(await p.textContent('#personal-status'),/Could not load the model/);
    assert.equal(await p.inputValue('#room'),selected);
    assert(await p.isEnabled('#play'));
    await p.locator('#personal-advanced > summary').click();
    await p.setInputFiles('#personal-model',weights);
    assert.deepEqual(await runSample(p),local);
    assert.equal(calls.filter(s=>s===source).length,1);
    await p.click('#personal-return');
    refuse=false;
    assert.deepEqual(await runSample(p),local);
    assert.equal(calls.filter(s=>s===source).length,2);
    assert.deepEqual(errors,[]);
    assert(!calls.some(s=>s===origin+'studio'));
    console.log('PASS. 17 widths. Local, file and substituted publisher copies. Rejection, cancellation, scene change, erase, render, no audio requests.');
  }finally{await browser.close()}
}
if(require.main===module)main().catch(e=>{console.error(e);process.exitCode=1});
