'use strict';
const $=id=>document.getElementById(id);
const names={kitchen:'Kitchen',cafe:'Café',park:'Park',home_alone:'Home',street:'Street',talk_with_friend:'Conversation'};
const source=s=>s.scene+(s.id<6?'':'_'+String(s.id).padStart(2,'0'));
for(const s of scenes){
 const option=new Option(names[s.scene]+' / '+String(s.id).padStart(2,'0'),source(s));
 option.dataset.id=s.id;
 $('room').add(option);
}
const wanted=new URLSearchParams(location.search).get('scene');
$('room').value=source(scenes.find(s=>String(s.id)===wanted)??scenes[3]);
const labels=['Alarm clock','Baby cry','Birds','Car horn','Cat','Rooster','Typing','Crickets','Dog','Door knock','Breaking glass','Gunshot','Hammer','Music','Ocean','Singing','Siren','Speech','Thunderstorm','Toilet flush','Remainder'];
const order=[17,2,20,13,3,16,...labels.map((_,i)=>i).filter(i=>![17,2,20,13,3,16].includes(i))];
const rows=[],levels=Array(21).fill(0),sources=[],gains=[];
let original,buffers,lastDraw=-1,master,clip,frame,context,channels,n,solo=-1,started=0,offset=0,playing=false,request=0;
for(const i of order){
 const row=document.createElement('div');row.className='channel';
 row.innerHTML='<label for="ch'+i+'">'+labels[i]+'</label><output>0 dB</output><input type="range" id="ch'+i+'" min="-60" max="12" step="1" value="0"><button aria-label="Solo '+labels[i]+'" aria-pressed="false">Solo</button><div class="energy"><div></div></div>';
 $('bank').append(row);
 const input=row.querySelector('input'),button=row.querySelector('button');
 rows[i]={input,button,output:row.querySelector('output'),meter:row.querySelector('.energy div')};
 input.oninput=()=>{levels[i]=Number(input.value);solo=-1;setMix()};
 button.onclick=()=>{solo=solo===i?-1:i;setMix()};
}
function setMix(preset){
 if(preset){
   solo=-1;levels.fill(preset==='room'?0:preset==='mute'?-60:-22);
   if(preset==='birds'||preset==='speech')levels[17]=4;
   if(preset==='birds')levels[2]=9;
 }
 document.querySelectorAll('[data-mix]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mix===preset)));
 rows.forEach(({input,output,button},i)=>{
   input.value=levels[i];output.textContent=levels[i]===-60?'Muted':(levels[i]>0?'+':'')+levels[i]+' dB';
   button.setAttribute('aria-pressed',String(solo===i));
   const g=solo>=0?Number(i===solo):levels[i]===-60?0:10**(levels[i]/20);
   if(gains[i])gains[i].gain.setTargetAtTime(g,context.currentTime,.012)
 });
 window.dispatchEvent(new Event('mixchange'));
}
function now(){return playing?(offset+context.currentTime-started)%(n/16000):offset}
function stop(){
 if(playing)offset=Math.max(0,now());playing=false;
 cancelAnimationFrame(frame);
 master?.disconnect();clip?.disconnect();
 for(const src of sources){src.stop();src.disconnect()}
 gains.forEach(g=>g.disconnect());sources.length=gains.length=0;$('play').textContent='Play loop';
 rows.forEach(r=>r.meter.style.transform='scaleX(0)');
}
function draw(stamp=0){
 if(!playing)return;
 frame=requestAnimationFrame(draw);
 if(stamp>0&&stamp-lastDraw<40)return;
 lastDraw=stamp;
 const t=Math.max(0,now()),start=Math.floor(t*16000);
 $('elapsed').textContent=t.toFixed(1)+' s';document.querySelector('.ruler div').style.width=100*start/n+'%';
 rows.forEach((row,i)=>{
   let power=0;const x=channels[i][0];for(let j=0;j<480;j++)power+=x[(start+j)%n]**2;
   row.meter.style.transform='scaleX('+Math.min(1,Math.max(0,1+10*Math.log10(power/480+1e-12)/70))+')'
 });
 $('seeker').value=1000*start/n;
}
$('seeker').oninput=()=>{
 if(!channels)return;
 const resume=playing;stop();
 offset=Number($('seeker').value)*n/16000000;
 $('elapsed').textContent=offset.toFixed(1)+' s';
 document.querySelector('.ruler div').style.width=100*offset*16000/n+'%';
 if(resume)$('play').click();
};
$('play').onclick=async()=>{
 if(playing){stop();return}
 if(!channels)return;
 window.dispatchEvent(new Event('studio-preview'));
 const id=request;
 context??=new AudioContext();await context.resume();
 if(id!==request||playing)return;
 master=context.createGain();master.gain.value=.45;
 clip=context.createWaveShaper();clip.curve=Float32Array.of(-.5,-.5,0,.5,.5);
 master.connect(clip).connect(context.destination);
 buffers??=channels.map(parts=>{
   const buffer=context.createBuffer(parts.length,n,16000);
   parts.forEach((x,i)=>buffer.copyToChannel(x,i));
   return buffer;
 });
 for(const buffer of buffers) {
   const src=context.createBufferSource(),gain=context.createGain();
   src.buffer=buffer;src.loop=true;gain.gain.value=0;
   src.connect(gain).connect(master);sources.push(src);gains.push(gain);
 }
 gains.forEach((g,i)=>g.gain.value=solo>=0?Number(i===solo):levels[i]===-60?0:10**(levels[i]/20));
 started=context.currentTime+.035;sources.forEach(s=>s.start(started,offset));
 playing=true;$('play').textContent='Pause';draw();
};
document.querySelectorAll('[data-mix]').forEach(b=>b.onclick=()=>setMix(b.dataset.mix));
function prepare(data,len){
 n=len;if(!Number.isInteger(n)||n<=0||data.length!==22*n||!data.every(Number.isFinite))throw Error('Incomplete recording.');
 original=new Float32Array(2*n);
 for(let i=0;i<n;i++){original[2*i]=data[i];original[2*i+1]=data[i+n]}
 channels=Array.from({length:20},(_,i)=>[data.subarray((i+2)*n,(i+3)*n)]);
 const rest=[data.slice(0,n),data.slice(n,2*n)];
 for(const [stem] of channels)for(const ear of rest)for(let i=0;i<n;i++)ear[i]-=stem[i];
 channels.push(rest);setMix('room');$('play').disabled=false;window.dispatchEvent(new Event('studio-ready'));
 $('message').textContent='Start at low volume. The loop previews 20 sounds and a stereo remainder. Solo plays one estimate at its original level.';
}
let activeDownload;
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
async function load(file){
 activeDownload?.abort();
 const job=activeDownload=new AbortController();
 const id=++request;stop();offset=0;buffers=channels=original=null;$('seeker').value=0;
 window.dispatchEvent(new Event('mixchange'));
 $('play').disabled=true;$('elapsed').textContent='0.0 s';
 document.querySelector('.ruler div').style.width='0%';
 try{
  $('ab').hidden=!!file;
  if(file){
   if(file.size>20000000)throw Error('Choose a file under 20 MB.');
   $('message').textContent='Rendering all four groups on QNX…';
   const interleaved=await EarshotAudio.decode(file,12);
   if(id!==request)return;
   const len=interleaved.length/2,x=new Float32Array(len*22);
   for(let i=0;i<len;i++){x[i]=interleaved[2*i];x[i+len]=interleaved[2*i+1]}
   const r=await fetch('/studio',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:interleaved});
   if(!r.ok)throw Error('Guest unavailable or busy. Try again after other captures finish.');
   const y=new Float32Array(await r.arrayBuffer());if(id!==request)return;
   if(y.length!==20*len)throw Error('Incomplete recording.');
   x.set(y,len*2);$('room').selectedIndex=-1;prepare(x,len);
  }else{
   const name=$('room').value;
   $('ab').href='index.html?scene='+$('room').selectedOptions[0].dataset.id+'#listen';
   $('message').textContent='Loading the QNX recording…';
   const pcm=await recorded(name,job.signal);
   if(id!==request)return;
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
