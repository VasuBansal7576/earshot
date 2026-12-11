'use strict';
const $=id=>document.getElementById(id);
const names={kitchen:'Kitchen',cafe:'Café',park:'Park',home_alone:'Home',street:'Street',talk_with_friend:'Conversation'};
const labels=['Original','Earshot','Fit only'];
const questions={
  14:['How soon can they send for him?', '“For if he’s anywhere on the farm, we can send for him in a minute.”'],
  8:['Who is being asked about the farm?', '“What of the farm, Olaf?”'],
  26:['Who says “Quite satisfied”?', '“Quite satisfied,” said Eva.']
};
const options=[14,8,26,...scenes.map(s=>s.id).filter(i=>!questions[i])];
const title=s=>names[s.scene]+' / '+String(s.id).padStart(2,'0');
for(const i of options)$('scene').add(new Option(title(scenes[i]),i));
const diff=s=>s.score.earshot-s.score.unaided;
let current,mode=0,pair=true,pausedAt=0;
const main=new Audio(),fault=new Audio();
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
 const canvas=$(id),g=canvas.getContext('2d'),w=canvas.width=canvas.clientWidth*2,h=canvas.height=canvas.clientHeight*2;
 const data=peaks[k],dx=w/data.length;
 data.forEach((v,i)=>{
  const height=Math.max(5,v*h/100);
  g.fillStyle=i/data.length<p?'#baffde':'#ffffff86';
  if(k==='fault-0' && i>=58 && i<=60)g.fillStyle='#ff9463';
  g.fillRect(dx*i,(h-height)/2,dx*.65,height)
 });
 g.fillStyle='white';g.fillRect(Math.min(w-4,p*w),0,4,h)
}
function showMain(){
 const t=main.currentTime||0;
 $('time').textContent=fmt(t)+' / 5.99 s';
 $('seek').value=1000*t/5.989;
 draw('wave',key(),t/5.989);
 $('play').textContent=main.paused?(pausedAt?'▶ Resume':pair?'▶ Play both':'▶ Play '+labels[mode]):'Ⅱ Pause';
 $('status').textContent=labels[mode]+(pair?' · '+(mode+1)+' of 2':' · Solo');
 [...$('modes').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===mode))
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
function start(a){
 for(const other of document.querySelectorAll('audio'))other.pause();
 (a===main?fault:main).pause();
 a.play().catch(e=>{if(e.name!=='AbortError')$(a===main?'status':'readout').textContent='Could not play. Retry or open in Chrome.'})
}
function switchTo(i,play=false,offset=0){
 mode=i;main.pause();main.src=src(key());main.currentTime=offset;pausedAt=offset;
 if(play)start(main);showMain()
}
function choose(i){
 $('remix').href='studio.html?scene='+i;
 current=scenes[i];$('scene').value=i;pair=true;
 $('sim').checked=!!questions[i];$('simlabel').hidden=!questions[i];
 $('reveal').open=false;$('reveal').hidden=!questions[i];
 $('prompt').textContent=questions[i]?.[0]||'Can you follow the voice through the background?';
 $('answer').textContent=questions[i]?.[1]||'';
 $('selection').textContent=title(current)+' · '+[current.score.unaided,current.score.earshot,current.score.fitted_raw].map((x,j)=>labels[j]+' '+x.toFixed(4)).join('  /  ');
 for(const b of $('chart').children)b.classList.toggle('sel',Number(b.value)===i);
 switchTo(0)
}
$('scene').onchange=e=>choose(+e.target.value);
$('sim').onchange=()=>switchTo(mode,!main.paused,main.currentTime);
$('play').onclick=()=>{
 if(!main.paused){pausedAt=main.currentTime;main.pause();return}
 if(main.ended){switchTo(pair?0:mode,true);return}
 start(main)
};
main.onended=()=>{
 pausedAt=0;
 if(pair&&mode===0)switchTo(1,true);
 else{showMain()}
};
$('replay').onclick=()=>{pair=true;switchTo(0,true)};
[...$('modes').children].forEach((b,i)=>b.onclick=()=>{
 pair=false;switchTo(i,!main.paused,main.ended?0:main.currentTime)
});
$('seek').oninput=e=>{pausedAt=main.currentTime=e.target.value*5.989/1000;showMain()};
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
 if(!main.paused)showMain();
 if(!fault.paused){if(fault.playbackRate===.25&&fault.currentTime>=3.24)fault.pause();showFault()}
 if(!fault.paused||!main.paused)animation=requestAnimationFrame(update)
}
for(const a of [main,fault]){
 a.onplaying=update;
 a.onpause=a===main?showMain:showFault
}
window.onresize=()=>{showMain();showFault()};
document.addEventListener('play',e=>{if(e.target.tagName==='AUDIO'){main.pause();fault.pause();for(const a of document.querySelectorAll('audio'))if(a!==e.target)a.pause()}},true);
function jump(id){fault.pause();choose(id);$('listen').scrollIntoView({block:'center'});$('play').focus({preventScroll:true})}
for(const s of [...scenes].sort((a,b)=>diff(a)-diff(b))){
 const d=diff(s),b=document.createElement('button'),bar=document.createElement('i');
 b.title=title(s)+'  '+(d>0?'+':'')+d.toFixed(5);b.value=s.id;
 b.setAttribute('aria-label','Listen to '+b.title);
 bar.style.height=Math.abs(d)/.84*100+'%';if(d<0)bar.className='neg';
 b.append(bar);b.onclick=()=>jump(s.id);$('chart').append(b)
}
$('best').onclick=()=>jump(8);$('worst').onclick=()=>jump(26);
const wanted=new URLSearchParams(location.search).get('scene');
choose(scenes.find(s=>String(s.id)===wanted)?.id??14);showFault();
