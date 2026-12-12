'use strict';
$('local-cta').hidden=false;
$('local').innerHTML='<strong>Run a clip on this Mac</strong><p class="note">Choose a short audio file. The first 12 seconds go to the local QNX guest. The bridge processes it in memory. This file test never requests a microphone.</p><button id="upload" class="localbtn">Choose audio</button> <input type="file" hidden id="audiofile" accept="audio/*"><button class="link" id="example">Use kitchen sample</button><p class="note" role="status" id="feedback"></p><div id="listenback" hidden><label>Input<audio controls></audio></label><label>QNX output<audio controls></audio></label></div>';
$('upload').onclick=()=>$('audiofile').click();
$('audiofile').onchange=()=>{const f=$('audiofile').files[0];if(f)processClip(f);$('audiofile').value=''};
$('example').onclick=()=>processClip();
function wav(x){
 const buf=new ArrayBuffer(44+x.length*2),v=new DataView(buf);
 for(const [offset,text] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']])
  [...text].forEach((c,i)=>v.setUint8(offset+i,c.charCodeAt(0)));
 for(const [pos,n] of [[4,buf.byteLength-8],[16,16],[24,16000],[28,64000],[40,buf.byteLength-44]])v.setUint32(pos,n,true);
 for(const [pos,n] of [[20,1],[22,2],[32,4],[34,16]])v.setUint16(pos,n,true);
 x.forEach((n,i)=>v.setInt16(44+i*2,Math.round(Math.min(1,Math.max(-1,n))*32767),true));
 return URL.createObjectURL(new Blob([buf],{type:'audio/wav'}))
}
async function processClip(f){
 const msg=$('feedback'),players=[...$('listenback').querySelectorAll('audio')];
 pauseRoom();fault.pause();players.forEach(a=>{a.pause();if(a.src)URL.revokeObjectURL(a.src)});
 $('listenback').hidden=true;$('upload').disabled=$('example').disabled=true;
 try{
  msg.textContent='Reading audio…';
  if(f&&f.size>20000000)throw Error('Choose a recording under 20 MB.');
  const ctx=new OfflineAudioContext(2,1,16000);
  const raw=await ctx.decodeAudioData(await (f||await fetch('listen/kitchen.wav')).arrayBuffer());
  const n=Math.floor(Math.min(raw.length,192000)/96)*96;
  if(n<7680)throw Error('Choose at least half a second of audio.');
  const x=new Float32Array(n*2);
  for(let c=0;c<2;c++){
   const channel=raw.getChannelData(c%raw.numberOfChannels);
   for(let i=0;i<n;i++)x[i*2+c]=Math.min(1,Math.max(-1,channel[i]))
  }
  msg.textContent='Running '+(n/16000).toFixed(1)+' seconds through QNX…';
  const r=await fetch('/process',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:x});
  if(!r.ok)throw Error(r.status===409?'Another clip is running. Try again shortly.':'No verified output. Check that the real QNX guest and Earshot services are running and idle.');
  const y=new Float32Array(await r.arrayBuffer());
  if(y.length!==x.length)throw Error('Incomplete capture. Please retry.');
  [x,y].forEach((z,i)=>{players[i].src=wav(z);players[i].volume=.5});
  msg.textContent=r.headers.get('X-Blocks')+' blocks returned in order · '+r.headers.get('X-Zero')+' all-zero · '+r.headers.get('X-Profile')+' profile. Raw levels differ. Start low.';
  $('listenback').hidden=false
 }catch(e){msg.textContent=e.name==='EncodingError'?'Cannot decode that recording. Try a WAV file.':e.message}
 finally{$('upload').disabled=$('example').disabled=false}
}

$('local').insertAdjacentHTML('beforeend',`<details class="voice-form"><summary>Focus on a voice in my recording</summary>
<p>Use recordings you have permission to process. Audio stays on this Mac and its QNX guest. Use two speakers with minimal room noise.</p>
<label>Conversation with both voices (1.5–12 s)<input id="two" type="file" accept="audio/*"></label>
<label>One voice alone (2–5 s)<input id="one" type="file" accept="audio/*"></label>
<details><summary>Pick my conversation partner automatically</summary>
<p>Use your own voice above. Add a separate exchange with distinct pauses and at least two changes between you and your partner. Clear this file for manual selection.</p>
<label>Exchange (up to 24 s)<input id="turns" type="file" accept="audio/*"></label>
<button id="clear-turns">Clear exchange</button></details>
<button id="process-voice" class="localbtn">Run voice focus</button>
<p role="status" id="voice-status"></p><audio id="heard" hidden controls></audio></details>`);
$('clear-turns').onclick=()=>{$('turns').value=''};
$('process-voice').onclick=async()=>{
  const msg=$('voice-status'),player=$('heard'),btn=$('process-voice');
  player.pause();player.hidden=true;
  if(player.src)URL.revokeObjectURL(player.src);
  btn.disabled=true;
  try{
    const decode=async(id,max,stereo)=>{
      const file=$(id).files[0];
      if(!file&&id==='turns')return new Float32Array();
      if(!file||file.size>20000000)throw Error('Choose both required recordings, under 20 MB each.');
      const ctx=new OfflineAudioContext(2,1,16000);
      const raw=await ctx.decodeAudioData(await file.arrayBuffer());
      const n=Math.floor(Math.min(raw.length,16000*max)/(stereo?96:1))*(stereo?96:1);
      const x=new Float32Array(n*(stereo?2:1));
      const a=raw.getChannelData(0),b=raw.getChannelData(1%raw.numberOfChannels);
      const clip=v=>Math.min(1,Math.max(-1,v));
      for(let i=0;i<n;i++)if(stereo){x[2*i]=clip(a[i]);x[2*i+1]=clip(b[i])}else x[i]=clip((a[i]+b[i])/2);
      return x;
    };
    const [mix,ref,turns]=await Promise.all([decode('two',12,true),decode('one',5),decode('turns',24)]);
    if(mix.length<48000||ref.length<32000)throw Error('Use at least 1.5 seconds of overlap and two seconds of solo voice.');
    msg.textContent='Separating the speakers locally, then playing the room through QNX…';
    const body=new Blob([new Uint32Array([mix.length/2,ref.length,turns.length]),mix,ref,turns]);
    const r=await fetch('/focus',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body});
    if(!r.ok)throw Error(r.status===422?'No confident match. Try clearer speech or more turns.':r.status===409?'Another recording is playing through QNX.':'No verified result. Check the guest and local voice models.');
    player.src=wav(new Float32Array(await r.arrayBuffer()));player.volume=.4;player.hidden=false;
    msg.textContent=(turns.length?'Conversation partner':'Voice sample')+' · '+r.headers.get('X-Blocks')+' blocks returned. Compare by ear. Matches can be wrong.';
  }catch(e){msg.textContent=e.message}finally{btn.disabled=false}
};
