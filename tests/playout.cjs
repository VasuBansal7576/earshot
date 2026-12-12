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
const args=process.argv.slice(2),legacy=args.includes('--baseline');
const packet=new Float32Array(192);
for(let i=0;i<96;i++){
  packet[2*i]=.32*Math.sin(2*Math.PI*6*i/96);
  packet[2*i+1]=-.5*packet[2*i];
}
function simulate(stamps,adaptive,quality=false){
  global.currentFrame=0;
  const p=new Processor({processorOptions:{mic:false,adaptive}});
  const pair=[new Float32Array(128),new Float32Array(128)];
  const inputs=[],outputs=[pair],evt={data:packet};
  let i=0,count=0,sq=0,peak=0,maxQueue=0,first=null;
  while(i<stamps.length){
    while(i<stamps.length&&stamps[i]<=currentFrame/16){p.port.onmessage(evt);i++}
    pair[0].fill(0);pair[1].fill(0);
    assert.equal(p.process(inputs,outputs),true);
    if(p.playing && first===null)first=currentFrame/16;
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
const report={method:'128 frames at 16 kHz, simulated AudioWorklet clock, one callback every 8 ms, no browser or hardware delay'};
function compare(stamps,key,quality=false) {
  const exact=simulate(stamps,false,quality);
  const adaptive=legacy?undefined:simulate(stamps,true,quality);
  report[key]={exact,adaptive};
  return {exact,adaptive};
}
if(args.includes('--timing')){
  const from=args[args.indexOf('--timing')+1];
  const limit=+(args[args.indexOf('--timing')+2]||1e6);
  assert.ok(Number.isInteger(limit)&&limit>0&&limit<=1000000);
  const times=new Float64Array(limit);
  const bytes=fs.readFileSync(from);
  let offset=bytes.indexOf(10)+1,base;
  assert.equal(bytes.toString('ascii',0,offset).trim(),'seq,host_send_ns,host_receive_ns,round_trip_ms');
  for(let i=0;i<limit;i++){
    const end=bytes.indexOf(10,offset);
    assert.ok(end>=0,'Short or unfinished timing row '+i);
    const row=bytes.toString('ascii',offset,end).split(',');
    assert.equal(+row[0],i);
    const ns=+row[2];
    assert.ok(Number.isSafeInteger(ns));
    base??=ns;
    times[i]=(ns-base)/1e6;
    assert.ok(i===0||times[i]>=times[i-1]);
    offset=end+1;
  }
  report.full_recording=offset===bytes.length;
  report.input_sha256=require('node:crypto').createHash('sha256').update(bytes.subarray(0,offset)).digest('hex');
  compare(times,'recorded');
}else{
  for(const ppm of [0,900,-900,1800,-1800]){
    const {exact,adaptive}=compare(jitter(20000,ppm),String(ppm)+'ppm',ppm===0||ppm===900);
    if(!legacy){
      assert.strictEqual(adaptive.under+adaptive.over,0,'watermark failed at '+ppm+' ppm '+JSON.stringify(adaptive));
      assert.ok(adaptive.first_ms<=40);
    }
    if(ppm>0)assert.ok(exact.under>0);
  }
  const stalled=jitter(3000,0).map((v,i)=>i>1100&&i<1130?6780:v);
  const result=compare(stalled,'stalled');
  assert.ok((result.adaptive||result.exact).under>0);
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
