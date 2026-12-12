/* Replay packet clocks without a device. The first three comparators are
 * unchanged instances of the sealed worklet. No guest API or personal audio. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const {createHash}=require('node:crypto');
const {gunzipSync}=require('node:zlib');
const {Processor,simulate,jitter}=require('./playout.cjs');
const {load}=require('./return_clock.cjs');
const sha=b=>createHash('sha256').update(b).digest('hex');
const core=fs.readFileSync('site/listen/pcm-worklet.js');
const extra=fs.readFileSync('web/gradual/extension.js');
assert.equal(sha(core),'874bd3c24f4e6578cd1483ca4ee67dd9204e5b93ef9f021ddd3e4603ca99a961');
global.EarshotMonitor=Processor;
let Variant;
global.registerProcessor=(name,candidate)=>{
  assert.equal(name,'earshot-gradual');
  Variant=candidate;
};
require('../web/gradual/extension.js');
assert.ok(Variant.prototype instanceof Processor);
function option(base,ms){
  return class extends base{
    constructor(o){
      super({processorOptions:{...o.processorOptions,reserve:true,reserveMs:ms}});
    }
  };
}
const choices={short:option(Processor,120),reserve:option(Processor,480),
               deep:option(Processor,720),gradual:option(Variant,120)};
function controls(){
  for(const args of [{mic:true,reserve:true},{mic:true,adaptive:false,reserve:true},
                     {mic:false,adaptive:false,reserve:true},{mic:false,reserve:false}]){
    const processorOptions={adaptive:true,...args};
    const a=new Processor({processorOptions}),b=new Variant({processorOptions});
    assert.equal(b.reserve,false);
    assert.equal(b.capacity,4096);
    for(let i=0;i<100;i++){
      a.tune(320+i);b.tune(320+i);
      assert.equal(a.speed,b.speed);assert.equal(a.target,b.target);
    }
  }
  for(const ppm of [-1800,0,1800]){
    const arrivals=jitter(60000,ppm);
    const r=simulate(arrivals,true,true,choices.gradual);
    assert.ok(Math.abs(r.first_ms-120)<=16);
    assert.equal(r.under+r.over+r.discarded_frames,0);
    assert.ok(r.last_queue_ms>310&&r.last_queue_ms<750);
    assert.ok(r.peak<=.501188&&r.at_rate_bound_s>100);
  }
  const stalled=(index,blocks)=>{
    const times=jitter(57000,0);
    for(let i=index;i<index+blocks;i++)times[i]=times[index+blocks];
    return times;
  };
  const early=stalled(1000,100),late=stalled(54000,100);
  const miss=simulate(early,true,false,choices.gradual);
  assert.equal(miss.under,1);assert.ok(miss.rebuffer_ms>=470);
  assert.equal(simulate(early,true,false,choices.deep).under,0);
  assert.equal(simulate(late,true,false,choices.gradual).under,0);
  assert.equal(simulate(late,true,false,choices.short).under,1);
  assert.equal(simulate(stalled(54000,160),true,false,choices.gradual).under,1);
  const all=jitter(5000,0).fill(0,0,300);
  assert.ok(simulate(all,true,false,choices.gradual).discarded_frames>0);
  console.log('PASS unchanged mic and defaults, three clock offsets, early and late stalls, overflow, stereo and erasure');
}

function readBrowser(path){
  const raw=fs.readFileSync(path);
  const data=JSON.parse(gunzipSync(raw,{maxOutputLength:128*1024**2}));
  const timestamps=new Float64Array(1000000);
  let n=0,us=0;
  for(const entry of data.batches){
    assert.equal(entry.start,n);
    for(const dt of entry.deltas){
      assert.ok(Number.isSafeInteger(dt)&&dt>=0);
      us+=dt;
      if(n<timestamps.length)timestamps[n]=us/1000;
      n++;
    }
  }
  assert.equal(n,1000256);
  assert.equal(us,data.browser.elapsed_us);
  return {timestamps,archive_sha256:sha(raw)};
}
function compare(times){
  const result={};
  for(const [name,Trial] of Object.entries(choices)){
    const starved=[];
    class Measured extends Trial{
      dry(){starved.push(currentFrame/16);super.dry()}
    }
    const run=simulate(times,true,false,Measured);
    assert.equal(run.under,starved.length);
    const {first_ms,over,under,rebuffer_ms,discarded_frames,last_queue_ms}=run;
    // Counting delivered packets without the unconsumed tail overstates coverage.
    const consumed=96*run.blocks-16*last_queue_ms-discarded_frames;
    assert.ok(Number.isInteger(consumed)&&consumed>0);
    result[name]={startup_ms:first_ms,interruptions:under,waiting_ms:rebuffer_ms,
      startup_plus_waiting_ms:first_ms+rebuffer_ms,overflow:over,discarded_frames,
      queue_p01_p50_p95_p99_max_ms:run.queue_p01_p50_p95_p99_max_ms,
      last_queue_ms,consumed_frames:consumed,at_rate_bound_s:run.at_rate_bound_s,
      first_dry_callback_ms:starved[0]??null,longest_wait_ms:Math.max(0,...run.waits_ms)};
  }
  return result;
}
function criteria({short,deep,gradual:g}){
  return {start:Math.abs(g.startup_ms-short.startup_ms)<=16,
    complete:!g.overflow&&!g.discarded_frames,
    interruptions:g.interruptions<=deep.interruptions,
    waiting:g.waiting_ms<=deep.waiting_ms,
    median:g.queue_p01_p50_p95_p99_max_ms[1]<=deep.queue_p01_p50_p95_p99_max_ms[1]+16};
}
if(require.main===module){
  const [op,file]=process.argv.slice(2);
  if(op==='--controls'){controls();return}
  assert.ok(op==='--host'||op==='--browser');
  const info=op==='--host'?load(file):readBrowser(file),ts=info.timestamps;
  assert.equal(ts.length,1000000);assert.equal(ts[0],0);
  assert.ok(ts.at(-1)>5000000&&ts.at(-1)<9000000);
  const first=compare(ts.subarray(0,5000)),full=compare(ts);
  const results={worklet:sha(core),variant:sha(extra),archive:info.archive_sha256,
    blocks:ts.length,elapsed_ms:ts.at(-1),first,full,criteria:criteria(full)};
  if(op==='--host')results.clock=info.input_sha256;
  process.stdout.write(JSON.stringify(results)+'\n');
}
