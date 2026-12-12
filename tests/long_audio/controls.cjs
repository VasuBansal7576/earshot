'use strict';
const fs = require('node:fs'), path=require('node:path'), assert=require('node:assert/strict');
const vm=require('node:vm');
const types={},context=vm.createContext({
  sampleRate:16000,currentFrame:0,Float32Array,Float64Array,
  AudioWorkletProcessor:class {
    constructor(){this.port={postMessage:stats=>{this.stats=stats}};}
  },
  registerProcessor:(name,ctor)=>types[name]=ctor,
});
for(const file of ['../../site/listen/pcm-worklet.js','observer.js']){
  vm.runInContext(fs.readFileSync(path.join(__dirname,file),'utf8'),context);
}
const newObserver=()=>new types['earshot-observer']();
const send=(p,data)=>p.port.onmessage({data});
const pair=()=>[new Float32Array(128),new Float32Array(128)];
const snap=p=>{send(p,'snapshot');return p.stats;};
{
  const o=newObserver();
  let a=pair(),b=pair();
  o.process([a],[b]);context.currentFrame+=128;
  a[1][78]=.2;
  o.process([a],[b]);context.currentFrame+=128;
  assert.equal(b[1][78],a[1][78]);
  a=pair();a[0][60]=.25;
  o.process([a],[b]);context.currentFrame+=128;
  const s=snap(o);
  assert.equal(s.leading,206);
  assert.equal(s.first,206);
  assert.equal(s.longest,109);
  assert.equal(s.skipped,0);
  assert.equal(s.invalid,0);
  assert.equal(s.peak,.25);
  context.currentFrame+=128;
  a[1][11]=NaN;
  o.process([a],[b]);
  assert.equal(snap(o).skipped,1);
  assert.equal(snap(o).invalid,1);
}
function replay(hold,reserveMs){
  context.currentFrame=0;
  const o=newObserver(),m=new types['earshot-monitor']({processorOptions:{
    adaptive:true,reserve:!!reserveMs,reserveMs,mic:false}});
  const wave=new Float32Array(192).fill(.125);
  const input=pair(),output=pair();
  let n=0;
  for(let i=0;i<1200;i++){
    if(!hold||i<360||i>=391){
      while(n*96<=context.currentFrame){send(m,wave);n++;}
    }
    // Web Audio supplies a silent output buffer on every callback.
    for(const x of input)x.fill(0);
    m.process([[]],[input]);
    o.process([input],[output]);
    for(let ch=0;ch<2;ch++)assert.deepEqual(input[ch],output[ch]);
    context.currentFrame+=128;
  }
  return {p:snap(m),o:snap(o)};
}
const a=replay(false,0),b=replay(true,0),c=replay(true,480);
assert.equal(a.p.under,0);assert.equal(a.o.longest,0);
assert.equal(b.p.under,1);assert.ok(b.p.gapFrames>2500);
assert.ok(b.o.longest>=2500);assert.ok(b.o.groups>20);
assert.equal(c.p.under,0);assert.equal(c.o.longest,0);
console.log('Verified an interrupted stream, both clocks, trailing and leading silence, nonfinite audio and buffered control.');
