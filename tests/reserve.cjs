/* Replay recorded return clocks unchanged through the actual two worklet modes.
   Browser playback never participates in the 18 QNX acceptance tests. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const clock = require('./return_clock.cjs');
const {Processor, simulate, jitter} = require('./playout.cjs');
const base = 'docs/evidence/field';
const sha = data => createHash('sha256').update(data).digest('hex');
const read = p => JSON.parse(fs.readFileSync(p));
const make = processorOptions => new Processor({processorOptions});
const pair = () => [[new Float32Array(128), new Float32Array(128)]];
const wrap = (p,x) => p.port.onmessage({data:x});

class Recording extends Processor {
  constructor(o) {
    super({processorOptions:{...o.processorOptions,reserve:true}});
    assert.ok(this.reserve);
  }
}

function controls() {
  global.currentFrame=0;
  for(const flags of [
    {mic:true,adaptive:true,reserve:true},
    {mic:false,adaptive:false,reserve:true},
    {mic:false,adaptive:true,reserve:'yes'},
    {mic:false,adaptive:true}
  ]) {
    const q=make(flags);
    assert.equal(q.target,480);
    assert.equal(q.capacity,4096);
    assert.equal(q.reserve,false);
  }
  const p=new Recording({processorOptions:{mic:false,adaptive:true}});
  assert.equal(p.capacity,16384);
  const sample=n=>((n%739)-300)*.00065;
  let index=0;
  function send(){
    const x=new Float32Array(192);
    for(let i=0;i<96;i++){
      x[2*i]=sample(index++);
      x[2*i+1]=-.25*x[2*i];
    }
    wrap(p,x);
  }
  for(let k=0;k<79;k++)send();
  p.process([],pair());
  assert.equal(p.playing,false);
  assert.equal(p.startupFrames,null);
  global.currentFrame+=128;
  send();
  const x=pair();
  p.process([],x);
  assert.equal(p.playing,true);
  assert.equal(p.startupFrames,128);
  assert.equal(p.target,7680);
  for(let i=0;i<128;i++){
    // The phase filter can ring at the very first edge.
    assert.ok(Math.abs(x[0][0][i]-sample(i))<(i<8?.004:.00002));
    assert.ok(Math.abs(x[0][1][i]+.25*x[0][0][i])<1e-7);
  }
  for(let i=0;i<600;i++){
    while(p.head-p.tail<7600)send();
    p.process([],x);
    currentFrame+=128;
    assert.equal(p.target,7680);
    assert.equal(p.under+p.over,0);
    for(let k=0;k<128;k++)assert.ok(Math.abs(x[0][1][k]+.25*x[0][0][k])<1e-7);
    for(let j=p.head-96;j<p.head;j++)
      assert.equal(p.fifo[(j&p.mask)*2],Math.fround(sample(j)));
  }
  assert.ok(p.head>5*p.capacity);
  for(let i=0;i<310;i++)send();
  assert.ok(p.over>0 && p.discarded>0 && p.head-p.tail>=p.target && p.head-p.tail<p.capacity);
  wrap(p,'close');
  const final=p.head;
  send();
  assert.equal(p.head,final);
  assert.ok(p.fifo.every(v=>v===0) && p.packet.every(v=>v===0));
  assert.equal(p.process([],x),false);
  for(const ppm of [-1800,0,1800]){
    const r=simulate(jitter(20000,ppm),true,true,Recording);
    assert.equal(r.under+r.over,0);
    assert.ok(r.first_ms>=464 && r.first_ms<=496);
  }
  // Delivery stalls long enough to exhaust even the extra reserve. All original
  // packets arrive, in order, and all missing callback frames must be counted.
  const pauses=jitter(5000,0);
  for(let i=1000;i<1110;i++)pauses[i]=pauses[1110];
  // The queued 480 ms play out during the 660 ms stall. With all held
  // packets delivered together, only the uncovered part is a silent wait.
  const burst=simulate(pauses,true,false,Recording);
  const remainder=110*6-80*6;
  assert.ok(burst.under===1 && Math.abs(burst.rebuffer_ms-remainder)<=16 &&
    burst.discarded_frames===0 && burst.over===0,JSON.stringify(burst));
  // If arrivals resume one at a time, the worklet must also refill before
  // playing again. This control should show the full shift, including refill.
  const shifted=jitter(5000,0);
  for(let i=1000;i<shifted.length;i++)shifted[i]+=660;
  const r=simulate(shifted,true,false,Recording);
  assert.ok(r.under===1 && r.rebuffer_ms>=600 && r.discarded_frames===0 && r.over===0,JSON.stringify(r));
  assert.ok(Math.abs(r.rebuffer_ms-660)<=16,JSON.stringify(r));
}

function question(timestamps,expected) {
  const adaptive=simulate(timestamps,true);
  if(expected)assert.deepEqual(adaptive,expected);
  const reserve=simulate(timestamps,true,false,Recording);
  const summary=v=>({
    blocks:v.blocks,
    startup_ms:v.first_ms,
    interruptions:v.under,
    waiting_ms:v.rebuffer_ms,
    startup_plus_waiting_ms:v.first_ms+v.rebuffer_ms,
    overflow:v.over,
    discarded_frames:v.discarded_frames,
    queue_p01_p50_p95_p99_max_ms:v.queue_p01_p50_p95_p99_max_ms,
    at_rate_bound_s:v.at_rate_bound_s
  });
  return {adaptive:summary(adaptive),reserve:summary(reserve)};
}

function analyze(recording) {
  const folder=path.join(base,recording);
  const trace=clock.load(path.join(folder,'returns.ns.gz'));
  const reference=read(path.join(folder,'playout.json'));
  const e=read(path.join(folder,'endurance.json'));
  assert.equal(trace.input_sha256,e.host_delivery.timing_sha256);
  assert.equal(trace.archive_sha256,reference.archive_sha256);
  assert.equal(trace.timestamps.length,1000000);
  const result={clock_sha256:trace.input_sha256,
    first_30s:question(trace.timestamps.subarray(0,5000)),
    full:question(trace.timestamps,reference.recorded.adaptive)};
  console.log(recording,result.full.reserve.interruptions,'interruptions,',
    result.full.reserve.waiting_ms,'ms waiting after start,',
    result.full.reserve.startup_ms,'ms startup');
  return result;
}

if(require.main===module){
  controls();
  const mode=process.argv[2];
  if(mode==='--controls'){
    console.log('Recording reserve controls passed');
  } else if(mode==='--qualification'){
    const file=process.argv[3];
    const q=clock.fromCsv(fs.readFileSync(file),1000000);
    assert.equal(q.full_recording,true);
    const result={clock_sha256:q.input_sha256,first_30s:question(q.timestamps.subarray(0,5000)),
        full:question(q.timestamps)};
    console.log(JSON.stringify(result,null,2));
  } else {
    assert.ok(['--publish','--check'].includes(mode));
    const file=path.join(base,'reserve.json');
    const record={
      method:'128 frames at 16 kHz, first callback aligned to first return. Stop at last packet, before draining queue. Simulated playback. No device.',
      worklet_sha256:sha(fs.readFileSync('site/listen/pcm-worklet.js')),
      reserve_frames:7680,soak:analyze('soak'),quiet:analyze('quiet')
    };
    if(mode==='--publish')fs.writeFileSync(file,JSON.stringify(record,null,2)+'\n',{flag:'wx'});
    assert.deepEqual(record,read(file));
    console.log('Verified both complete return clocks and short excerpts');
  }
}
