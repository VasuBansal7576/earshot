'use strict';
$('local').innerHTML='<strong>Run a clip on this Mac</strong><p class="note">Choose a short audio file. The first 12 seconds go to the local QNX guest. Temporary bridge files are removed after processing. No microphone access.</p><button id="upload" class="localbtn">Choose audio</button> <input type="file" hidden id="audiofile" accept="audio/*"><button class="link" id="example">Use kitchen sample</button><p class="note" role="status" id="feedback"></p><div id="listenback" hidden><label>Input<audio controls></audio></label><label>QNX output<audio controls></audio></label></div>';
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
 main.pause();fault.pause();players.forEach(a=>{a.pause();if(a.src)URL.revokeObjectURL(a.src)});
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
