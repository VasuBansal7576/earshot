'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const base=path.join(__dirname,'..');
require('../site/listen/front-core.js');
const file=fs.readFileSync(path.join(base,'site/listen/front.wasm'));
const mod=new WebAssembly.Module(file);
const {run,stereo,expand,mix,match}=SpatialFilter;
const size=96*2000,x=new Float32Array(size*2);
for(let i=0;i<size;i++){
  x[i*2]=.12*Math.sin(i*.102)+.07*Math.sin(i*.375);
  x[i*2+1]=.12*Math.sin(i*.102)+.03*Math.cos(i*.375);
}
for(const m of [0,1,-1,.2]){
  const one=x.slice();
  for(let i=0;i<size;i++)one[2*i+1]=m*one[2*i];
  assert.throws(()=>stereo(one),/two different/);
}
assert.throws(()=>stereo(x.subarray(1)),/complete/);
assert.throws(()=>stereo(new Float32Array(960192)),/complete/);
for(const v of [NaN,Infinity,-Infinity,1.01,-1.1]){
  const bad=x.slice();bad[250]=v;
  assert.throws(()=>run(mod,bad),/Invalid stereo/);
}
const {voice,strength}=run(mod,x);
assert.equal(voice.length,size);assert.equal(strength.length,2000);
assert.deepEqual(run(mod,x).voice,voice);
const call=data=>spawnSync(path.join(base,'direction/out/front-host'),['stream'],{input:Buffer.from(data.buffer,data.byteOffset,data.byteLength),maxBuffer:8*1024*1024});
const native=call(x);
assert.equal(native.status,0,String(native.stderr));
const samples=new Float32Array(native.stdout.buffer,native.stdout.byteOffset,native.stdout.byteLength/4);
let max=0,power=0,error=0;
for(let i=0;i<size;i++){
  const delta=samples[i]-voice[i];
  error+=delta*delta;power+=samples[i]**2;
  max=Math.max(max,Math.abs(delta));
}
assert.ok(max<1e-4&&10*Math.log10(power/error)>80);
const duplicate=x.slice();
for(let i=0;i<size;i++)duplicate[2*i+1]=duplicate[2*i];
const mono=call(duplicate);
assert.equal(mono.status,0);
for(let i=0;i<size;i++)assert.ok(Math.abs(mono.stdout.readFloatLE(i*4)-(i<64?0:duplicate[(i-64)*2]))<1e-6);
const zero=call(new Float32Array(192*4));
assert.equal(zero.status,0);
assert.equal(zero.stdout.length,96*4*4);
for(let i=0;i<zero.stdout.length;i+=4)assert.equal(Math.abs(zero.stdout.readFloatLE(i)),0);
assert.equal(call(x.subarray(0,190)).status,4);
const nan=x.slice(0,192);nan[0]=NaN;
assert.equal(call(nan).status,5);
const n=size-64,raw=x.subarray(0,n*2),front=expand(voice,n,64);
assert.deepEqual(mix(raw,front,0),front);
assert.deepEqual(mix(raw,front,1),raw);
assert.throws(()=>mix(raw,front,1.1));
assert.throws(()=>match([raw,new Float32Array(n*2)]));
const y=match([raw,front]);
const energy=x=>x.reduce((a,v)=>a+v*v,0);
assert.ok(Math.abs(energy(y[0])/energy(y[1])-1)<1e-6);
assert.ok(y.every(x=>x.every(v=>Math.abs(v)<=.490001)));
console.log('PASS 2000 blocks, native vs browser max',max,'SNR',10*Math.log10(power/error),'dB. Mono bypass, silence, short read, reset, bounds and level matching.');
