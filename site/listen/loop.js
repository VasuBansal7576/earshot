'use strict';

(()=>{
  const $=id=>document.getElementById(id);
  const say=(id,value)=>{$(id).textContent=value};
  const {rate,stimulus,pilot,demo}=LoopExperiment;
  const local=document.body.dataset.local==='1'&&location.hostname==='127.0.0.1';
  const desktop=local&&new URLSearchParams(location.search).get('mode')==='mac';
  const titles={control:'Silent Mac',speaker:'Mac speakers',earbud:'Earbuds'};
  const real=()=>new AudioContext({sampleRate:rate,latencyHint:'interactive'});
  const readable=e=>e.name==='NotAllowedError'?'Microphone access was declined.':
    e.name==='NotFoundError'?'No microphone found.':e.message||'Could not start this recording.';
  let active=null,records={},example=false;
  function clearDevices(s){
    clearTimeout(s.timer);clearTimeout(s.finish);clearInterval(s.progress);
    // The analysis worker outlives recording. A state change from our own
    // close() must not cancel its result as an audio interruption.
    if(s.ctx)s.ctx.onstatechange=null;
    if(s.gain)s.gain.gain.value=0;
    if(s.tone)try{s.tone.stop()}catch{}
    s.stream?.getTracks().forEach(t=>{t.onended=null;t.stop()});
    for(const node of [s.input,s.node,s.filter,s.gain,s.tone]){
      node?.disconnect();
      if(node?.port){node.port.onmessage=null;node.port.postMessage('close');node.port.close()}
    }
    if(s.ws&&s.ws.readyState<2)s.ws.close();
    if(s.ctx?.state&&s.ctx.state!=='closed')s.ctx.close().catch(()=>{});
    for(const key of ['input','stream','node','filter','tone','gain','ws','ctx'])s[key]=null;
  }
  function stop(text){
    const s=active;
    if(!s)return;
    active=null;
    clearDevices(s);
    s.worker?.terminate();
    if(desktop){
      say('armed','Return off');say('measurement',text);
      $('confirm').checked=false;
      deskState();
    }else{
      $('flight').hidden=true;say('status',text);
      show();
    }
  }
  window.addEventListener('pagehide',()=>stop('Stopped when you left this page.'));
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden)stop('Stopped when you switched tabs.');
  });
  function timeout(s,ms,note){
    clearTimeout(s.timer);
    s.timer=setTimeout(()=>{if(active===s)stop(note)},ms);
  }
  async function mic(s){
    if(!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode)
      throw Error('Use HTTPS or localhost in a browser that supports microphone capture, or import a recording.');
    s.ctx=real();
    if(!s.ctx.audioWorklet||s.ctx.sampleRate!==rate)throw Error('This browser cannot open the 16 kHz test. Use a recorded file.');
    timeout(s,30000,'No microphone response. Check browser permission and try again.');
    await Promise.all([s.ctx.resume(),s.ctx.audioWorklet.addModule('listen/loop-worklet.js'),
      desktop&&s.ctx.audioWorklet.addModule('listen/pcm-worklet.js')]);
    if(active!==s)return false;
    const stream=await navigator.mediaDevices.getUserMedia({audio:{
      channelCount:{ideal:desktop?2:1},echoCancellation:false,noiseSuppression:false,autoGainControl:false
    }});
    if(active!==s||document.hidden){stream.getTracks().forEach(t=>t.stop());return false}
    s.stream=stream;
    s.input=s.ctx.createMediaStreamSource(stream);
    const track=stream.getAudioTracks()[0];
    const processing=track.getSettings?.()||{};
    s.processing=['echoCancellation','autoGainControl','noiseSuppression'].filter(k=>processing[k]);
    const note=s.processing.length?' The browser reports active microphone processing.':'';
    if(!desktop)say('details',note);
    track.onended=()=>{if(s===active)stop('The microphone disconnected.')};
    s.ctx.onstatechange=()=>{
      if(s===active&&s.ctx?.state!=='running')stop('The audio clock was interrupted. Try again.');
    };
    return true;
  }

  // The phone uses no network connection for audio. Only local recordings
  // and generated samples are passed to the analysis worker.
  function show(){
    const valid=Boolean(records.control&&records.speaker&&records.earbud);
    say('kind',example?'Example · test signals':valid?'Your recordings':'Waiting for measurements');
    const delta=valid?records.earbud.median_ms-records.speaker.median_ms:null;
    say('difference',valid?((delta>0?'+':'')+delta.toFixed(1)+' ms'):'—');
    say('route-text',!valid?'Earbuds compared with speakers':delta===0?
      'The two medians are equal':delta>0?'Earbuds returned later':'Earbuds returned earlier');
    for(const [key] of Object.entries(titles)){
      const rec=records[key],result=rec?.median_ms;
      say(key+'-take',rec?(example?'Test signals · ':'')+
        (key==='control'?rec.markers+' direct sounds, no returns':
          rec.pairs+' pairs · '+result.toFixed(1)+' ms median · '+rec.spread_ms.toFixed(1)+' ms range'):'No recording yet');
      const enabled=!active&&(key==='control'||(!example&&records.control));
      $(key+'-record').disabled=!(enabled&&$('consent').checked);
      $(key+'-file').disabled=!enabled;
      if(key!=='control'){
        const line=$(key+'-line');
        line.style.width=rec?result/6+'%':'0';
        line.classList.toggle('filled',!!rec);
        say(key+'-value',rec?result.toFixed(1)+' ms':'—');
      }
    }
    $('example').disabled=!!active;
    $('consent').disabled=!!active;
    $('save').disabled=!!active||!valid;
    $('clear').disabled=!!active;
    $('download').disabled=!!active;
  }
  function fileDownload(data,type,name){
    const url=URL.createObjectURL(new Blob([data],{type}));
    const a=document.createElement('a');
    a.href=url;a.download='earshot-'+name;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function wave(){
    const x=stimulus(),bytes=new ArrayBuffer(44+x.length*2),v=new DataView(bytes);
    const str=(start,s)=>[...s].forEach((c,i)=>v.setUint8(start+i,c.charCodeAt(0)));
    str(0,'RIFF');v.setUint32(4,bytes.byteLength-8,true);str(8,'WAVEfmt ');
    v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
    v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);
    v.setUint16(32,2,true);v.setUint16(34,16,true);
    str(36,'data');v.setUint32(40,x.length*2,true);
    for(let i=0;i<x.length;i++)v.setInt16(44+i*2,Math.round(x[i]*32767),true);
    fileDownload(bytes,'audio/wav','marker-pairs.wav');
  }
  function inspect(s,samples){
    clearDevices(s);
    $('flight').hidden=true;
    say('status','Checking the timing and looking for extra echoes…');
    timeout(s,15000,'Could not finish the analysis.');
    const worker=s.worker=new Worker('listen/loop-core.js');
    worker.onmessage=({data})=>{
      if(active!==s)return;
      if(data.error){stop(data.error);return}
      records[s.key]={...data.result,source:s.mode,processing:s.processing||null};
      stop(titles[s.key]+' checked. '+(s.key==='control'?'Now enable the marker return on your Mac.':
        records.speaker&&records.earbud?'Compare both measurements above.':'Restart the return for the other route.'));
    };
    worker.onerror=()=>{if(s===active)stop('The analysis worker could not start.')};
    worker.postMessage({samples,control:s.key==='control'},[samples.buffer]);
  }
  function begin(key,mode){
    if(example||key==='control')records={};
    else delete records[key];
    example=false;
    const s=active={key,mode};
    say('details','');
    show();
    return s;
  }
  async function upload(key,file){
    if(active||!file||key!=='control'&&(!records.control||example))return;
    const s=begin(key,'import');
    try{
      if(file.size>15_000_000)throw Error('Choose a recording under 15 MB.');
      timeout(s,20000,'Decoding took too long.');
      say('status','Reading the recording on this device…');
      const ctx=new OfflineAudioContext(1,1,rate);
      const audio=await ctx.decodeAudioData(await file.arrayBuffer());
      if(s!==active)return;
      if(audio.sampleRate!==rate||audio.duration<7||audio.duration>32)
        throw Error('Use one recording between 7 and 32 seconds.');
      inspect(s,audio.getChannelData(0).slice());
    }catch(e){if(s===active)stop(readable(e))}
  }
  async function record(key){
    if(active||!$('consent').checked||key!=='control'&&(!records.control||example))return;
    const s=begin(key,'microphone');
    say('status','Waiting for microphone permission. You can stop at any time.');
    $('flight').hidden=false;
    const bar=$('flight').querySelector('progress');
    bar.value=0;
    try{
      if(!await mic(s))return;
      s.node=new AudioWorkletNode(s.ctx,'earshot-marker-recorder');
      s.node.onprocessorerror=()=>{if(active===s)stop('Recording stopped unexpectedly.')};
      s.node.port.onmessage=({data})=>{
        if(s===active&&data instanceof Float32Array){
          try{inspect(s,data)}catch(e){stop(readable(e))}
        }
      };
      s.input.connect(s.node).connect(s.ctx.destination);
      const buffer=s.ctx.createBuffer(1,rate*12,rate);
      buffer.copyToChannel(stimulus(),0);
      s.tone=s.ctx.createBufferSource();
      s.tone.buffer=buffer;
      s.tone.connect(s.ctx.destination);
      const start=s.ctx.currentTime;
      s.tone.start(start+.4);
      say('status','Recording '+titles[key].toLowerCase()+'. Keep the phone still.');
      timeout(s,18000,'No complete recording arrived. Check your microphone.');
      s.progress=setInterval(()=>{if(active===s&&s.ctx)bar.value=s.ctx.currentTime-start},160);
    }catch(e){if(active===s)stop(readable(e))}
  }
  function phone(){
    $('local-link').hidden=!local;
    let i=0;
    for(const [key,title] of Object.entries(titles)){
      const row=document.createElement('div');
      row.className='take';
      row.innerHTML='<div><h3>'+ ++i+'. '+title+'</h3><p class="note" id="'+key+'-take"></p></div>'+
        '<div class="actions"><button id="'+key+'-record" aria-label="Record &amp; play for '+title+'">Record &amp; play</button>'+
        '<button class="upload" id="'+key+'-file" aria-label="Choose file for '+title+'">Choose file</button>'+
        '<input hidden type="file" accept="audio/*" aria-label="Audio file for '+title+'"></div>';
      $('takes').append(row);
      const file=row.querySelector('input');
      $(key+'-record').onclick=()=>record(key);
      $(key+'-file').onclick=()=>file.click();
      file.onchange=()=>{const selected=file.files[0];file.value='';upload(key,selected)};
    }
    $('consent').onchange=show;
    $('cancel').onclick=()=>stop('Stopped. The unfinished recording was discarded.');
    $('clear').onclick=()=>{
      records={};example=false;$('consent').checked=false;
      say('details','');say('status','Cleared. Begin with the Mac silent.');show();
    };
    $('save').onclick=()=>{
      const doc={example,units:'milliseconds',rate,records,
        earbud_minus_speaker_ms:records.earbud.median_ms-records.speaker.median_ms,
        scope:'Direct sound to return at the recording device. Results include all route changes.'};
      fileDownload(JSON.stringify(doc,null,2)+'\n','application/json',example?'delay-example.json':'delay.json');
    };
    $('example').onclick=()=>{
      if(!example&&Object.keys(records).length){
        say('status','Clear your measurements first to try the example.');return;
      }
      example=true;
      for(const [key,ms] of [['control',0],['speaker',74],['earbud',226]]){
        records[key]={...LoopExperiment.analyze(demo(ms),key==='control'),source:'generated'};
      }
      say('status','These delays are simulated. Begin with the silent control to replace them.');show();
    };
    $('download').onclick=wave;
    show();
  }

  let current,control;
  function flat(data){
    return data&&data.preset==='raw'&&data.profile==='normal'&&!data.tracks&&
      data.g_voice_db===0&&data.g_rest_db===0&&data.engine==='onnxruntime'&&
      data.pipeline==='core_real'&&data.safety_engine==='core_real'&&data.high_res_timer;
  }
  function deskState(){
    const ready=flat(current);
    say('guest',!current?'No QNX connection':!ready?'Choose Flat · No fitting · Tracks off':
      current.streaming&&!active?'QNX in use':'QNX · Flat · No fitting');
    const b=$('relay');
    b.disabled=!active&&(!ready||current.streaming||!$('confirm').checked);
    b.textContent=active?'Stop now':'Start marker return';
    b.classList.toggle('running',!!active);
    $('confirm').disabled=!!active;
  }
  function stream(s){
    const address='ws://'+location.host+'/listen?source=microphone';
    const ws=s.ws=new WebSocket(address);
    ws.binaryType='arraybuffer';
    const filter=s.filter=new AudioWorkletNode(s.ctx,'earshot-marker-gate',{
      numberOfInputs:1,outputChannelCount:[2],processorOptions:{pilot:pilot()}});
    const node=s.node=new AudioWorkletNode(s.ctx,'earshot-monitor',{
      numberOfInputs:1,outputChannelCount:[2],processorOptions:{mic:true,adaptive:true,reserve:false}});
    const fail=text=>{if(active===s)stop(text)};
    filter.onprocessorerror=node.onprocessorerror=()=>fail('Audio processing stopped.');
    filter.port.onmessage=({data})=>{
      if(active!==s)return;
      $('six').children[data.window-1].classList.add('open');
      say('armed',data.window+' of 6 windows');
      if(data.window===6)s.finish=setTimeout(()=>fail('Six windows completed. Check the phone recording.'),1400);
    };
    node.port.onmessage=({data})=>{
      if(active!==s||ws.readyState!==1)return;
      if(data instanceof Float32Array){
        if(ws.bufferedAmount>768*32){fail('Microphone packets fell behind.');return}
        ws.send(data);
      }else if(data.over||data.under){
        fail('The playback queue lost time. Repeat this route.');
      }
    };
    s.gain=s.ctx.createGain();
    s.gain.gain.value=.8;
    node.connect(s.gain).connect(s.ctx.destination);
    let open=false,packets=0,marked=0;
    ws.onmessage=({data})=>{
      if(active!==s)return;
      if(typeof data==='string'){
        const meta=JSON.parse(data);
        if(open||meta.error||meta.source!=='microphone'||meta.rate!==rate||meta.frames!==96)
          return fail('Check that QNX is ready and no one else is streaming.');
        open=true;
        s.input.connect(filter).connect(node);
        return;
      }
      if(!open||data.byteLength!==1544||new DataView(data).getUint32(0,true)!==packets)
        return fail('Unexpected audio from the QNX guest.');
      const pcm=new Float32Array(data,776,192);
      let peak=0;
      for(let i=0;i<pcm.length;i++){
        if(!Number.isFinite(pcm[i]))return fail('Invalid return.');
        pcm[i]=Math.min(.045,Math.max(-.045,pcm[i]));
        peak=Math.max(peak,Math.abs(pcm[i]));
      }
      if(peak>.0001)marked++;
      const copy=pcm.slice();
      node.port.postMessage(copy,[copy.buffer]);
      if(++packets===60){
        say('armed','Ready for phone');
        say('measurement','Begin the phone recording now.'+(s.processing.length?' Mac microphone processing is active.':''));
        timeout(s,44000,'Marker return timed out. Try again with the coded markers.');
      }
      if(packets%25===0)say('returned',packets+' QNX blocks · '+marked+' above −80 dBFS');
    };
    ws.onclose=ws.onerror=()=>fail('The QNX audio connection closed.');
    timeout(s,7000,'No QNX return. Check the local guest.');
  }
  async function arm(){
    if(active){stop('Marker return stopped.');return}
    if(!$('confirm').checked||!flat(current)||current.streaming)return;
    const s=active={};
    deskState();
    say('armed','Starting…');say('measurement','Waiting for microphone permission.');say('returned','');
    for(const mark of $('six').children)mark.className='';
    try{
      if(!await mic(s))return;
      say('measurement','Microphone on. Checking return.');
      stream(s);
    }catch(e){if(active===s)stop(readable(e))}
  }
  function desk(){
    $('phone').hidden=true;$('desktop').hidden=false;
    $('relay').onclick=arm;$('confirm').onchange=deskState;
    const link=control=new WebSocket('ws://'+location.host+'/control');
    link.onmessage=({data})=>{
      const next=JSON.parse(data);
      if(link!==control||next.t!=='stats')return;
      current=next;
      if(active&&!flat(next))stop('The QNX settings changed. Repeat after restoring Flat.');
      deskState();
    };
    link.onclose=()=>{
      if(link!==control)return;
      current=null;stop('The QNX controls disconnected.');deskState();
    };
    window.addEventListener('pagehide',()=>link.close(),{once:true});
  }
  if(desktop)desk();else phone();
})();
