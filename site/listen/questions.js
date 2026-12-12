'use strict';
// All answers live only in this closure. A refresh starts a new draw.
(() => {
  const response=$('responses'), listen=$('hear'), mode=$('simulation');
  let bag=[], set=[], answers=[], currentAudio=null, played=false, locked=false;
  const unsure='Couldn’t tell';

  function shuffled(items){
    const list=items.slice();
    for(let i=list.length-1;i>0;--i){
      const n=Math.floor(Math.random()*(i+1));
      [list[i],list[n]]=[list[n],list[i]];
    }
    return list;
  }
  function draw(){
    // Each set gets one example per environment. Exhaust all 30 before a repeat.
    if(!bag.length){
      const groups=Object.keys(labels).map(name=>shuffled(scenes.filter(s=>s.scene===name)));
      bag=groups[0].map((_,i)=>groups.map(group=>group[i]));
    }
    const mix=shuffled([0,0,0,1,1,1]);
    set=shuffled(bag.pop()).map((scene,i)=>({scene,mix:mix[i]}));
    answers=[];locked=false;mode.disabled=false;
    question();
  }
  function element(tag,text){
    const el=document.createElement(tag);
    if(text!==undefined)el.textContent=text;
    return el;
  }
  function stop(){
    if(currentAudio){
      currentAudio.onended=currentAudio.onerror=currentAudio.ontimeupdate=null;
      currentAudio.pause();
      currentAudio=null;
    }
    listen.querySelector('i').style.transform='scaleX(0)';
    listen.querySelector('span').textContent=played?'↺ Replay':'▶ Listen';
    listen.querySelector('small').textContent='6 s';
  }
  function question(){
    played=false;stop();
    const index=answers.length, {scene:s}=set[index];
    $('progress').textContent='Detail '+(index+1)+' / 6';
    $('location').textContent=labels[s.scene];
    $('steps').replaceChildren(...set.map((_,i)=>{
      const item=element('li');item.className=i<index?'past':i===index?'now':'';
      return item;
    }));
    $('question').textContent=prompts[s.id][0];
    $('hint').textContent='Choices appear after the clip.';
    response.hidden=true;
    response.replaceChildren(element('legend','Pick the detail you heard'));
    for(const text of [...shuffled(choices[s.id]),unsure]){
      const button=element('button',text);
      button.onclick=()=>{
        if(index!==answers.length||!played)return;
        stop();
        answers.push({...set[index],text,correct:text===choices[s.id][0]});
        if(answers.length===set.length){finish();return}
        question();$('question').focus();
      };
      response.append(button);
    }
  }
  listen.onclick=()=>{
    if(currentAudio){
      stop();$('hint').textContent=played?'Choose an answer or replay the clip.':'Stopped. Listen again to finish.';
      return;
    }
    const {scene:s,mix}=set[answers.length];
    const sound=new Audio('audio/room/'+s.id+(mode.checked?'s':'')+'-'+mix+'.mp3');
    currentAudio=sound;mode.disabled=true;
    sound.volume=.36;
    $('hint').textContent='Listening…';
    listen.querySelector('span').textContent='■ Stop';
    sound.ontimeupdate=()=>{
      if(!sound.duration)return;
      listen.querySelector('i').style.transform='scaleX('+sound.currentTime/sound.duration+')';
      listen.querySelector('small').textContent=Math.ceil(sound.duration-sound.currentTime)+' s';
    };
    sound.onended=()=>{
      if(currentAudio!==sound)return;
      played=true;locked=true;stop();
      response.hidden=false;
      $('hint').textContent='Replay if you like. Answers appear at the end.';
    };
    const failure=()=>{
      if(currentAudio!==sound)return;
      stop();mode.disabled=locked;
      $('hint').textContent='Could not play this clip. Check your connection and retry.';
    };
    sound.onerror=failure;
    sound.play().catch(failure);
  };
  function finish(){
    $('questions').hidden=true;$('answers').hidden=false;
    $('condition').textContent=mode.checked?'With simulated moderate loss':'Without simulated loss';
    $('score').textContent='You caught '+answers.filter(r=>r.correct).length+' of 6 details.';
    const names=['Original','Earshot'];
    $('totals').replaceChildren(...names.map((name,i)=>{
      const group=answers.filter(a=>a.mix===i);
      return element('b',name+' · '+group.filter(a=>a.correct).length+' of '+group.length);
    }));
    $('review').replaceChildren(...answers.map(({scene:s,mix,text,correct},i)=>{
      const row=element('article'), link=element('a','Hear both ↗');
      link.href='index.html?scene='+s.id+'&simulation='+Number(mode.checked)+'#listen';
      const heading=element('div',(i+1)+' / '+labels[s.scene]+' · '+names[mix]);
      heading.className='micro';
      const key=choices[s.id][0];
      row.append(heading,element('b',correct?'Matched · '+key:'Answer · '+key+' / You chose '+text),
                 element('q',prompts[s.id][1]),link);
      return row;
    }));
    $('next-set').textContent=bag.length?'Try six more':'Reshuffle all 30';
    $('answers').focus();
  }
  $('next-set').onclick=()=>{
    draw();show();$('question').focus();
  };
  function show(){
    stop();halt();
    const words=location.hash==='#words',presets=location.hash==='#presets';
    $('presets').hidden=!presets;
    $('questions').hidden=!words||answers.length===6;
    $('answers').hidden=!words||answers.length!==6;
    $('test').hidden=words||presets||results.length===3;
    $('summary').hidden=words||presets||results.length!==3;
    for(const [name,active] of [['words',words],['pairs',!words&&!presets],['presets',presets]]){
      const a=$('format-'+name);
      if(active)a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    }
    if(!played&&answers.length<6){
      $('hint').textContent='Choices appear after the clip.';
      mode.disabled=locked;
    }
    if(!words&&results.length<3){
      $('feedback').textContent=heard.every(Boolean)?'Ready to choose.':'Play both clips before choosing.';
    }
  }
  window.addEventListener('hashchange',show);
  window.addEventListener('pagehide',show);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)show()});
  draw();show();
})();
