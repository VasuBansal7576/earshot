/* No permission request until a checked box AND a deliberate button press. */
'use strict';
window.tableMicrophone = ({begin,end,accept}) => {
  const $ = id=>document.getElementById(id);
  const record=$('record'), cancel=$('discard'), consent=$('consent');
  const status=$('rec-state'), progress=$('rec-time');
  let active=null;
  const supported=window.isSecureContext&&navigator.mediaDevices?.getUserMedia&&window.AudioContext&&window.AudioWorkletNode;
  if(!supported) return {cancel(){},get active(){return false}};
  $('recorder').hidden=false;

  function release(session) {
    clearTimeout(session.timer);
    if(session.node) session.node.port.onmessage=null;
    session.source?.disconnect();
    session.node?.disconnect();
    session.stream?.getTracks().forEach(t=>{t.onended=null;t.stop()});
    session.ctx?.close().catch(()=>{});
  }
  function exit(text,session=active) {
    if(!session||active!==session)return;
    active=null;
    release(session);
    cancel.hidden=progress.hidden=true;
    record.classList.remove('active');
    record.textContent='Record six seconds';
    consent.disabled=consent.checked=false;
    record.disabled=true;
    status.textContent=text;
    end();
  }
  function discard() {
    exit('Recording cancelled. Nothing was added to the table.');
    consent.checked=false;
    record.disabled=true;
  }
  async function complete(s,data) {
    if(active!==s||s.finishing)return;
    s.finishing=true;
    record.disabled=true;
    release(s);
    const {samples,rate}=data;
    if(samples.length<2*rate)return exit('Record at least two seconds.',s);
    status.textContent='Preparing your line…';
    try{
      const n=Math.min(96000,Math.floor(samples.length*16000/rate));
      const off=new OfflineAudioContext(1,n,16000);
      const source=off.createBufferSource();
      source.buffer=off.createBuffer(1,samples.length,rate);
      source.buffer.copyToChannel(samples,0);
      samples.fill(0);
      source.connect(off.destination);
      source.start();
      const audio=await off.startRendering();
      if(s!==active)return;
      const line=Float32Array.from(audio.getChannelData(0),x=>Math.min(1,Math.max(-1,x)));
      exit('',s);
      accept(line);
    }catch{exit('Could not read the microphone samples. Try a short WAV instead.',s)}
  }
  async function start() {
    if(active||!consent.checked||document.hidden||!$('personal').open)return;
    const s=active={};
    begin();
    status.textContent='Waiting for microphone permission…';
    record.disabled=consent.disabled=true;
    cancel.hidden=false;
    progress.value=0;
    try {
      s.ctx=new AudioContext();
      await s.ctx.resume();
      if(active!==s)return;
      await s.ctx.audioWorklet.addModule('listen/table-recorder.js');
      if(active!==s)return;
      const stream=await navigator.mediaDevices.getUserMedia({
        audio:{channelCount:1,autoGainControl:false,noiseSuppression:false,echoCancellation:false},video:false
      });
      if(active!==s){stream.getTracks().forEach(t=>t.stop());return}
      s.stream=stream;
      if(document.hidden||!$('personal').open){discard();return}
      s.source=s.ctx.createMediaStreamSource(stream);
      s.node=new AudioWorkletNode(s.ctx,'earshot-table-recorder');
      for(const t of stream.getTracks())t.onended=()=>exit('The microphone stopped. Try again.',s);
      s.node.port.onmessage=({data})=>{
        if(active!==s||s.finishing)return;
        if(data.samples){complete(s,data);return}
        progress.value=data.seconds;
        record.disabled=data.seconds<2;
        status.textContent='Recording · '+(6-data.seconds).toFixed(1)+' seconds left';
      };
      // A second stop if the audio thread stalls or stops delivering samples.
      s.timer=setTimeout(()=>exit('The microphone stopped responding. Try a file instead.',s),8500);
      s.source.connect(s.node);
      s.node.connect(s.ctx.destination);
      record.classList.add('active');
      record.textContent='Finish recording';
      progress.hidden=false;
      status.textContent='Recording now. Say one sentence.';
    }catch(e){
      const refused=e.name==='NotAllowedError';
      exit(refused?'Microphone permission declined. You can choose a file instead.':
        'Microphone unavailable. Try a short recording instead.',s);
    }
  }
  record.onclick=()=>{
    if(active?.node){record.disabled=true;active.node.port.postMessage('finish')}
    else start();
  };
  consent.onchange=()=>{record.disabled=!consent.checked};
  cancel.onclick=discard;
  $('personal').addEventListener('toggle',()=>{if(!$('personal').open)discard()});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)discard()});
  window.addEventListener('pagehide',discard);
  return {cancel:discard,get active(){return !!active}};
};
