'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
require('../site/listen/dsp.js');
require('../site/listen/subset.js');
const width=192000;
(async()=>{
  const engine=await EarshotDSP.instantiate(fs.readFileSync('site/listen/earshot.wasm'));
  const raw=fs.readFileSync(0);
  const audio=new Float32Array(raw.buffer,raw.byteOffset,raw.byteLength/4);
  const n=audio.length/width-1;
  assert(Number.isInteger(n)&&n>0&&n<=10);
  const full=audio.subarray(0,width),list=Array.from({length:n},(_,i)=>audio.subarray((i+1)*width,(i+2)*width));
  const tests=[];
  for(let mask=0;mask<2**n;mask++){
    const {sum,kept}=EarshotSubset.source(full,list,mask);
    const a=EarshotSubset.detect(engine,sum),b=EarshotSubset.detect(engine,kept);
    let differences=0;
    for(let j=0;j<1000;j++)if(a.classes[j]!==b.classes[j])differences++;
    tests.push({mask,sum:a.segments,kept:b.segments,peak:Math.max(a.peak,b.peak),differences});
  }
  assert.deepEqual(tests[0].sum,[[1000,0]]);
  assert.throws(()=>EarshotSubset.source(full,list,2**n));
  console.log(JSON.stringify(tests));
})().catch(e=>{console.error(e);process.exitCode=1});
