'use strict';
const $=id=>document.getElementById(id);
const buttons=[...document.querySelectorAll('[data-listen]')];
const labels={cafe:'Café',street:'Street',home_alone:'Home',talk_with_friend:'Conversation',park:'Park',kitchen:'Kitchen'};
let left,scene,results,order,player,heard,active;
function halt(){
 if(player){player.pause();player.onended=player.ontimeupdate=player.onerror=null}
 player=null;
 buttons.forEach((b,i)=>{
   b.setAttribute('aria-pressed','false');
   b.querySelector('small').textContent=(heard?.[i]?'↺ Replay ':'▶ Play ')+'AB'[i];
   b.querySelector('i').style.transform='scaleX(0)';
 });
}
function start(){
 results=[];left=scenes.slice();
 $('test').hidden=false;$('summary').hidden=true;
 next();
}
function next(){
 heard=[false,false];halt();
 scene=left.splice(Math.floor(Math.random()*left.length),1)[0];
 order=Math.random()<.5?[0,1]:[1,0];
 $('choose').disabled=true;
 $('round').textContent='Pair '+(results.length+1)+' of 3';
 $('place').textContent=labels[scene.scene]+' '+String(scene.id).padStart(2,'0');
 $('feedback').textContent='Play A and B in either order.';
}
buttons.forEach((b,i)=>b.onclick=()=>{
 if(player&&active===i){halt();$('feedback').textContent='Stopped. Press play to start the clip again.';return}
 halt();active=i;
 const sound=new Audio('audio/room/'+scene.id+'-'+order[i]+'.mp3');
 player=sound;sound.volume=.45;
 b.setAttribute('aria-pressed','true');
 b.querySelector('small').textContent='■ Stop';
 $('feedback').textContent='Playing '+'AB'[i]+'…';
 sound.ontimeupdate=()=>{
   if(sound.duration)b.querySelector('i').style.transform='scaleX('+sound.currentTime/sound.duration+')';
 };
 sound.onended=()=>{
   heard[i]=true;halt();
   $('choose').disabled=!heard.every(Boolean);
   $('feedback').textContent=$('choose').disabled?'Now play '+'AB'[1-i]+'.':'Ready to choose. Replay either clip if you like.';
 };
 const failed=()=>{if(player===sound){halt();$('feedback').textContent='Could not play that recording. Try again.'}};
 sound.onerror=failed;sound.play().catch(failed);
});
for(const b of document.querySelectorAll('[data-choice]'))b.onclick=()=>{
 if(!heard.every(Boolean)||results.length===3)return;
 halt();
 const index=Number(b.dataset.choice);
 results.push({scene,processed:order.indexOf(1),choice:index===2?'Tie':order[index]?'Earshot':'Original'});
 if(results.length<3){next();buttons[0].focus({preventScroll:true});return}
 $('test').hidden=true;$('summary').hidden=false;
 const count=s=>results.filter(r=>r.choice===s).length;
 $('verdict').textContent='Earshot '+count('Earshot')+' · Original '+count('Original')+' · Tied '+count('Tie');
 $('decisions').replaceChildren();
 for(const [i,r] of results.entries()){
   const div=document.createElement('div');div.className='result';
   const gain=r.scene.score.earshot-r.scene.score.unaided;
   div.innerHTML='<b>'+(i+1)+' / '+labels[r.scene.scene]+' '+String(r.scene.id).padStart(2,'0')+'</b><span>Your choice · '+r.choice+'</span><small>Earshot was '+'AB'[r.processed]+' · Model score change '+(gain>=0?'+':'')+gain.toFixed(3)+'</small>';
   $('decisions').append(div);
 }
 $('summary').focus();
};
$('again').onclick=()=>{start();buttons[0].focus()};
start();
