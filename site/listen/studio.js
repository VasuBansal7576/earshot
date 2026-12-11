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
let master,clip,frame,context,channels,n,solo=-1,started=0,offset=0,playing=false,request=0;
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
 if(preset){solo=-1;levels.fill(preset==='room'?0:-22);levels[17]=preset==='room'?0:4;if(preset==='birds')levels[2]=9}
 document.querySelectorAll('[data-mix]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mix===preset)));
 rows.forEach(({input,output,button},i)=>{
   input.value=levels[i];output.textContent=levels[i]===-60?'Muted':(levels[i]>0?'+':'')+levels[i]+' dB';
   button.setAttribute('aria-pressed',String(solo===i));
   const g=solo>=0?Number(i===solo):levels[i]===-60?0:10**(levels[i]/20);
   if(gains[i])gains[i].gain.setTargetAtTime(g,context.currentTime,.012)
 });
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
function draw(){
 if(!playing)return;
 const t=Math.max(0,now()),start=Math.floor(t*16000);
 $('elapsed').textContent=t.toFixed(1)+' s';document.querySelector('.ruler div').style.width=100*start/n+'%';
 rows.forEach((row,i)=>{
   let power=0;const x=channels[i][0];for(let j=0;j<480;j++)power+=x[(start+j)%n]**2;
   row.meter.style.transform='scaleX('+Math.min(1,Math.max(0,1+10*Math.log10(power/480+1e-12)/70))+')'
 });
 frame=requestAnimationFrame(draw);
}
$('play').onclick=async()=>{
 if(playing){stop();return}
 if(!channels)return;
 const id=request;
 context??=new AudioContext();await context.resume();
 if(id!==request||playing)return;
 master=context.createGain();master.gain.value=.45;
 clip=context.createWaveShaper();clip.curve=Float32Array.of(-.5,-.5,0,.5,.5);
 master.connect(clip).connect(context.destination);
 for(const parts of channels){
   const buffer=context.createBuffer(parts.length,n,16000);
   parts.forEach((x,i)=>buffer.copyToChannel(x,i));
   const src=context.createBufferSource(),gain=context.createGain();
   src.buffer=buffer;src.loop=true;gain.gain.value=0;
   src.connect(gain).connect(master);sources.push(src);gains.push(gain);
 }
 setMix(document.querySelector('[data-mix][aria-pressed=true]')?.dataset.mix);
 started=context.currentTime+.035;sources.forEach(s=>s.start(started,offset));
 playing=true;$('play').textContent='Pause';draw();
};
document.querySelectorAll('[data-mix]').forEach(b=>b.onclick=()=>setMix(b.dataset.mix));
function prepare(data,len){
 n=len;if(!Number.isInteger(n)||n<=0||data.length!==22*n||!data.every(Number.isFinite))throw Error('Incomplete recording.');
 channels=Array.from({length:20},(_,i)=>[data.subarray((i+2)*n,(i+3)*n)]);
 const rest=[data.slice(0,n),data.slice(n,2*n)];
 for(const [stem] of channels)for(const ear of rest)for(let i=0;i<n;i++)ear[i]-=stem[i];
 channels.push(rest);setMix('room');$('play').disabled=false;
 $('message').textContent='20 sound estimates + stereo remainder. Start at low volume. Solo plays a single estimate at its original gain.';
}
async function load(file){
 const id=++request;stop();offset=0;channels=null;$('play').disabled=true;$('elapsed').textContent='0.0 s';
 document.querySelector('.ruler div').style.width='0%';
 try{
  $('ab').hidden=!!file;
  if(file){
   if(file.size>20000000)throw Error('Choose a file under 20 MB.');
   $('message').textContent='Rendering all four groups on QNX…';
   const raw=await new OfflineAudioContext(2,1,16000).decodeAudioData(await file.arrayBuffer());
   const len=Math.floor(Math.min(raw.length,192000)/96)*96;
   if(len<7680)throw Error('Choose at least half a second of audio.');
   const interleaved=new Float32Array(len*2),x=new Float32Array(len*22);
   for(let k=0;k<2;k++){
     const ch=raw.getChannelData(k%raw.numberOfChannels);
     for(let i=0;i<len;i++)x[k*len+i]=interleaved[2*i+k]=Math.min(1,Math.max(-1,ch[i]));
   }
   const r=await fetch('/studio',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:interleaved});
   if(!r.ok)throw Error('Guest unavailable or busy. Try again after other captures finish.');
   const y=new Float32Array(await r.arrayBuffer());if(id!==request)return;
   if(y.length!==20*len)throw Error('Incomplete recording.');
   x.set(y,len*2);prepare(x,len);$('room').selectedIndex=-1;
  }else{
   const name=$('room').value;
   $('ab').href='index.html?scene='+$('room').selectedOptions[0].dataset.id+'#listen';
   $('message').textContent='Loading the QNX recording…';
   const [index,pcm]=await Promise.all([fetch('audio/studio/index.json').then(r=>r.json()),fetch('audio/studio/'+name+'.pcm').then(r=>r.arrayBuffer())]);
   if(id!==request)return;
   prepare(Float32Array.from(new Int16Array(pcm),v=>v*index[name].scale),index[name].frames);
  }
 }catch(e){if(id===request)$('message').textContent=e.message+' Open the listening room via Listen.command or the hosted site.'}
}
$('room').onchange=()=>load();
if(document.body.dataset.local){
 $('upload-panel').hidden=false;
 $('studio-file').onchange=()=>{const file=$('studio-file').files[0];if(file)load(file);$('studio-file').value=''};
}
load();
