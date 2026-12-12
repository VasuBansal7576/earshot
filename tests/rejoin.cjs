/* Run the browser processor unchanged, including its real ring buffer. No devices. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const RATE=16000, REPEAT=32000, CATCH=160000, SPAN=REPEAT+CATCH;
let Rejoin;
globalThis.AudioWorkletProcessor=class {
  constructor(){
    this.log=[];
    this.port={postMessage:data=>this.log.push(data)};
  }
  send(data){this.port.onmessage({data})}
};
globalThis.sampleRate=RATE;
globalThis.registerProcessor=(key,ctor)=>{assert.equal(key,'earshot-rejoin');Rejoin=ctor};
require('../site/listen/rejoin-worklet.js');
const make=()=>new Rejoin({processorOptions:{recording:true}});
const pair=n=>[new Float32Array(n),new Float32Array(n)];
const peak=x=>x.reduce((m,v)=>Math.max(m,Math.abs(v)),0);
const folder=process.argv[2];

function run(w,src,n,chunk=128){
  const result=pair(n),offset=w.head;
  for(let i=0;i<n;i+=chunk){
    const end=Math.min(i+chunk,n);
    const input=src.map(a=>a.subarray(offset+i,offset+end));
    const output=result.map(a=>a.subarray(i,end));
    assert(w.process([input],[output]));
    assert.equal(w.head,offset+end);
  }
  return result;
}

function full(src,at,chunk=128) {
  const w=make(), before=src.map(x=>x.slice());
  assert.deepEqual(run(w,src,at,chunk),src.map(x=>x.slice(0,at)));
  assert(w.ready);
  const jumps=[],step=w.step.bind(w);
  w.step=n=>{
    const d=step(n);
    assert(Number.isInteger(d)&&d>=0&&d<=Math.min(w.lag,288));
    assert(Math.abs((w.lag-d)-n*64)<=112);
    jumps.push(d);
    return d;
  };
  w.send('again');
  w.send('again');  // A second message cannot restart a repeat.
  const result=run(w,src,SPAN+3000,chunk);
  assert.equal(jumps.length,500);
  assert.equal(jumps.reduce((a,b)=>a+b),REPEAT);
  assert.equal(w.log.map(r=>r.state).filter(s=>s==='catch').length,50);
  assert.equal(w.log.filter(r=>r.state==='repeat').length,1);
  assert.equal(w.log.at(-1).state,'current');
  assert.equal(w.log.at(-1).at,at+SPAN-1);
  assert.equal(w.position,-1);
  for(let ch=0;ch<2;ch++){
    const x=src[ch],y=result[ch];
    assert.equal(y[0],x[at]);
    assert.deepEqual(y.slice(79,REPEAT),x.slice(at-REPEAT+79,at));
    assert.deepEqual(y.slice(SPAN-1),x.slice(at+SPAN-1,at+SPAN+3000));
    assert(peak(y)<=peak(x));
    let p=at;
    for(const [idx,d] of jumps.entries()){
      const start=REPEAT+idx*320;
      assert.equal(y[start],x[p]);
      for(const i of [20,120,160,240,319]){
        const scale=Math.fround(.5-.5*Math.cos(Math.PI*i/319));
        const value=Math.fround(x[p+i]+(x[p+i+d]-x[p+i])*scale);
        assert.equal(y[start+i],value);
      }
      p+=d+320;
    }
    assert.equal(p,at+SPAN);
  }
  assert.deepEqual(src,before);
  assert.deepEqual(w.log.map(x=>x.state).slice(0,3),['ready','repeat','catch']);
  const delay=w.log.filter(x=>x.state==='catch').map(x=>x.delay);
  assert(delay.every((d,i)=>Math.abs(d-(500-10*i)*64)<=112));
  w.send('again');
  assert.equal(w.position,0);
  w.send('close');
  assert(!w.left.some(Boolean)&&!w.right.some(Boolean)&&!w.ready);
  assert.equal(w.process([[]],[pair(128)]),false);
  return result;
}

function transitions(){
  assert.throws(()=>new Rejoin({processorOptions:{recording:false}}));
  sampleRate=48000;
  assert.throws(make);
  sampleRate=RATE;
  const silent=make();
  run(silent,[],48000);
  silent.send('again');
  assert.equal(silent.position,-1);
  assert(!silent.ready);
  const partial=make(),src=pair(350000);
  for(let i=0;i<src[0].length;i++){
    src[0][i]=Math.sin(i*.93+.5)*.34;
    src[1][i]=(i%211)/900-.13;
  }
  run(partial,src,REPEAT-1);
  partial.send('again');
  assert.equal(partial.position,-1);
  run(partial,src,1);
  assert(partial.ready);
  for(const t of [0,1,61,30311,REPEAT,REPEAT+299,80000,SPAN-200,SPAN-1]){
    const w=make();
    run(w,src,33000);
    w.send('again');
    run(w,src,t,61);
    w.send('now');
    const start=w.head;
    const out=run(w,src,1064,65);
    assert.equal(w.position,-1);
    assert.equal(w.lag,0);
    for(let c=0;c<2;c++)assert.deepEqual(out[c].slice(79),src[c].slice(start+79,start+1064));
    w.send('close');
  }
  for(const [n,size] of [[32000,128],[32767,59],[65536,512],[100333,157]])full(src,n,size);
  const mono=make(),input=src[1].slice(0,128);
  assert.deepEqual(run(mono,[input],128),[input,input]);
  const ragged=pair(128);
  const incomplete=make();
  incomplete.process([[new Float32Array([.5,NaN,-1]),new Float32Array([Infinity])]], [ragged]);
  assert.deepEqual(Array.from(ragged[0].slice(0,4)),[.5,0,-1,0]);
  assert(!ragged[1].some(v=>v!==0));
  console.log('PASS ring wrap, both channels, five-millisecond fade, 500 joins, bounds, recovery, cancellation, clear and exclusion.');
}

transitions();
if(folder){
  for(const [i,hz] of [80,100,120,160,220,261.6256,392,440,1000].entries()){
    const l=Float32Array.from({length:236000},(_,j)=>.33*Math.cos(2*Math.PI*j*hz/RATE));
    const r=Float32Array.from(l,x=>-x);
    const [a,b]=full([l,r],40012+i);
    assert(a.every((x,k)=>x===-b[k]));
    fs.writeFileSync(path.join(folder,i+'.f32'),a.subarray(REPEAT,SPAN),{flag:'wx'});
  }
  const raw=fs.readFileSync(path.join(folder,'phrase'));
  assert.equal(raw.length,320000*8);
  const audio=new Float32Array(raw.buffer,raw.byteOffset,raw.length/4);
  const [a,b]=full([audio.subarray(0,320000),audio.subarray(320000)],68000);
  fs.writeFileSync(path.join(folder,'render'),Buffer.concat([Buffer.from(a.buffer),Buffer.from(b.buffer)]),{flag:'wx'});
  const train=pair(245000);
  for(let i=0;i<train[0].length;i+=4000){
    train[0].fill(.4,i,i+800);
    train[1].fill(.2,i,i+800);
  }
  const out=full(train,47360);
  assert.equal(out[0].slice(REPEAT,SPAN).filter((v,i,a)=>v>.01&&(!i||a[i-1]<=.01)).length,48);
}
