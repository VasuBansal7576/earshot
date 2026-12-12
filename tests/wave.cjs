// The 16 kHz path is independent of the operating system and browser decoder.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
global.window=global;
require('../site/listen/audio.js');
const {decode}=EarshotAudio;
function voice(ch=2,n=9600){
  const bytes=Buffer.alloc(54+n*ch*2);
  bytes.write('RIFF');bytes.writeUInt32LE(bytes.length-8,4);bytes.write('WAVEfmt ',8);
  bytes.writeUInt32LE(16,16);
  for(const [off,v] of [[20,1],[22,ch],[32,2*ch],[34,16]])bytes.writeUInt16LE(v,off);
  bytes.writeUInt32LE(16000,24);bytes.writeUInt32LE(32000*ch,28);
  bytes.write('JUNK',36);bytes.writeUInt32LE(1,40);bytes[44]=8;
  bytes.write('data',46);bytes.writeUInt32LE(n*ch*2,50);
  for(let i=0;i<n*ch;i++)bytes.writeUInt16LE((10007*i+32767)&65535,54+2*i);
  return bytes;
}
(async()=>{
  const b=voice(2,96*350);
  const x=await decode(new Blob([b]),3);
  assert.equal(x.length,96*700);
  for(let i=0;i<x.length;++i)assert.equal(x[i],b.readInt16LE(54+i*2)/32768);
  const y=await decode(new Blob([b]),.75,false);
  assert.equal(y.length,12000);
  for(let i=0;i<y.length;++i)assert.equal(y[i],(x[2*i]+x[2*i+1])/2);
  const mono=await decode(new Blob([voice(1,9641)]),1);
  assert.equal(mono.length,19200);
  for(let i=0;i<mono.length;i+=2)assert.equal(mono[i],mono[i+1]);
  const stereo=fs.readFileSync('site/listen/kitchen.wav');
  const z=await decode(new Blob([stereo]),6);
  assert.equal(z.length,192000);
  const off=stereo.indexOf('data')+8;
  for(let i=0;i<z.length;i++)assert.equal(z[i],stereo.readFloatLE(off+4*i));
  await assert.rejects(decode(new Blob([b.subarray(0,-1)]),3),/damaged/);
  for(const at of [4,16,28,32,40,50]){
    const bad=Buffer.from(b);
    if(at===32)bad.writeUInt16LE(1,at);
    else bad.writeUInt32LE(0xffffffff,at);
    await assert.rejects(decode(new Blob([bad]),3),/damaged/);
  }
  for(const n of [NaN,Infinity,-Infinity]){
    const bad=Buffer.from(stereo);
    bad.writeFloatLE(n,off+128);
    await assert.rejects(decode(new Blob([bad]),3),/damaged/);
  }
  await assert.rejects(decode(new Blob([voice(2,96)]),1),/at least/);
  // Exercise fallback for other rates without a device or real decoder.
  let uses=0;
  global.OfflineAudioContext=class{
    async decodeAudioData(){
      ++uses;
      return {numberOfChannels:1,length:9600,getChannelData:()=>new Float32Array(9600).fill(.5)};
    }
  };
  b.writeUInt32LE(44100,24);
  assert((await decode(new Blob([b]),1)).every(x=>x===.5)&&uses===1);
  console.log('PASS 65,536 signed PCM values, odd chunk, mono and stereo, float WAV, rate fallback and ten malformed inputs.');
})().catch(e=>{console.error(e);process.exitCode=1});
