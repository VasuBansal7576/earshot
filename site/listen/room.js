'use strict';
const $=id=>document.getElementById(id);
const names={kitchen:'Kitchen',cafe:'Café',park:'Park',home_alone:'Home',street:'Street',talk_with_friend:'Conversation'};
const labels=['Original','Earshot','Fit only'];
const featured=[14,8,26];
const options=[...featured,...scenes.map(s=>s.id).filter(i=>!featured.includes(i))];
const title=s=>names[s.scene]+' / '+String(s.id).padStart(2,'0');
for(const i of options)$('scene').add(new Option(title(scenes[i]),i));
const diff=s=>s.score.earshot-s.score.unaided;
let current,mode=0,pair=true,ended=false,lastPaint=0,loadTask=null,loading=false,intent=0;
const buffered=location.protocol!=='file:' && !!window.OfflineAudioContext && !!window.AudioContext;
const main=buffered ? new EarshotPlayer((t,playing)=>{
 if(!playing||performance.now()-lastPaint>=28){lastPaint=performance.now();showMain()}
},.36) : new Audio();
const fault=new Audio();
fault.preload='none';
fault.volume=.36;
if(!buffered)main.volume=.36;
const elapsed=()=>buffered?main.time():main.currentTime||0;
const running=()=>buffered?main.playing:!main.paused;
const channel=()=>mode+($('sim').checked?3:0);
const src=k=>'audio/room/'+k+'.mp3';
const key=()=>current.id+($('sim').checked?'s':'')+'-'+mode;
if(location.protocol==='file:')for(const link of document.querySelectorAll('a[href^="lab.html"]'))link.href='https://vasubansal7576.github.io/earshot/site/lab.html'+link.hash;
const film=$('footage');
film.muted=true;
function syncVideo(){
 if(film.readyState && Math.abs(film.currentTime-fault.currentTime)>.09)film.currentTime=fault.currentTime;
}
fault.addEventListener('play',()=>{
 film.playbackRate=fault.playbackRate;syncVideo();
 film.play().catch(()=>{film.hidden=true});
});
fault.addEventListener('ratechange',()=>{film.playbackRate=fault.playbackRate});
fault.addEventListener('pause',()=>{film.pause();syncVideo()});
fault.addEventListener('seeked',syncVideo);
film.addEventListener('error',()=>{film.hidden=true});

const fmt=t=>(t||0).toFixed(2)+' s';
function draw(id,k,p){
 const canvas=$(id),g=canvas.getContext('2d'),ratio=Math.min(devicePixelRatio||1,2);
 const w=Math.round(canvas.clientWidth*ratio),h=Math.round(canvas.clientHeight*ratio);
 if(!w||!h)return;
 if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
 else g.clearRect(0,0,w,h);
 const data=peaks[k],dx=w/data.length;
 data.forEach((v,i)=>{
  const height=Math.max(5,v*h/100);
  g.fillStyle=i/data.length<p?'#baffde':'#ffffff86';
  if(k==='fault-0' && i>=58 && i<=60)g.fillStyle='#ff9463';
  g.fillRect(dx*i,(h-height)/2,dx*.65,height)
 });
 g.fillStyle='white';g.fillRect(Math.min(w-4,p*w),0,4,h)
}
function setText(id,text){if($(id).textContent!==text)$(id).textContent=text}
function showMain(){
 if(!current)return;
 const t=elapsed(),limit=(buffered?main.duration:0)||5.989;
 setText('time',fmt(t)+' / '+fmt(limit));
 $('seek').value=1000*t/limit;
 $('seek').setAttribute('aria-valuetext',fmt(t));
 draw('wave',key(),t/limit);
 setText('play',loading?'Cancel':running()?'Ⅱ Pause':t>0&&!ended?'▶ Resume':pair?'▶ Play both':'▶ Play '+labels[mode]);
 setText('status',loading?'Loading audio…':labels[mode]+(pair?' · '+(mode+1)+' of 2':' · Solo'));
 [...$('modes').children].forEach((b,i)=>{if(b.getAttribute('aria-pressed')!==String(i===mode))b.setAttribute('aria-pressed',i===mode)});
}
function showFault(){
 syncVideo();
 const t=fault.currentTime||0,b=Math.min(999,Math.floor(t/.006));
 $('scrub').value=t/6*1000;$('elapsed').textContent=t.toFixed(3)+' s';
 draw('trace','fault-0',t/6);
 [...$('zoom').children].forEach((e,i)=>e.classList.toggle('active',i===b-480));
 $('readout').textContent='Block '+(4250+b)+' · '+(b>=485&&b<500?'Backup model':b>=500?'Main model restored':'Main model')+' · '+(fault.playbackRate===1?'real time':'¼ speed');
 $('crash').textContent=fault.paused?'▶ Play crash':'Ⅱ Pause'
}
function pauseRoom(){
 ++intent;loading=false;main.pause();showMain();
}
function stopOther(){
 for(const a of document.querySelectorAll('audio'))a.pause();
 fault.pause();
 window.dispatchEvent(new Event('earshot-playback'));
}
function start(a){
 if(a===main){playRoom();return}
 pauseRoom();stopOther();
 a.play().catch(e=>{if(e.name!=='AbortError')setText('readout','Could not play the earlier recording.')});
}
function rewind(t){
 ended=false;
 if(buffered){if(main.data)main.seek(t)}
 else main.currentTime=t;
 showMain();
}
// All versions share one sample clock. The alternative sources are switched
// using short gain ramps, even when the hearing-loss simulation is changed.
function prepare(){
 if(!buffered){main.src=src(key());return}
 if(loadTask?.controller)loadTask.controller.abort();
 main.clear();
 const id=current.id,controller=new AbortController();
 const list=Array.from({length:current.levels.simulation?6:3},(_,k)=>String(id)+(k>=3?'s':'')+'-'+(k%3));
 const task=loadTask={controller};
 task.promise=(async()=>{
   const ctx=new OfflineAudioContext(2,1,16000);
   const decoded=await Promise.all(list.map(async k=>{
     const r=await fetch(src(k),{signal:controller.signal});
     if(!r.ok)throw Error('Audio unavailable');
     return ctx.decodeAudioData(await r.arrayBuffer());
   }));
   if(task!==loadTask)return;
   const frames=Math.min(...decoded.map(x=>x.length));
   if(frames<16e3*5.8||frames>16e3*6.2)throw Error('Recording is incomplete');
   main.set(decoded.map(b=>{
     const a=new Float32Array(frames*2),l=b.getChannelData(0),r=b.getChannelData(1%b.numberOfChannels);
     for(let i=0;i<frames;i++){a[i*2]=l[i];a[i*2+1]=r[i]}
     return a;
   }),channel());
   showMain();
 })().catch(e=>{
   if(task!==loadTask||e.name==='AbortError')return;
   task.failed=true;
   setText('status','Could not load this scene. Press Play to retry.');
 });
}
async function playRoom(){
 stopOther();
 const token=++intent;
 try{
   if(buffered){
     if(loadTask?.failed)prepare();
     loading=!main.data;showMain();
     await Promise.all([main.activate(),loadTask.promise]);
     if(token!==intent)return;
     if(!main.data)throw Error('Clip unavailable');
     loading=false;
   }
   ended=false;
   await main.play();showMain();
 }catch(e){
   if(token!==intent)return;
   loading=false;showMain();
   if(e.name!=='AbortError')setText('status','Could not play. Press Play to retry.');
 }
}
function switchTo(i,play=false,offset=0,sameTime=false){
 mode=i;
 if(buffered){
   main.select(channel());
   if(!sameTime)rewind(offset);
   if(play&&!running()&&!loading)playRoom();
 }else{
   main.pause();main.src=src(key());main.currentTime=offset;
   if(play)playRoom();
 }
 showMain();
}
function choose(i){
 pauseRoom();ended=false;mode=0;
 $('remix').href='studio.html?scene='+i;
 current=scenes[i];$('scene').value=i;pair=true;
 $('simlabel').hidden=!current.levels.simulation;
 if(!current.levels.simulation)$('sim').checked=false;
 $('reveal').open=false;
 $('prompt').textContent=prompts[i][0];
 $('answer').textContent=prompts[i][1];
 if(location.protocol!=='file:'){
   const u=new URL(location.href);
   u.searchParams.set('scene',i);
   history.replaceState(null,'',u);
 }
 $('selection').textContent=title(current)+' · '+[current.score.unaided,current.score.earshot,current.score.fitted_raw].map((x,j)=>labels[j]+' '+x.toFixed(4)).join('  /  ');
 for(const b of $('chart').children){
  const current=Number(b.value)===i;
  b.classList.toggle('sel',current);
  b.setAttribute('aria-pressed',String(current));
 }
 prepare();showMain();
}
$('scene').onchange=e=>choose(+e.target.value);
$('sim').onchange=()=>switchTo(mode,running(),elapsed(),true);
$('play').onclick=()=>{
 if(loading||running()){pauseRoom();return}
 if(ended){switchTo(pair?0:mode,true);return}
 playRoom();
};
main.addEventListener('ended',()=>{
 if(pair&&mode===0)switchTo(1,true);
 else{ended=true;showMain()}
});
$('replay').onclick=()=>{pair=true;switchTo(0,true)};
$('again-two').onclick=()=>{
 const at=ended?(main.duration||5.989):elapsed();
 rewind(Math.max(0,at-2));
 if(!running()&&!loading)playRoom();
};
[...$('modes').children].forEach((b,i)=>b.onclick=()=>{
 pair=false;switchTo(i,running(),ended?0:elapsed(),!ended);
});
$('seek').oninput=e=>rewind(e.target.value*((buffered?main.duration:0)||5.989)/1000);
peaks.detail.forEach((v,i)=>{
 const b=document.createElement('i');b.style.height=v+'%';if(i>=5&&i<20)b.className='b';$('zoom').append(b)
});
fault.src=src('fault-0');
$('crash').onclick=()=>{if(!fault.paused){fault.pause();return} if(fault.playbackRate!==1){fault.playbackRate=1;fault.currentTime=0}start(fault)};
$('slow').onclick=()=>{fault.playbackRate=.25;fault.currentTime=2.67;start(fault)};
$('scrub').oninput=e=>{fault.currentTime=e.target.value*.006;showFault()};
let animation;
function update(){
 cancelAnimationFrame(animation);
 if(!buffered&&running())showMain();
 if(!fault.paused){if(fault.playbackRate===.25&&fault.currentTime>=3.24)fault.pause();showFault()}
 if(!fault.paused||(!buffered&&running()))animation=requestAnimationFrame(update)
}
for(const a of (buffered?[fault]:[main,fault])){
 a.onplaying=update;
 a.onpause=a===main?showMain:showFault
}
window.addEventListener('resize',()=>{showMain();showFault()});
$('early').addEventListener('toggle',()=>{if($('early').open)showFault();else fault.pause()});
document.addEventListener('visibilitychange',()=>{if(document.hidden){pauseRoom();fault.pause();document.querySelectorAll('audio').forEach(a=>a.pause())}});
window.addEventListener('pagehide',e=>{if(!e.persisted&&buffered){loadTask?.controller.abort();main.release()}});
document.addEventListener('play',e=>{if(e.target.tagName==='AUDIO'){pauseRoom();fault.pause();for(const a of document.querySelectorAll('audio'))if(a!==e.target)a.pause()}},true);
function jump(id){fault.pause();choose(id);$('listen').scrollIntoView({block:'center'});$('play').focus({preventScroll:true})}
const ordered=[...scenes].sort((a,b)=>diff(a)-diff(b));
const minimum=diff(ordered[0]),maximum=diff(ordered.at(-1));
const extent=Math.max(-3*minimum,1.5*maximum,.1);
const signed=x=>(x>=0?'+':'')+x.toFixed(3).replace('-','−');
const positive=scenes.filter(s=>diff(s)>0).length,negative=scenes.filter(s=>diff(s)<0).length;
setText('score-count','Earshot scored higher than the original mix in '+positive+' scenes and lower in '+negative+'.');
for(const [name,id] of [['unaided','mean-in'],['fitted_raw','mean-fit'],['earshot','mean-out']]){
 setText(id,(scenes.reduce((a,s)=>a+s.score[name],0)/scenes.length).toFixed(3));
}
setText('min-change',signed(minimum));setText('max-change',signed(maximum));
if(typeof earshotStudy!=='undefined'&&earshotStudy.earshot_minus){
 const report=(mode,condition)=>{
   const r=earshotStudy.earshot_minus[mode];
   return 'Compared with '+condition+', the mean change was '+signed(r.mean)+' (95% bootstrap interval '+r.ci95.map(signed).join(' to ')+'). ';
 };
 setText('score-pairs',report('unaided','the original')+report('fitted_raw','fitting alone')+
   'The flat-audiogram score for the original mix averaged '+earshotStudy.means.normal.toFixed(3)+'. The intervals describe this scene set.');
}
for(const s of ordered){
 const d=diff(s),b=document.createElement('button'),bar=document.createElement('i');
 b.title=title(s)+'  '+(d>0?'+':'')+d.toFixed(5);b.value=s.id;
 b.setAttribute('aria-label','Listen to '+b.title);
 bar.style.height=Math.abs(d)/extent*100+'%';if(d<0)bar.className='neg';
 b.append(bar);b.onclick=()=>jump(s.id);$('chart').append(b)
}
$('best').onclick=()=>jump(ordered.at(-1).id);$('worst').onclick=()=>jump(ordered[0].id);
const wanted=new URLSearchParams(location.search).get('scene');
if(new URLSearchParams(location.search).get('simulation')==='0')$('sim').checked=false;
choose(scenes.find(s=>String(s.id)===wanted)?.id??14);showFault();
