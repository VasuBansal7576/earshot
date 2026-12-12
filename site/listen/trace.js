'use strict';
const $=id=>document.getElementById(id),canvas=$('scope'),ctx=canvas.getContext('2d');
const colors={BIG:'#baffde',SMALL:'#ffbc88',RAW:'#bdc8cd',out:'#f2c9ff',safety:'#ffda56',io:'#8bc7ff',other:'#788995'};
const units={BIG:'Main',SMALL:'Backup',RAW:'Direct',out:'Output',safety:'Alarm check',io:'Input',other:'Other'};
const grid=document.createElement('canvas'),ink=grid.getContext('2d'),left=56;
let trace,track=[],mid=0,span=300,speed=.25,layout='',painted=-1,point=0;
for(const [name,label] of Object.entries(units)){
 const item=document.createElement('span');
 item.style.setProperty('--color',colors[name]);item.textContent=label;$('key').append(item);
}
const color=name=>colors[name==='ai-big'?'BIG':name==='ai-small'?'SMALL':name]||colors.other;
const sign=x=>(x>0?'+':'')+Number(x.toFixed(2))+' ms';
const nearest=(items,value)=>items.reduce((best,r)=>Math.abs(r[0]-1000*value)<Math.abs(best[0]-1000*value)?r:best);
function draw(){
 if(!trace)return;
 const w=canvas.clientWidth,dpr=Math.min(devicePixelRatio||1,2);
 if(w<=left)return;
 span=1200/2**Number($('zoom').value);
 const chosen=Number($('center').value);
 if(!player.playing||Math.abs(chosen-mid)>.44*span)mid=Math.max(-300+span/2,Math.min(900-span/2,chosen));
 const x=ms=>left+(w-left)*(.5+(ms-mid)/span);
 const key=[w,dpr,mid,span].join('_');
 if(layout!==key){
   layout=key;
   const width=Math.round(w*dpr),height=Math.round(294*dpr);
   if(grid.width!==width||grid.height!==height){
     grid.width=canvas.width=width;grid.height=canvas.height=height;
   }
   ink.setTransform(dpr,0,0,dpr,0,0);ink.clearRect(0,0,w,294);
   ink.font='12px ui-monospace,monospace';ink.textBaseline='middle';
   for(let i=0;i<5;i++){
     ink.fillStyle='#29404e';ink.fillRect(left,41+i*49,w-left,29);
     ink.fillStyle='#e4eeeb';ink.fillText(i?'CPU '+(i-1):'Audio',1,56+i*49);
   }
   ink.save();ink.beginPath();ink.rect(left,0,w-left,294);ink.clip();
   for(const [time,duration,cpu,name] of trace.spans){
     if(time+duration<(mid-span/2)*1000||time>(mid+span/2)*1000)continue;
     ink.fillStyle=color(name);ink.fillRect(x(time/1000),90+cpu*49,Math.max(1,(w-left)*duration/(span*1000)),29);
   }
   for(const [t,seq,step] of trace.blocks){
     ink.fillStyle=colors[step];ink.beginPath();ink.arc(x(t/1000),56,Math.min(5,Math.max(1.2,(w-left)*2/span)),0,2*Math.PI);ink.fill();
   }
   ink.fillStyle='#ff9463';ink.fillRect(x(0)-1,28,2,246);
   ink.restore();
   ink.fillStyle='#c7d7dc';
   ink.fillText(sign(mid-span/2),left,17);ink.textAlign='right';ink.fillText(sign(mid+span/2),w,17);
   ink.textAlign='left';
   $('range').textContent=span+' ms window';
 }
 ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(grid,0,0);
 ctx.setTransform(dpr,0,0,dpr,0,0);
 ctx.fillStyle='#ffffffbf';ctx.fillRect(x(chosen),28,1,246);
 const [t,seq,step,peak,repeat]=nearest(trace.blocks,chosen);
 $('probe').textContent=sign(t/1000)+' · Block '+seq+' · '+units[step]+(repeat?' (repeat)':'')+' · Peak '+(20*Math.log10(peak)).toFixed(1)+' dBFS';
}
const player=new EarshotPlayer((t,playing)=>{
  $('run').textContent=playing?'Ⅱ Pause':'▶ Follow audio';
  if(!playing)return;
  const b=Math.floor(t/.006);
  if(b===painted)return;
  painted=b;
  const first=track[0][1], last=track.at(-1)[1];
  if(b>last){player.pause();point=0;return}
  const row=track[Math.max(0,b-first)];
  if(!row)return;
  point=b;
  $('center').value=row[0]/1000;draw();
},.28);
function seek(value){
  if(!trace)return;
  player.pause();painted=-1;
  $('center').value=value;
  point=nearest(track,Number($('center').value))[1];
  draw();
}
$('center').oninput=()=>seek($('center').value);
$('zoom').oninput=draw;
$('reset').onclick=()=>{$('zoom').value=2;seek(0);point=0};
canvas.onclick=e=>seek(mid+span*((e.offsetX-left)/(canvas.clientWidth-left)-.5));
canvas.onkeydown=e=>{
  if(!trace||!['ArrowLeft','ArrowRight'].includes(e.key))return;
  e.preventDefault();
  const k=trace.blocks.indexOf(nearest(trace.blocks,+$('center').value));
  const target=trace.blocks[k+(e.key==='ArrowLeft'?-1:1)];
  if(target)seek(target[0]/1000);
};
$('run').onclick=async()=>{
  if(player.playing){player.pause();return}
  painted=-1;
  player.seek((point||track[0][1])*.006,speed);
  try{await player.play()}catch{$('sound-status').textContent='Cannot start playback.'}
};
function setSpeed(rate) {
  speed=rate;
  $('listen-quarter').setAttribute('aria-pressed',String(rate===.25));
  $('listen-real').setAttribute('aria-pressed',String(rate===1));
  if(player.playing)player.seek(player.time(),rate);
}
$('listen-real').onclick=()=>setSpeed(1);
$('listen-quarter').onclick=()=>setSpeed(.25);
window.addEventListener('resize',draw);
(async()=>{
  try{
    const manifest=await fetch('listen/crash/index.json').then(r=>r.json());
    const key=new URLSearchParams(location.search).get('take');
    const take=manifest.takes.find(t=>t.id===key)||manifest.takes[0];
    $('back').href='index.html?take='+take.id+'#fault';
    $('plotted').href='listen/'+take.dispatch;
    $('chrome').href='../docs/evidence/field/'+take.kernel;
    const r=await fetch($('plotted').href).then(r=>r.json());
    if(r.pids.join()!==take.pids.join())throw Error('Wrong session');
    track=r.blocks.filter(row=>!row[4]);
    if(!track.every((row,i)=>row[1]===track[0][1]+i))throw Error('Nonconsecutive packets');
    trace=r;
    $('caption').textContent='Worker '+r.pids[0]+' exited. The supervisor started '+r.pids[1]+'. Across the full capture, '+r.received.toLocaleString('en-US')+' blocks returned and '+r.silent_blocks+' were entirely zero.';
    $('clock').textContent='The kernel logged the worker’s main thread death '+r.death_us.toFixed(1)+' µs after the request timestamp. Clock offset changed by '+Math.abs(r.drift_ns).toFixed(1)+' ns across the trace.';
    draw();
    traceLesson(take,trace,track,seek).catch(()=>{
      $('quiz').hidden=true;
    });
    player.set([await EarshotAudio.evidence(take.files.out)]);
    $('run').disabled=false;
    $('sound-status').textContent='QNX output · '+(track.length*.006).toFixed(3)+' s';
  }catch{
    if(!trace)$('range').textContent='Open through Listen.command or the hosted site.';
    $('sound-status').textContent='Recording unavailable.';
  }
})();
