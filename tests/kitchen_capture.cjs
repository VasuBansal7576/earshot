/* The cancel button can prevent a restart only before the marker. Drive
   both sides of that boundary, with no network, files or audio device. */
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const {getEventListeners}=require('node:events');
const sockets=[];
class Link{
  static OPEN=1;
  constructor(url){this.url=url;this.readyState=1;this.sent=[];sockets.push(this)}
  send(x){this.sent.push(x)}
  arrive(x){this.onmessage({data:x instanceof ArrayBuffer?x:JSON.stringify(x)})}
  close(){this.readyState=3}
}
const scene=new EventTarget(),window=new EventTarget();
scene.body={dataset:{local:'1'}};
const defaults={t:'stats',engine:'onnxruntime',g_voice_db:6,g_rest_db:-20,profile:'normal',
  preset:'cafe',ai_pid:101,ai_ready_pid:101,small_pid:51,small_ready_pid:51,horn:0,tracks:0,
  stopped_pid:0,action_serial:12,source_sessions:5,streaming:0};
const active={...defaults,streaming:1,source_sessions:6};
const location={protocol:'http:',hostname:'127.0.0.1',host:'127.0.0.1:43637'};
const scope=vm.createContext({Float32Array,ArrayBuffer,DataView,WebSocket:Link,window,document:scene,
  location,setTimeout,clearTimeout});
for(const file of ['core','capture'])vm.runInContext(fs.readFileSync('site/listen/kitchen-'+file+'.js','utf8'),scope);
const room=new Float32Array(192000).fill(.25);
const init={can_inspect:true,source:'recording',loop_frames:96000,frames:96,rate:16000};
const request={t:'chaos',action:'kill_ai'};
function packet(position){
  const buf=new ArrayBuffer(8+192*8);
  new DataView(buf).setUint32(0,position,true);
  const samples=new Float32Array(buf,8);samples.fill(.25,0,192);samples.fill(-.125,192);
  return buf;
}
function start(){
  sockets.length=0;
  const controller=new AbortController();
  const promise=scope.kitchenCapture(room,200,{signal:controller.signal});
  assert.equal(sockets.length,1);
  const control=sockets[0];control.arrive(defaults);
  const audio=sockets[1];
  assert.equal(audio.url,'ws://'+location.host+'/listen?source=recording&take=kitchen');
  audio.onopen();assert.deepEqual(audio.sent,[room]);
  audio.arrive(init);
  control.arrive(active);
  for(let i=0;i<199;i++)audio.arrive(packet(i));
  assert.deepEqual(control.sent,[]);
  return {control,audio,controller,promise};
}
function clean({control,audio,controller},sent){
  assert.deepEqual(control.sent.map(s=>JSON.parse(s)),sent?[request]:[]);
  assert.equal(control.readyState,3);
  assert.equal(audio.readyState,3);
  assert.equal(getEventListeners(window,'pagehide').length,0);
  assert.equal(getEventListeners(scene,'visibilitychange').length,0);
  assert.equal(getEventListeners(controller.signal,'abort').length,0);
}
(async()=>{
  scene.hidden=true;
  await assert.rejects(scope.kitchenCapture(room,200),/Start a new/);
  scene.hidden=false;
  for(const mark of [-1,1,149,831,NaN,200.4])await assert.rejects(scope.kitchenCapture(room,mark));
  location.hostname='example.com';await assert.rejects(scope.kitchenCapture(room,200));location.hostname='127.0.0.1';
  assert.deepEqual(sockets,[]);
  for(const change of [{action_serial:13},{source_sessions:7},{ai_pid:102},{tracks:1},{horn:1},
    {streaming:0},{g_voice_db:5},{small_pid:100},{small_ready_pid:0},{profile:'mild'}]){
    const run=start();run.control.arrive({...active,...change});
    if(run.audio.onmessage)run.audio.arrive(packet(199));
    await assert.rejects(run.promise);clean(run,false);
  }
  for(const reason of ['cancel','hidden','leave','duplicate','bad','before-order','audio-failed','control-disconnect']){
    const run=start(),{audio,controller}=run;
    switch(reason){
      case 'cancel':controller.abort();break;
      case 'hidden':
        scene.hidden=true;scene.dispatchEvent(new Event('visibilitychange'));scene.hidden=false;break;
      case 'leave':window.dispatchEvent(new Event('pagehide'));break;
      case 'duplicate':audio.arrive(packet(198));break;
      case 'audio-failed':audio.onerror();break;
      case 'control-disconnect':run.control.onclose();break;
      case 'bad':{
        const p=packet(199);new Float32Array(p,8)[50]=.125;audio.arrive(p);break;
      }
      case 'before-order':audio.arrive(packet(200));break;
    }
    await assert.rejects(run.promise);clean(run,false);
  }
  {
    const run=start();run.audio.arrive(packet(199));run.controller.abort();
    await assert.rejects(run.promise,/already been requested/);clean(run,true);
  }
  {
    const run=start(),{audio,control}=run;
    audio.arrive(packet(199));
    control.arrive({...active,action_serial:13,ai_pid:201,ai_ready_pid:201});
    for(let i=200;i<1004;i++)audio.arrive(packet(i));
    assert.deepEqual(audio.sent,[room,'inspect 1000']);
    const ticks=Array.from({length:1000},(_,i)=>[i,i*6000000,i>=200&&i<218?1:2,0,.125]);
    audio.arrive({replacement:{old:101,new:201,serial:13},take:{schema:1,scene:'kitchen_mix',engine:'onnxruntime',
      first:0,blocks:1000,ticks,event:{kind:'kill',ns:1197000000}}});
    const value=await run.promise;clean(run,true);
    assert.ok(value.verified&&value.proof.at===1197&&value.proof.small===18&&value.pcm.every(x=>x===-.125));
  }
  console.log('PASS local capture interlocks, cancellation before and after the marker, changed sessions, packet order, switch, and cleanup.');
})().catch(e=>{console.error(e);process.exitCode=1});
