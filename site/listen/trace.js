'use strict';
const $=id=>document.getElementById(id),canvas=$('scope'),ctx=canvas.getContext('2d');
const colors={BIG:'#baffde',SMALL:'#ffbc88',RAW:'#bdc8cd',out:'#f2c9ff',safety:'#ffda56',io:'#8bc7ff',other:'#788995'};
const units={BIG:'Main',SMALL:'Backup',RAW:'Raw',out:'Output',safety:'Alarm check',io:'Input',other:'Other'};
let trace,mid=0,span=300;
for(const [name,label] of Object.entries(units)){
 const item=document.createElement('span');
 item.style.setProperty('--color',colors[name]);item.textContent=label;$('key').append(item);
}
const color=name=>colors[name==='ai-big'?'BIG':name==='ai-small'?'SMALL':name]||colors.other;
const sign=x=>(x>0?'+':'')+Number(x.toFixed(2))+' ms';
function draw(){
 if(!trace)return;
 const w=canvas.clientWidth,dpr=devicePixelRatio||1,left=56;
 canvas.width=w*dpr;canvas.height=294*dpr;ctx.scale(dpr,dpr);
 span=1200/2**Number($('zoom').value);
 mid=Math.max(-300+span/2,Math.min(900-span/2,Number($('center').value)));
 const x=ms=>left+(w-left)*(.5+(ms-mid)/span);
 ctx.font='12px ui-monospace,monospace';ctx.textBaseline='middle';
 for(let i=0;i<5;i++){
   ctx.fillStyle='#29404e';ctx.fillRect(left,41+i*49,w-left,29);
   ctx.fillStyle='#e4eeeb';ctx.fillText(i?'CPU '+(i-1):'Audio',1,56+i*49);
 }
 ctx.save();ctx.beginPath();ctx.rect(left,0,w-left,294);ctx.clip();
 for(const [time,duration,cpu,name] of trace.spans){
   ctx.fillStyle=color(name);ctx.fillRect(x(time/1000),90+cpu*49,Math.max(1,(w-left)*duration/(span*1000)),29);
 }
 for(const [t,seq,step] of trace.blocks){
   ctx.fillStyle=colors[step];ctx.beginPath();ctx.arc(x(t/1000),56,Math.min(5,Math.max(1.2,(w-left)*2/span)),0,2*Math.PI);ctx.fill();
 }
 ctx.fillStyle='#ff9463';ctx.fillRect(x(0)-1,28,2,246);
 const selected=Number($('center').value);
 ctx.fillStyle='#ffffffaa';ctx.fillRect(x(selected),28,1,246);
 ctx.restore();
 ctx.fillStyle='#c7d7dc';
 ctx.fillText(sign(mid-span/2),left,17);ctx.textAlign='right';ctx.fillText(sign(mid+span/2),w,17);
 ctx.textAlign='left';
 const [t,seq,step,peak,repeat]=trace.blocks.reduce((best,r)=>Math.abs(r[0]-1000*selected)<Math.abs(best[0]-1000*selected)?r:best);
 $('probe').textContent=sign(t/1000)+' · Block '+seq+' · '+units[step]+(repeat?' (repeat)':'')+' · Peak '+(20*Math.log10(peak)).toFixed(1)+' dBFS';
 $('range').textContent=span+' ms window';
}
$('center').oninput=$('zoom').oninput=draw;
$('reset').onclick=()=>{$('center').value=0;$('zoom').value=2;draw()};
canvas.onclick=e=>{$('center').value=mid+span*((e.offsetX-56)/(canvas.clientWidth-56)-.5);draw()};
window.addEventListener('resize',draw);
fetch('listen/dispatch.json').then(r=>r.json()).then(r=>{
 trace=r;
 $('caption').textContent='Worker '+r.pids[0]+' exited. The supervisor started '+r.pids[1]+'. Across the full capture, '+r.received.toLocaleString('en-US')+' blocks returned and '+r.silent_blocks+' were entirely zero.';
 $('clock').textContent='The kernel logged the worker’s main thread death '+r.death_us.toFixed(1)+' µs after the request timestamp. Clock offset changed by '+Math.abs(r.drift_ns).toFixed(1)+' ns across the trace.';
 draw();
}).catch(()=>{$('range').textContent='Recording unavailable. Open through Listen.command or the hosted site.'});
