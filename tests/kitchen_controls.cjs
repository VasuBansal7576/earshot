'use strict';
const assert=require('node:assert/strict');
require('../site/listen/kitchen-core.js');
const K=EarshotKitchen;
const tone=Float32Array.from({length:96000},(_,i)=>Math.sin(.15*i)*.06);
const bed=Float32Array.from({length:192000},(_,i)=>.3*Math.sin(.21*i)+.23*Math.cos(.345*i));
for(const level of [-6,0,6]){
  const pair=K.prepare(tone,bed,level);
  const {voice,room,relative,gain}=pair;
  assert(voice!==tone&&K.stats(room).peak<=.5);
  assert(Math.abs(20*Math.log10(relative*K.stats(tone).rms/K.stats(bed).rms)-level)<1e-9);
  const same=new Float32Array(192000);same.set(room.subarray(0,-128),128);
  const matching=K.sound(pair,same);
  assert(Math.abs(matching.delta)<.000001&&gain>0&&gain<=1);
  const scales=matching.tracks.map(a=>K.stats(a));
  for(const s of scales){
    assert(Math.abs(s.rms-scales[0].rms)<.000001);
    assert(s.peak<=.450001);
  }
  const raw=K.sound(pair,room,true);
  assert.deepEqual(raw,matching);
  const silent=K.sound(pair,new Float32Array(192000));
  assert.equal(silent.delta,null);
}
const short=K.prepare(tone.slice(0,32000),bed,0).voice;
assert.deepEqual(short.slice(32000,64000),tone.slice(0,32000));
assert.equal(K.stats(short.slice(64000)).peak,0);
for(const line of [tone.slice(0,31999),new Float32Array(96001),new Float32Array(36000),
  tone.map(()=>.05),tone.map((v,i)=>i===82?NaN:v)]){
  assert.throws(()=>K.prepare(line,bed,0));
}
assert.throws(()=>K.prepare(tone,bed,-12));
const ticks=Array.from({length:1000},(_,i)=>[i,i*6000000,i>=221||i<200?2:i===202?0:1,i===10?2:0,.125]);
const info={schema:1,scene:'kitchen_mix',engine:'onnxruntime',first:0,blocks:1000,
  event:{kind:'kill',ns:1199500000},ticks};
const x=new Float32Array(192000).fill(.125);
let result=K.inspect(info,x);
assert.deepEqual([result.start,result.back,result.at,result.small,result.raw,result.overrides],[200,221,1199.5,20,1,1]);
ticks.splice(280,0,[279,279*6000000+1000,2,0,.125]);
assert.equal(K.inspect(info,x).holds,1);
info.event.ns=279*6000000+10;
assert.equal(K.inspect(info,x).at,279*6);
info.event.ns=1;
assert.equal(K.inspect(info,x).start,null);
for(const change of [{first:1},{event:{kind:'pause',ns:123}},{scene:'kitchen'},
  {engine:'neon-speech'},{ticks:ticks.slice(0,-1)}])assert.throws(()=>K.inspect({...info,...change},x));
for(const [index,bad] of [[0,8],[1,-1],[2,3],[3,8],[4,.12]]){
  const orig=ticks[501][index];
  ticks[501][index]=bad;assert.throws(()=>K.inspect(info,x));ticks[501][index]=orig;
}
x[0]=.2;assert.throws(()=>K.inspect(info,x));
console.log('PASS centered input, level differences, RMS, delay, zero output, held clock, replacement attribution and corrupt data.');
