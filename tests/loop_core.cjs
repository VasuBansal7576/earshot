'use strict';

const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {demo,stimulus,analyze,pilot,rate}=require('../site/listen/loop-core.js');
const registered={};
class Processor{
  constructor(){
    this.messages=[];
    this.port={postMessage:value=>this.messages.push(value)};
  }
}
vm.runInNewContext(fs.readFileSync('site/listen/loop-worklet.js','utf8'),{
  AudioWorkletProcessor:Processor,sampleRate:rate,registerProcessor:(k,v)=>registered[k]=v
});
function gate(samples,options={}){
  const processor=new registered['earshot-marker-gate']({processorOptions:{pilot:pilot()}});
  const response=new Float32Array(samples.length);
  const side=new Float32Array(samples.length);
  response.fill(1);side.fill(1);
  for(let i=0;i<samples.length;i+=128){
    const l=samples.subarray(i,i+128);
    const right=options.stereo?l.map(x=>-x):undefined;
    assert.ok(processor.process([[l,right]],[[response.subarray(i,i+128),side.subarray(i,i+128)]]));
  }
  assert.deepEqual(side,options.stereo?response.map(v=>-v||0):response);
  assert.ok(response.every(v=>Math.abs(v)<=.04500001));
  processor.port.onmessage({data:'close'});
  assert.equal(processor.process([],[]),false);
  return {output:response,marks:processor.messages.length};
}
const up=stimulus(false),full=stimulus(),wav=fs.readFileSync('site/listen/markers.wav');
assert.equal(wav.length,44+2*up.length);
assert.ok(up.every((v,i)=>Math.abs(v-wav.readInt16LE(44+i*2)/32768)<1/32768));

function gateTrials(){
  const plain=gate(up);
  assert.equal(plain.marks,0);assert.ok(!plain.output.some(Boolean));
  const {output,marks}=gate(full);
  assert.equal(marks,6);
  for(let i=0;i<output.length;i++){
    if(!up[i])assert.equal(output[i],0);
    else assert.ok(Math.abs(output[i]-up[i])<.000002,'Sample moved at '+i);
  }
  // Low-pass, polarity inversion, steady noise and stereo inversion.
  let seed=867;
  const room=full.map((v,i)=>{
    seed=Math.imul(1664525,seed)+1013904223|0;
    return -.36*(v*.67+.33*(full[i-1]||0))+.00032*seed/2147483648;
  });
  const tagged=gate(room,{stereo:true});
  assert.equal(tagged.marks,6);
  const passed=tagged.output.filter(x=>x!==0);
  assert.equal(passed.length,6*384);
  // More sounds and spurious signals cannot lift the six-window cap.
  const stress=new Float32Array(2*full.length);
  stress.set(full);stress.set(full,full.length);
  const extra=gate(stress);
  assert.equal(extra.marks,6);assert.ok(!extra.output.subarray(full.length).some(Boolean));
  const rapid=new Float32Array(rate*2);
  for(let i=0;i<rate;i+=2048)rapid.set(pilot(),i);
  assert.equal(gate(rapid).marks,1);
  const clutter=full.map((_,i)=>.12*Math.sin(2*Math.PI*440*i/rate)+.046*Math.sin(2*Math.PI*1250*i/rate));
  assert.equal(gate(clutter).marks,0);
  const recorder=new registered['earshot-marker-recorder']();
  const silent=new Float32Array(128);
  for(let j=0;j<2000;j++){
    if(!recorder.process([[full.subarray(1024,1152)]],[[silent]]))break;
  }
  assert.equal(recorder.messages.length,1);assert.equal(recorder.messages[0].length,Math.ceil(rate*13.3));
  assert.ok(!silent.some(Boolean));
  console.log('PASS marker timing, 24 ms aperture, cap, cooldown, stereo, reverse input, bounded capture, no mic monitor');
}
function pairs(){
  const control=analyze(demo(0),true);
  assert.equal(control.pairs,0);assert.equal(control.markers,6);
  for(const gap of [25,48.125,209,599.625]){
    const result=analyze(demo(gap));
    assert.equal(result.pairs,6);assert.equal(result.median_ms,gap);
  }
  const twoMissing=demo(62);
  twoMissing.fill(0,1*rate,3.2*rate);
  assert.equal(analyze(twoMissing).pairs,4);
  const altered=demo(100);
  altered.fill(0,rate+1600,rate+2000);
  altered.set(pilot().reverse(),rate+2320);
  assert.throws(()=>analyze(altered),/differ/);
  const extraEcho=demo(159);
  for(let i=0;i<full.length-4000;i++)extraEcho[i+4000]+=.2*up[i];
  assert.throws(()=>analyze(extraEcho),/multiple/);
  const clipping=demo(35);clipping.fill(1,0,25);
  const broken=demo(35);broken[4]=Infinity;
  const irregular=new Float32Array(rate*8);
  for(let i=0;i<5;i++)irregular.set(pilot().reverse(),i*21000+500);
  for(const [wave,stop,message] of [
    [clipping,false,/clipped/],[broken,false,/invalid/],[demo(120),true,/already/],
    [demo(0),false,/pairs/],[demo(22),false,/outside/],[demo(605),false,/outside/],
    [new Float32Array(16384),false,/recording/],[irregular,true,/Fewer/]
  ])assert.throws(()=>analyze(wave,stop),message);
  console.log('PASS matched filter on boundary cases, partial series, no return, timing variation, clipping and echoes');
}
gateTrials();
if(!process.argv.includes('--short'))pairs();
