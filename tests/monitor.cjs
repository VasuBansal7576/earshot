/* Four actual audio processors receive each packet from one QNX connection.
   Only the second trial withholds browser deliveries. Neither opens a microphone. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {chromium} = require('playwright-core');
const sha = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');

async function paired({delayed,count}) {
  const audio=new AudioContext({sampleRate:16000,latencyHint:'interactive',sinkId:{type:'none'}});
  const out=audio.createGain();
  out.gain.value=0;
  out.connect(audio.destination);
  const runs={};
  let ws,wait;
  try{
    if(audio.sampleRate!==16000)throw Error('Wrong sample clock');
    await audio.audioWorklet.addModule('listen/pcm-worklet.js');
    await audio.suspend();
    for(const [name,reserveMs] of Object.entries({adaptive:0,reserve:480,short:120,deep:720})){
      const node=new AudioWorkletNode(audio,'earshot-monitor',{numberOfInputs:0,numberOfOutputs:1,
        outputChannelCount:[2],processorOptions:{mic:false,adaptive:true,reserve:reserveMs>0,reserveMs}});
      const readings=[];
      let signal;
      const done=new Promise(resolve=>signal=resolve);
      runs[name]={node,readings,done};
      node.port.onmessage=({data})=>{
        readings.push(data);
        if(data.snapshot)signal();
      };
      node.connect(out);
    }
    await audio.resume();
    if(audio.state!=='running')throw Error('No audio clock');
    const receive=[],delivery=[],pending=[],crest=[];
    let header,anchor,seq=0,done=false;
    const us=()=>Math.round((performance.now()-anchor)*1000);
    const pcm=new Float32Array(count*192);
    function release(){
      while(pending.length){
        const index=pending.shift();
        const packet=pcm.subarray(index*192,index*192+192);
        delivery.push(us());
        // Do not clone a view of the entire recording at each postMessage.
        const data=packet.slice();
        for(const r of Object.values(runs))r.node.port.postMessage(data);
      }
    }
    await new Promise((resolve,reject)=>{
      wait=setTimeout(()=>reject(Error('Monitor test timed out')),60000);
      ws=new WebSocket('ws://'+location.host+'/listen?source=talk_with_friend');
      ws.binaryType='arraybuffer';
      ws.onclose=()=>{if(!done)reject(Error('Guest closed early at '+seq))};
      ws.onerror=()=>reject(Error('Socket error'));
      ws.onmessage=({data})=>{
        if(done)return;
        if(typeof data==='string'){
          header=JSON.parse(data);
          if(header.error||header.rate!==16000||header.frames!==96)return reject(Error('Bad stream'));
          return;
        }
        if(!header||data.byteLength!==1544||new DataView(data).getUint32(0,true)!==seq)
          return reject(Error('Out-of-order return at '+seq));
        anchor??=performance.now();
        const age=us();
        receive.push(age);
        const x=new Float32Array(data,8+768,192);
        let peak=0;
        for(const v of x)peak=Math.max(peak,Math.abs(v));
        if(!Number.isFinite(peak)||peak>.501188)return reject(Error('Guest peak'));
        crest.push(peak);
        pcm.set(x,seq*192);
        pending.push(seq++);
        // Keep a common monotonic clock. A window ending between arrivals
        // releases at the next real packet. Never prefill or synthesize one.
        if(seq===count||!delayed||age<5e6||age%5e6>=250000)release();
        if(seq===count){
          done=true;
          for(const r of Object.values(runs))r.node.port.postMessage('snapshot');
          ws.close();
          resolve();
        }
      };
    });
    clearTimeout(wait);
    await Promise.race([Promise.all(Object.values(runs).map(r=>r.done)),
        new Promise((_,reject)=>wait=setTimeout(()=>reject(Error('Missing processor snapshot')),3000))]);
    const bytes=await crypto.subtle.digest('SHA-256',pcm.buffer);
    return {
      delayed,blocks:count,source:header.source,
      pcm_sha256:Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join(''),
      rate:audio.sampleRate,sink:audio.sinkId?.type==='none'?'none':'muted',output_gain:out.gain.value,
      peak:Math.max(...crest),all_zero:crest.filter(x=>x===0).length,
      receive_us:receive,delivery_us:delivery,
      ...Object.fromEntries(Object.entries(runs).map(([k,r])=>[k,r.readings])),
    };
  } finally {
    clearTimeout(wait);
    ws?.close();
    for(const r of Object.values(runs)){
      r.node.port.postMessage('close');
      r.node.disconnect();
    }
    await audio.close();
  }
}

async function main(){
  const [origin,folder]=process.argv.slice(2);
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio','--autoplay-policy=no-user-gesture-required']});
  const report={browser:browser.version(),build_record:sha('docs/evidence/field/build.json'),
    worklet:sha('site/listen/pcm-worklet.js'),harness:sha('tests/monitor.cjs'),trials:[]};
  const getState=async()=>{
    const r=await fetch('http://127.0.0.1:7001/stats',{signal:AbortSignal.timeout(2500)});
    const s=await r.json();
    assert.equal(s.engine,'onnxruntime');
    assert.equal(s.pipeline,'core_real');
    assert.equal(s.safety_engine,'core_real');
    assert.ok(s.high_res_timer);
    return s;
  };
  try {
    const page=await browser.newPage();
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(!r.url().startsWith(origin))errors.push('External request')});
    await page.goto(origin+'live.html');
    for(const delayed of [false,true]){
      await page.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
      const first=await getState();
      assert.ok(!first.streaming);
      const data=await page.evaluate(paired,{delayed,count:6000});
      let last=await getState();
      for(let i=0;i<80&&last.streaming;i++){
        await page.waitForTimeout(50);
        last=await getState();
      }
      assert.ok(!last.streaming);
      assert.equal(last.source_sessions-first.source_sessions,1);
      data.qnx={session:last.source_sessions,source_blocks:last.source_blocks-first.source_blocks,
        counter_changes:Object.fromEntries(['tx_drops','trace_lost','silent_blocks','intervals_over_12ms','host_repeats']
          .map(k=>[k,last[k]-first[k]])),profile:first.profile,preset:first.preset,tracks:first.tracks};
      assert.ok(data.qnx.source_blocks>=6000);
      for(const k of ['adaptive','short','reserve','deep']){
        const q=data[k].at(-1);
        assert.equal(q.accepted,6000*96);
        assert.ok(q.snapshot);
        assert.ok(q.startup!==null);
        console.log(delayed?'withheld':'normal',data.sink,k,'startup',q.startup/16,'ms,',q.under,'stops,',
          q.gapFrames/16,'ms waiting,',q.discarded,'frames discarded');
      }
      report.trials.push(data);
      fs.writeFileSync(path.join(folder,'monitor.json'),JSON.stringify(report)+'\n');
    }
    assert.deepEqual(errors,[]);
    console.log('PASS four actual audio worklets on a shared 16 kHz clock, 12,000 QNX returns, muted');
  } finally {
    await browser.close();
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
