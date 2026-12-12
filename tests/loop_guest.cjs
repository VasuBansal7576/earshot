/* Real browser worklets and QNX. The microphone stream contains only synthetic marker pairs. */
'use strict';
const {setup}=require('./loop_helpers.cjs');
const {stimulus,analyze}=require('../site/listen/loop-core.js');
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  const {p,browser,sized,errors,ended,text,has}=await setup(origin);
  const raw=[],output=[];
  const input=stimulus();
  const live=async()=>{
    await p.goto(origin+'live.html');
    await has('connection','QNX ready');
    await p.click('#reset');
    await p.waitForFunction(()=>document.querySelector('[data-preset=cafe][aria-pressed=true]')&&
      !document.querySelector('#multi').checked&&document.querySelector('#fit').value==='normal');
  };
  try{
    await live();
    await p.click('[data-preset=raw]');
    await p.waitForSelector('[data-preset=raw][aria-pressed=true]');
    p.on('websocket',socket=>{
      if(!socket.url().includes('/listen?source=microphone'))return;
      socket.on('framereceived',({payload})=>{
        if(!Buffer.isBuffer(payload))return;
        if(payload.length!==1544||payload.readUInt32LE(0)!==raw.length/96){
          errors.push('Return packet length or index');return;
        }
        for(let i=0;i<96;i++){
          raw.push(payload.readFloatLE(8+i*8));
          output.push(payload.readFloatLE(776+i*8));
        }
      });
    });
    await p.goto(origin+'loop.html?mode=mac');
    await has('guest','QNX · Flat');
    await sized([320,390,540,720,860,1024,1280]);
    assert.ok(await p.isDisabled('#relay'));
    await p.check('#confirm');await p.click('#relay');
    await has('armed','Ready for phone');
    await has('armed','2 of 6');
    await p.screenshot({path:path.join(folder,'loop-mac.png'),animations:'disabled'});
    await has('measurement','Six windows completed',23000);
    await ended();
    assert.ok(!(await p.isChecked('#confirm')));
    assert.deepEqual(errors,[]);
    assert.equal(await p.locator('#six .open').count(),6);
    assert.equal(raw.length,output.length);
    const rawMatches=analyze(Float32Array.from(raw),true);
    const outMatches=analyze(Float32Array.from(output),true);
    assert.equal(rawMatches.markers,6);
    assert.equal(outMatches.markers,6);
    const nonzero=raw.filter(v=>v!==0).length;
    assert.ok(nonzero>600&&nonzero<=6*384);
    assert.ok(output.every(v=>Number.isFinite(v)&&Math.abs(v)<.50119));
    const peaks=[];
    for(let i=32;i<output.length;i++)if(Math.abs(output[i])>.005&&(!peaks.length||i-peaks.at(-1)>16000))peaks.push(i);
    assert.equal(peaks.length,6);
    const result={blocks:raw.length/96,inputNonzero:nonzero,rawMatches,outMatches,
      syntheticFrames:input.length,display:await text('returned'),physical:false};
    fs.writeFileSync(path.join(folder,'loop-guest.json'),JSON.stringify(result,null,2)+'\n');
    console.log('PASS bounded microphone route through QNX without physical devices',result);
  }finally{
    try{await live()}finally{await browser.close()}
  }
})().catch(e=>{console.error(e);process.exitCode=1});
