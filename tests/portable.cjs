'use strict';
require('../site/listen/dsp.js');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const dsp=globalThis.EarshotDSP;
const rms = x=>Math.sqrt(x.reduce((s,v)=>s+v*v,0)/x.length);
async function main() {
  const data=fs.readFileSync('site/listen/earshot.wasm');
  assert.deepEqual(WebAssembly.Module.imports(new WebAssembly.Module(data)),[]);
  const w=await dsp.instantiate(data);
  const bedBuffer=fs.readFileSync('site/listen/chords.pcm');
  const bed=new Int16Array(bedBuffer.buffer,bedBuffer.byteOffset,bedBuffer.byteLength/2);
  const blob=a=>Buffer.from(a.buffer,a.byteOffset,a.byteLength);
  let worst=0, labelErrors=0, samples=0, maxDB=0, trials=0, different=0;
  function verify(room, settings={}) {
    const {profile=0,horn=false,mix,roomDB=-60}=settings;
    const result=dsp.render(w,room,settings);
    const {classes,out,reduction}=result;
    const src=[blob(new Int32Array([classes.length,profile,mix?.levels[17]??roomDB,mix?.levels[20]??roomDB,+horn])),blob(room)];
    if (mix) {
      const tracks=new Float32Array(room.length);
      for(let i=64;i<room.length/2;i++) {
        const k = Math.floor(i/96)*192 + i%96;
        tracks[k]=mix.tracks[17][i-64];
        tracks[k+96]=(10**(mix.levels[2]/20)-10**(mix.levels[20]/20))*mix.tracks[2][i-64];
      }
      src.push(blob(tracks));
    }
    const reference=spawnSync('core/out/portable',{input:Buffer.concat(src),maxBuffer:10000000});
    assert.equal(reference.status,0,reference.stderr.toString()+' status '+reference.status);
    const b=reference.stdout;
    assert.equal(b.length,4*194*classes.length);
    const y=new Float32Array(b.buffer,b.byteOffset,b.byteLength/4);
    for(let j=0;j<classes.length;j++) {
      if(classes[j]!==b.readInt32LE(4*j*194))labelErrors++;
      maxDB=Math.max(maxDB,Math.abs(reduction[j]-y[j*194+1]));
      for(let k=0;k<192;k++) {
        const a=out[j*192+k], oracle=y[j*194+2+k];
        if(a!==oracle)different++;
        worst=Math.max(worst,Math.abs(a-oracle));
        assert.ok(Number.isFinite(a) && Math.abs(a)<.501188);
      }
    }
    trials++; samples+=room.length;
    return result;
  }
  const expected={wail:1,yelp:1,hilo:1,smoke:2,low:2,co:3,horn:4,chime:0,music:0};
  for(const kind of dsp.cues) {
    const runs=[];
    for(const db of [-18,-6,6]) {
      const room=dsp.example(bed,kind,db,db===-6?'right':'left');
      const {classes,out}=verify(room,{horn:kind==='horn'});
      const named=classes.findIndex(x=>x!==0&&x!==5);
      const onset=classes.findIndex(x=>x!==0);
      runs.push([db,named<0?'-':classes[named],onset<0?'-':(onset-150)*6,named<0?'-':(named-150)*6,rms(out).toFixed(5)]);
      if(db===6 && expected[kind]) assert.ok(classes.includes(expected[kind]),kind+' never detected');
      if(kind==='music') assert.equal(rms(out),0);
    }
    console.log(kind,JSON.stringify(runs));
  }
  const room=dsp.example(bed,'smoke',0,'left');
  const levels=Array(21).fill(-14);levels[2]=8;levels[17]=5;
  const tracks=Array.from({length:20},(_,c)=>Float32Array.from({length:room.length/2},(_,i)=>.015*Math.sin(.048*(c+1)*i)));
  for(const profile of [0,1,2,3]) verify(room,{profile,mix:{levels,tracks}});
  verify(new Float32Array(19200));
  verify(Float32Array.from(room,(x,i)=>i%2===0 ? 1:-1),{roomDB:0});
  verify(dsp.example(bed,'horn',6,'right'),{horn:false});
  console.log({trials,blocks:samples/192,samples,labelErrors,worst,maxDB,unequalValues:different});
  assert.equal(labelErrors,0);
  assert.ok(worst<1e-5 && maxDB<1e-3);
}
main().catch(e=>{console.error(e);process.exitCode=1});
