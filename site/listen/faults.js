'use strict';
const $=id=>document.getElementById(id);
const colors=['#d5c19e','#baffde','#75abff'],lanes=['Room','Backup','Main'];
const labels={kill:'Stop worker',hang:'Pause worker',cpu_storm:'CPU load',inject_siren:'Siren',loud_attack:'Gain spike'};
const fmt=n=>n.toLocaleString('en-US');
function canvas(id){
 const c=$(id),w=c.clientWidth,h=c.clientHeight,ratio=devicePixelRatio||1;
 c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);
 const g=c.getContext('2d');g.scale(ratio,ratio);return {g,w,h};
}
async function main(){
 const first=new URLSearchParams(location.search).get('run')==='first';
 $(first?'original':'latest').setAttribute('aria-current','page');
 const folder=first?'listen/':'listen/qplms/';
 if(!first)for(const a of document.querySelectorAll('a[href^="../docs/evidence/full/"]')){
  a.href=a.href.replace('/evidence/full/','/evidence/revision/soak/');
 }
 const [r,file]=await Promise.all([fetch(folder+'events.json'),fetch(folder+'ticks.u32')]);
 if(!r.ok||!file.ok)throw Error('Missing recording');
 const data=await r.json(),buf=await file.arrayBuffer();
 if(buf.byteLength!==data.ticks*4)throw Error('Incomplete recording');
 if(globalThis.crypto?.subtle){
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',buf));
  if(Array.from(hash,v=>v.toString(16).padStart(2,'0')).join('')!==data.sha256)throw Error('Recording hash mismatch');
 }
 const ticks=new Uint32Array(buf),n=ticks.length,seq=new Int32Array(n);
 const ms=i=>(ticks[i]&0xfffffff)/1000,lane=i=>(ticks[i]>>>28)&3,held=i=>ticks[i]>>>31;
 let s=-1;
 for(let i=0;i<n;i++){if(!held(i))s++;seq[i]=s}
 if(s+1!==data.blocks)throw Error('Source count mismatch');
 const kind=$('kind'),events=$('event'),slider=$('cursor'),range=$('range');
 $('headline').textContent=fmt(data.blocks)+' source blocks. '+fmt(n-data.blocks)+' extra ticks with the input held. The longest interval between outputs was '+ms(data.slowest).toFixed(1)+' ms. The target was 6 ms.';
 range.max=n-1;
 const groups={};
 for(const ev of data.events)(groups[ev[1]]??=[]).push(ev);
 kind.add(new Option('Entire run','all'));
 for(const key of Object.keys(labels)){
  if(groups[key])kind.add(new Option(labels[key]+' ('+fmt(groups[key].length)+')',key));
 }
 let a,b,index,peak,overview;
 function overviewDraw(){
  const {w,h,g}=canvas('global');
  overview=[];
  for(let x=0;x<w;x++){
   const l=Math.floor(x*n/w),r=Math.floor((x+1)*n/w);
   let at=l;
   for(let j=l+1;j<r;j++)if(ms(j)>ms(at))at=j;
   overview.push(at);
   const y=h*Math.sqrt(ms(at)/ms(data.slowest));
   g.fillStyle=ms(at)>12?'#ff9463':'#7997a0';g.fillRect(x,h-y,1,y);
  }
 }
 function plot(){
  const {w,h,g}=canvas('scope'),d=w/(b-a),height=h-56,top=Math.max(15,ms(peak)*1.04);
  g.font='12px monospace';g.fillStyle='#dce9ed';
  g.fillText('Peak '+ms(peak).toFixed(2)+' ms',0,13);
  const y=v=>height+24-height*v/top;
  g.fillStyle='#70909b';g.fillRect(0,y(6),w,1);
  for(let i=a;i<b;i++){
   const x=(i-a)*d,v=ms(i);
   g.fillStyle=colors[lane(i)];g.fillRect(x,h-22,Math.max(1,d),8);
   if(held(i)){g.fillStyle='#fcf7ed';g.fillRect(x,h-10,Math.max(1,d),5)}
   if(v<=12){g.fillStyle=colors[lane(i)];g.fillRect(x,y(v),Math.max(1,d-.6),v*height/top)}
  }
  for(let i=a;i<b;i++)if(ms(i)>12){
   g.fillStyle='#ff9463';g.fillRect((i-a)*d,y(ms(i)),Math.max(1,d-.6),ms(i)*height/top);
  }
  g.fillStyle='#fff';g.fillRect((index-a+.5)*d-1,20,2,h-20);
  $('readout').textContent='Tick '+fmt(index+1)+' · source '+fmt(seq[index])+' · '+lanes[lane(index)]+' · '+(index?ms(index).toFixed(3)+' ms':'first tick')+(held(index)?' · input held':'')+((ticks[index]>>>30)&1?' · alarm flag':'');
  range.value=index;slider.value=index;
 }
 function focus(l,r,selected,description){
  a=Math.max(0,l);b=Math.min(n,r);peak=a;let late=0;
  for(let i=a;i<b;i++){if(ms(i)>ms(peak))peak=i;if(ms(i)>12)late++}
  slider.min=a;slider.max=b-1;index=selected??peak;
  $('summary').textContent=description+' · '+fmt(b-a)+' ticks · '+late+' intervals over 12 ms';
  plot();
 }
 function jump(i){
  kind.value='all';events.replaceChildren(new Option('Free selection',''));events.disabled=true;
  focus(i-69,i+70,i,'Near tick '+fmt(i+1));
 }
 function event(){
  const [id,key,l,r,hold]=groups[kind.value][Number(events.value)];
  focus(l,r,null,labels[key]+' · request '+id+(hold?' · '+hold+' ms requested':''));
 }
 kind.onchange=()=>{
  if(kind.value==='all'){jump(index);return}
  events.disabled=false;events.replaceChildren();
  groups[kind.value].forEach(([id],i)=>events.add(new Option('Request '+id,i)));
  event();
 };
 events.onchange=event;
 slider.oninput=()=>{index=+slider.value;plot()};
 range.oninput=()=>jump(+range.value);
 $('longest').onclick=()=>jump(data.slowest);
 $('scope').onclick=e=>{index=Math.max(a,Math.min(b-1,a+Math.floor(e.offsetX*(b-a)/$('scope').clientWidth)));plot()};
 $('global').onclick=e=>jump(overview[Math.min(overview.length-1,Math.max(0,Math.floor(e.offsetX)))]);
 $('panel').disabled=false;
 overviewDraw();jump(data.slowest);
 window.addEventListener('resize',()=>{overviewDraw();plot()});
}
main().catch(e=>{$('headline').textContent=e.message+'. Open this page through Listen.command or the hosted site.'});
