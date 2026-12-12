/* AudioWorklet offline clock simulation. The host return times do not include
 * the browser, the sound card or Bluetooth. No output is sent to a device. */
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
global.sampleRate=16000;
global.currentFrame=0;
global.AudioWorkletProcessor=class{
  constructor(){this.port={postMessage:v=>{this.last=v instanceof Float32Array?v.slice():v}}}
};
let Processor;
global.registerProcessor=(name,Class)=>{assert.equal(name,'earshot-monitor');Processor=Class};
require(path.resolve('site/listen/pcm-worklet.js'));
const args=process.argv.slice(2);
const timeline=require('./return_clock.cjs');
const rateBound=.0025;
const options=k=>{assert.ok(args.includes(k));return args[args.indexOf(k)+1]};
// Preserve the original feedback law only in this control. Packet handling,
// coefficient table, interpolation, stereo alignment and 8 ms callback agree.
class Earlier extends Processor{
  tune(queued){
    if(this.target>480&&currentFrame-this.stable>30*sampleRate){
      this.target-=96;this.stable=currentFrame;
    }
    const error=queued-this.target-32;
    this.error+=.008*(error-this.error);
    this.speed=1+Math.max(-rateBound,Math.min(rateBound,this.error*.000018));
  }
  dry(){this.target=Math.min(96*10,this.target+96)}
  taper(){}
}
function percentiles(counts){
  const total=counts.reduce((n,v)=>n+v,0),result=[];
  let sum=0;
  for(let i=0;i<counts.length;i++){
    sum+=counts[i];
    while(total&&sum>=total*[.01,.5,.95,.99,1][result.length])result.push(i/16);
  }
  return result;
}
const packet=new Float32Array(192);
for(let i=0;i<96;i++){
  packet[2*i]=.32*Math.sin(2*Math.PI*6*i/96);
  packet[2*i+1]=-.5*packet[2*i];
}
function simulate(stamps,adaptive,quality=false,Monitor=Processor){
  global.currentFrame=0;
  const p=new Monitor({processorOptions:{mic:false,adaptive}});
  const pair=[new Float32Array(128),new Float32Array(128)];
  const inputs=[],outputs=[pair],evt={data:packet};
  let i=0,count=0,sq=0,peak=0,maxQueue=0,first=null,bound=0,worst=0;
  const waiting=[],hist=new Uint32Array(p.capacity+1);
  let dry=0;
  while(i<stamps.length){
    while(i<stamps.length&&stamps[i]<=currentFrame/16){p.port.onmessage(evt);i++}
    pair[0].fill(0);pair[1].fill(0);
    assert.equal(p.process(inputs,outputs),true);
    if(p.playing && first===null)first=currentFrame/16;
    if(first!==null){
      hist[p.head-p.tail]++;
      if(p.playing){
        if(p.gapFrames>dry){waiting.push((p.gapFrames-dry)/16);dry=p.gapFrames}
        const deviation=Math.abs(p.speed-1);
        if(deviation>.00249)bound++;
        worst=Math.max(worst,deviation);
      }
    }
    if(quality&&first!==null){
      for(let j=0;j<128;j++){
        const l=pair[0][j],r=pair[1][j];
        assert.ok(Math.abs(l+2*r)<.000001);
        peak=Math.max(peak,Math.abs(l));
        sq+=l*l;count++;
      }
    }
    maxQueue=Math.max(maxQueue,p.last?.queued||0);
    global.currentFrame+=128;
  }
  const result={blocks:i,under:p.under,over:p.over,first_ms:first,max_queue_ms:maxQueue/32,
      rebuffer_ms:p.gapFrames/16,discarded_frames:p.discarded};
  if(p.gapFrames>dry)waiting.push((p.gapFrames-dry)/16);
  assert.ok(worst<=rateBound+1e-12);
  assert.equal(waiting.reduce((a,b)=>a+b,0),result.rebuffer_ms);
  result.queue_p01_p50_p95_p99_max_ms=percentiles(hist);
  result.at_rate_bound_s=bound*.008;
  result.waits_ms=waiting;
  result.last_queue_ms=(p.head-p.tail)/16;
  if(quality){
    result.peak=peak;result.rms=Math.sqrt(sq/count);
    assert.ok(peak<=.501188&&peak>.30&&result.rms>.215&&result.rms<.233);
  }
  p.port.onmessage({data:'close'});
  assert.equal(p.process(inputs,outputs),false);
  assert.ok(p.fifo.every(x=>x===0));
  return result;
}
function jitter(n,ppm){
  const period=6*(1+ppm/1e6);
  // 128-frame callback phase plus deterministic transport jitter
  const a=[];for(let i=0;i<n;i++)a.push(i*period+1.9*Math.sin(i*.47)+2);
  return a;
}
module.exports={Processor,simulate,jitter};
if(require.main!==module)return;
const report={method:'128 frames at 16 kHz every 8 ms through the final arrival. Simulated callback phase starts at the first return. No device, browser or Bluetooth delay. Queue measured after each callback from playback start.'};
function compare(stamps,key,quality=false) {
  const exact=simulate(stamps,false,quality);
  const earlier=simulate(stamps,true,quality,Earlier);
  const adaptive=simulate(stamps,true,quality);
  report[key]={exact,earlier,adaptive};
  return report[key];
}
if(args.includes('--timing')||args.includes('--archive')){
  const file=args.includes('--archive');
  const clock=file?timeline.load(options('--archive')):
    timeline.fromCsv(fs.readFileSync(options('--timing')),+(args[args.indexOf('--timing')+2]||1e6));
  report.full_recording=clock.full_recording;
  report.input_sha256=clock.input_sha256;
  if(args.includes('--save')){
    assert.ok(!file);
    report.archive_sha256=timeline.save(options('--save'),clock);
  }else if(file){
    report.archive_sha256=clock.archive_sha256;
  }
  compare(clock.timestamps,'recorded');
  if(args.includes('--check')){
    const folder=path.dirname(options('--archive'));
    const ref=JSON.parse(fs.readFileSync(path.join(folder,'playout.json')));
    const input=JSON.parse(fs.readFileSync(path.join(folder,'endurance.json')));
    assert.equal(input.host_delivery.timing_sha256,report.input_sha256);
    assert.equal(clock.timestamps.length,input.blocks);
    assert.deepEqual(report,ref);
    console.log('Replayed',clock.timestamps.length,'returns at 8 ms per callback and matched all three policies in',folder);
    process.exit(0);
  }
}else{
  timeline.check();
  for(const ppm of [0,900,-900,1800,-1800]){
    const {exact,adaptive}=compare(jitter(20000,ppm),String(ppm)+'ppm',ppm===0||ppm===900);
    {
      assert.strictEqual(adaptive.under+adaptive.over,0,'watermark failed at '+ppm+' ppm '+JSON.stringify(adaptive));
      assert.ok(adaptive.first_ms<=40);
    }
    if(ppm>0)assert.ok(exact.under>0);
  }
  const stalled=jitter(3000,0).map((v,i)=>i>1100&&i<1130?6780:v);
  const result=compare(stalled,'stalled');
  assert.ok((result.adaptive||result.exact).under>0);
  // A stalled input must produce a real, counted wait. The last and first
  // 1 ms of adjacent played material may taper. Never manufacture audio.
  const stop=new Processor({processorOptions:{mic:false,adaptive:true}});
  const pair=[new Float32Array(128),new Float32Array(128)];
  const tick=()=>{
    pair.forEach(a=>a.fill(0));
    assert.equal(stop.process([],[pair]),true);
    currentFrame+=128;
    assert.ok(stop.target>=480&&stop.target<=768);
    assert.ok(pair[0].every((v,i)=>Number.isFinite(v)&&Math.abs(v)<=.501188&&pair[1][i]===v));
  };
  const send=()=>stop.port.onmessage({data:new Float32Array(192).fill(.25)});
  currentFrame=0;
  for(let i=0;i<5;i++)send();
  tick();tick();tick();tick();
  assert.equal(stop.under,1);
  assert.ok(stop.gapFrames>0&&stop.gapFrames<128);
  const end=128-stop.gapFrames;
  assert.ok(pair[0][end-1]===0&&pair[0][end-2]>0&&pair[0][end-2]<.025);
  tick();assert.ok(pair[0].every(v=>v===0));
  const paused=stop.gapFrames;
  while(stop.head-stop.tail<stop.target)send();
  tick();assert.ok(stop.playing&&stop.gapFrames===paused);
  assert.ok(pair[0][0]>.01&&pair[0][0]<.02&&pair[0][16]===.25);
  // The interpolation kernel can overshoot. Check the actual clamp at
  // moving, non-integer sample phases and an alternating full-scale edge.
  const alternating=new Float32Array(192);
  for(let j=0;j<96;j++)alternating[2*j]=alternating[2*j+1]=j%20<10?.5011872:-.5011872;
  let extremes=0;
  for(let i=0;i<120;i++){
    while(stop.head-stop.tail<850)stop.port.onmessage({data:alternating});
    tick();
    for(const value of pair[0])if(Math.abs(value)>.50118)extremes++;
  }
  assert.ok(extremes>1000&&stop.gapFrames===paused);
  // Backlogged browser callbacks must drop old frames and count them. A
  // closing session must ignore all late packets, including after wrap.
  for(const adaptive of [true,false]) {
    const p=new Processor({processorOptions:{mic:false,adaptive}});
    const push=data=>p.port.onmessage({data});
    push(new Float32Array(191));
    assert.equal(p.head,0);
    for(let i=0;i<100;i++)push(new Float32Array(192).fill(i*.004));
    assert.ok(p.over>0&&p.discarded>0);
    assert.equal(p.discarded+p.head-p.tail,9600);
    assert.ok(p.head-p.tail<4096);
    const outputs=[[new Float32Array(128),new Float32Array(128)]];
    const offset=p.tail;
    p.process([],outputs);
    assert.ok(Math.abs(outputs[0][0][0]-Math.floor(offset/96)*.004)<.000001);
    assert.ok(outputs[0][1].every((x,i)=>x===outputs[0][0][i]));
    push('close');push(packet);
    assert.ok(p.fifo.every(x=>x===0));
  }
  const mic=new Processor({processorOptions:{mic:true}});
  const x=new Float32Array(96).fill(.3);
  currentFrame=0;
  mic.port.postMessage=m=>{if(m instanceof Float32Array)mic.audio=m.slice()};
  mic.process([[x]],[[new Float32Array(128),new Float32Array(128)]]);
  assert.ok(mic.audio.length===192&&mic.audio.every(v=>v===x[0]));
}
console.log(JSON.stringify(report,null,2));
