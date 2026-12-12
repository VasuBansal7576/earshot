'use strict';
const names={kitchen:'Kitchen',cafe:'Café',park:'Park',home_alone:'Home',street:'Street',talk_with_friend:'Conversation'};
const source=s=>s.scene+(s.id<6?'':'_'+String(s.id).padStart(2,'0'));
for(const s of scenes){
 const option=new Option(names[s.scene]+' / '+String(s.id).padStart(2,'0'),source(s));
 option.dataset.id=s.id;
 $('room').add(option);
}
const wanted=new URLSearchParams(location.search).get('scene');
$('room').value=source(scenes.find(s=>String(s.id)===wanted)??scenes[3]);
let activeDownload,recordingMeta;
async function digest(bytes){
 const result=await crypto.subtle.digest('SHA-256',bytes);
 return Array.from(new Uint8Array(result),b=>b.toString(16).padStart(2,'0')).join('');
}
async function recorded(name,signal){
 const [info,clip]=await Promise.all(['index.json',name+'.flac'].map(f=>fetch('audio/studio/'+f,{signal})));
 if(!info.ok||!clip.ok)throw Error('The QNX recording is unavailable.');
 const data=(await info.json())[name],file=await clip.arrayBuffer();
 if(!data||data.frames!==96000||!(data.scale>0&&data.scale<=.001)||file.byteLength!==data.bytes||
    await digest(file)!==data.flac)throw Error('Recording damaged or out of date. Please reload.');
 if(signal.aborted)return;
 // Packed as 22 consecutive mono channels so the decoder never remixes the stems.
 const decoded=await new OfflineAudioContext(1,1,16000).decodeAudioData(file);
 if(signal.aborted)return;
 if(decoded.numberOfChannels!==1||decoded.sampleRate!==16000||decoded.length!==22*data.frames)
   throw Error('Incomplete recording.');
 const x=decoded.getChannelData(0),raw=new Int16Array(x.length);
 // Browser decoders can map +32767 to either 1 or 32767/32768.
 // Accept a conversion only when every byte matches the signed source.
 let matched=false;
 for(const positive of [32767,32768]){
   for(let i=0;i<x.length;i++)raw[i]=Math.round(x[i]*(x[i]<0?32768:positive));
   if(await digest(raw.buffer)===data.pcm){matched=true;break}
 }
 if(!matched)throw Error('The decoded samples differ from the QNX recording.');
 if(signal.aborted)return;
 for(let i=0;i<x.length;i++)x[i]=raw[i]*data.scale;
 return x;
}
let previousScene=$('room').value;
function clearSource(){
 activeDownload?.abort();
 ++request;
 recordingMeta=null;
 stop();
 if(buffers)for(const buf of buffers)for(let ear=0;ear<buf.numberOfChannels;ear++)buf.getChannelData(ear).fill(0);
 if(channels)for(const parts of channels)for(const track of parts)track.fill(0);
 original?.fill(0);
 offset=0;buffers=channels=original=null;$('seeker').value=0;
 window.dispatchEvent(new Event('mixchange'));
 $('play').disabled=true;$('elapsed').textContent='0.0 s';
 document.querySelector('.ruler div').style.width='0%';
 $('personal-return').hidden=true;
 $('private-option')?.remove();
}
function customSource(data,len,kind){
 const label=['','Scene · tab','My clip · tab','My clip · QNX'][kind];
 recordingMeta={kind,scene:kind===1?Number([...$('room').options].find(o=>o.value===previousScene).dataset.id):255};
 const option=new Option(label,'private');
 option.id='private-option';option.disabled=true;
 $('room').add(option);
 $('room').value=option.value;
 $('ab').hidden=true;
 $('personal-return').hidden=false;
 prepare(data,len);
 $('message').textContent=label+' · '+(len/16000).toFixed(2)+' s. Start quietly. Use Solo to check any estimate.';
}
$('personal-return').onclick=()=>{
 $('room').value=previousScene;
 $('room').focus();
 load();
};
async function load(file){
 window.dispatchEvent(new Event('studio-source'));
 if($('room').value && $('room').value!=='private')previousScene=$('room').value;
 clearSource();
 const job=activeDownload=new AbortController();
 const id=request;
 try{
  $('ab').hidden=!!file;
  if(file){
   if(file.size>20000000)throw Error('Choose a file under 20 MB.');
   $('message').textContent='Rendering all four groups on QNX…';
   const interleaved=await EarshotAudio.decode(file,12);
   if(id!==request)return;
   const len=interleaved.length/2,x=new Float32Array(len*22);
   for(let i=0;i<len;i++){x[i]=interleaved[2*i];x[i+len]=interleaved[2*i+1]}
   const r=await fetch('/studio',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:interleaved,signal:job.signal});
   if(!r.ok)throw Error('Guest unavailable or busy. Try again after other captures finish.');
   const y=new Float32Array(await r.arrayBuffer());if(id!==request)return;
   if(y.length!==20*len)throw Error('Incomplete recording.');
   x.set(y,len*2);customSource(x,len,3);
  }else{
   const name=$('room').value;
   $('ab').href='index.html?scene='+$('room').selectedOptions[0].dataset.id+'#listen';
   $('message').textContent='Loading the QNX recording…';
   const pcm=await recorded(name,job.signal);
   if(id!==request)return;
   recordingMeta={kind:0,scene:Number($('room').selectedOptions[0].dataset.id)};
   prepare(pcm,96000);
  }
 }catch(e){if(id===request)$('message').textContent=e.message+' Open the listening room via Listen.command or the hosted site.'}
}
$('room').onchange=()=>load();
if(document.body.dataset.local){
 $('upload-panel').hidden=false;
 $('studio-file').onchange=()=>{const file=$('studio-file').files[0];if(file)load(file);$('studio-file').value=''};
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
window.addEventListener('DOMContentLoaded',()=>load(),{once:true});
function openStudioPanel(){
 if(location.hash==='#personal'||location.hash==='#save-project'){
  const target=$(location.hash.slice(1));
  target.open=true;
  target.scrollIntoView({block:'start'});
 }
}
window.addEventListener('hashchange',openStudioPanel);
window.addEventListener('DOMContentLoaded',openStudioPanel,{once:true});
