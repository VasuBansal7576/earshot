/* An actual offline-device Chrome audio clock. No interception or injected stalls. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('playwright-core');

async function listen({count,observerSource}) {
  const audio=new AudioContext({sampleRate:16000,sinkId:{type:'none'},latencyHint:'interactive'});
  if(audio.sampleRate!==16000 || audio.sinkId?.type!=='none')throw Error('No silent 16 kHz clock');
  const out=audio.createGain();
  out.gain.value=0;
  out.connect(audio.destination);
  const url=URL.createObjectURL(new Blob([observerSource],{type:'text/javascript'}));
  const monitors={};
  let ws,watch,checkpoint;
  const timers=[];
  const hex=b=>Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,'0')).join('');
  const digest=a=>crypto.subtle.digest('SHA-256',a).then(hex);
  let writing=Promise.resolve(), writeError;
  try {
    await audio.suspend();
    await audio.audioWorklet.addModule('listen/pcm-worklet.js');
    await audio.audioWorklet.addModule(url);
    for(const [name,ms] of Object.entries({default:0,short:120,reserve:480,deep:720})){
      const queue=new AudioWorkletNode(audio,'earshot-monitor',{
        numberOfInputs:0,numberOfOutputs:1,outputChannelCount:[2],
        processorOptions:{mic:false,adaptive:true,reserve:ms>0,reserveMs:ms}
      });
      const tap=new AudioWorkletNode(audio,'earshot-observer',{
        numberOfInputs:1,numberOfOutputs:1,channelCountMode:'explicit',channelCount:2,outputChannelCount:[2]
      });
      const m=monitors[name]={queue,tap,history:[],errors:0};
      let ready,seen;
      m.done=Promise.all([new Promise(r=>ready=r),new Promise(r=>seen=r)]);
      queue.port.onmessage=({data})=>{
        if(data.snapshot){m.end=data;ready();}
        else if(!m.end)m.history.push(data);
      };
      tap.port.onmessage=({data})=>{m.output=data;seen();};
      tap.onprocessorerror=queue.onprocessorerror=()=>m.errors++;
      queue.connect(tap);
      tap.connect(out);
    }
    await audio.resume();
    if(audio.state!=='running')throw Error('Browser audio clock did not start');
    let n=0,anchor,prev=0,done=false,header;
    const tail=256,target=count+tail;
    function next(start) {
      const size=Math.min(5000,target-start);
      return {start,size,room:new Float32Array(size*192),guest:new Float32Array(size*192),
        deltas:[],peak:0,zeros:0,near:0,lost:0};
    }
    let batch=next(0);
    function flush(part) {
      const {room,guest,...stats}=part;
      stats.history=Object.fromEntries(Object.entries(monitors).map(([k,r])=>[k,r.history.splice(0)]));
      writing=writing.then(async()=>{
        stats.input=await digest(room);
        stats.output=await digest(guest);
        await window.storeBatch(stats);
      }).catch(error=>{writeError=String(error);});
    }
    await new Promise((resolve,reject)=>{
      let lastChange=performance.now();
      watch=setInterval(()=>{
        if(performance.now()-lastChange>24000)reject(Error('No packets after '+n));
        if(writeError)reject(Error(writeError));
        if(audio.state!=='running')reject(Error('Clock stopped at '+n));
      },4000);
      ws=new WebSocket('ws://'+location.host+'/listen?source=talk_with_friend');
      ws.binaryType='arraybuffer';
      ws.onclose=()=>{if(!done)reject(Error('Early close at '+n));};
      ws.onerror=()=>reject(Error('Socket error'));
      ws.onmessage=({data})=>{
        if(done)return;
        if(typeof data==='string'){
          const fresh=JSON.parse(data);
          if(header||fresh.error||fresh.frames!==96||fresh.rate!==16000||
             fresh.source!=='talk_with_friend'||fresh.forward||fresh.combined)
            return reject(Error('Unexpected source header'));
          header=fresh;
          return;
        }
        const now=performance.now();
        if(!header||data.byteLength!==1544||new DataView(data).getUint32(0,true)!==n)
          return reject(Error('Incorrect packet after '+n));
        if(!n) {
          anchor=now;
          timers.push(window.signalStart());
        }
        lastChange=now;
        const elapsed=Math.round((now-anchor)*1000);
        if(elapsed<prev)return reject(Error('Clock reversed'));
        batch.deltas.push(elapsed-prev);prev=elapsed;
        const input=new Float32Array(data,8,192);
        const output=new Float32Array(data,776,192);
        let peak=0,from=0;
        for(let k=0;k<192;k++){
          from=Math.max(from,Math.abs(input[k]));
          peak=Math.max(peak,Math.abs(output[k]));
        }
        if(!Number.isFinite(peak)||peak>.501188||!Number.isFinite(from)||from>1)
          return reject(Error('Out-of-range samples in packet '+n));
        const offset=(n-batch.start)*192;
        batch.room.set(input,offset);batch.guest.set(output,offset);
        batch.peak=Math.max(batch.peak,peak);
        if(peak===0)batch.zeros++;
        if(peak<1e-5){
          batch.near++;
          if(from>1e-3)batch.lost++;
        }
        for(const value of Object.values(monitors))value.queue.port.postMessage(output);
        n++;
        if(n===target){
          done=true;
          for(const value of Object.values(monitors)){
            value.queue.port.postMessage('snapshot');
            value.tap.port.postMessage('snapshot');
          }
          ws.close();
          resolve();
        } else if(n-batch.start===batch.size){
          flush(batch);
          batch=next(n);
        }
      };
    });
    clearInterval(watch);
    await Promise.race([Promise.all(Object.values(monitors).map(m=>m.done)),
      new Promise((_,reject)=>checkpoint=setTimeout(()=>reject(Error('Missed final callback')),4000))]);
    flush(batch);
    await Promise.all([writing,...timers]);
    if(writeError)throw Error(writeError);
    return {rate:audio.sampleRate,gain:out.gain.value,sink:audio.sinkId.type,source:header.source,
      count,tail,seen:n,elapsed_us:prev,
      monitors:Object.fromEntries(Object.entries(monitors).map(([k,{end,output,errors}])=>[k,{end,output,errors}]))};
  } finally {
    clearTimeout(checkpoint);clearInterval(watch);ws?.close();
    for(const m of Object.values(monitors)){
      m.queue.port.postMessage('close');m.queue.disconnect();m.tap.disconnect();
    }
    URL.revokeObjectURL(url);
    await audio.close();
  }
}

(async()=>{
  const [origin,folder,size]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const count=Number(size);
  assert([5000,1000000].includes(count));
  const filename=fn=>path.join(folder,fn);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--autoplay-policy=no-user-gesture-required']});
  let sink;
  try{
    const page=await browser.newPage();
    const errors=[];
    let received=0;
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{
      if(!r.url().startsWith(origin)&&!r.url().startsWith('blob:'+origin)) errors.push('External request');
    });
    sink=fs.openSync(filename('batches.jsonl'),'wx');
    await page.exposeFunction('signalStart',()=>fs.writeFileSync(filename('started'),String(Date.now()),{flag:'wx'}));
    await page.exposeFunction('storeBatch',data=>{
      assert.equal(data.start,received);
      assert.equal(data.size,data.deltas.length);
      assert([5000,256].includes(data.size));
      received+=data.size;
      fs.writeFileSync(sink,JSON.stringify(data)+'\n');
      if(received%25000===0)console.log('Chrome received',received);
    });
    await page.goto(origin+'live.html');
    await page.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    assert.equal(await page.getAttribute('body','data-arm'),'1');
    const observerSource=fs.readFileSync(path.join(__dirname,'observer.js'),'utf8');
    const record=await page.evaluate(listen,{count,observerSource});
    assert.equal(received,count+256);
    assert.deepEqual(errors,[]);
    record.browser=browser.version();
    fs.writeFileSync(filename('browser.json'),JSON.stringify(record,null,2)+'\n',{flag:'wx'});
    for(const [name,value] of Object.entries(record.monitors)){
      const m=value.end;
      console.log(name,m.accepted,'accepted',m.under,'stops',m.over,'overflows',value.output.longest,'zero frames in a row');
    }
  } finally {
    if(sink!==undefined)fs.closeSync(sink);
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
