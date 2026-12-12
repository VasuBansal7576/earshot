/* Stopped playback only. Never infer from new speech in the background. */
'use strict';
window.EarshotFind=({tracks,repeat,privateRoom,onBusy})=>{
  const panel=document.getElementById('find');
  if(!panel||document.body.dataset.words!=='1'||document.body.dataset.local!=='1'||
    document.body.dataset.arm||location.hostname!=='127.0.0.1'||location.protocol!=='http:')return null;
  const $=id=>document.getElementById('find-'+id);
  const permission=$('allow'), go=$('go'), reset=$('clear');
  const selected=()=>document.querySelector('#find-answer [aria-pressed=true]');
  let request=null,chosen=0;
  const status=t=>{$('status').textContent=t};
  const duration=()=>{
    const [a,b]=tracks();
    return a&&a.length===b?.length?a.length/192:0;
  };
  function allowed(){
    const n=duration();
    return privateRoom()&&Number.isInteger(n)&&n>=167&&n<=1333;
  }
  function update(){
    go.disabled=!!request||!allowed()||document.hidden||!permission.checked||!panel.open;
  }
  function clear(){
    ++chosen;
    const pending=request;
    request=null;
    pending?.abort();
    $('room').replaceChildren();
    $('speech').replaceChildren();
    $('answer').hidden=reset.hidden=true;
    permission.checked=permission.disabled=false;
    $('permission').hidden=false;
    status('');
    update();
    if(pending)onBusy();
  }
  function hide(){
    clear();
    panel.open=false;
    panel.hidden=true;
  }
  function sync(){
    if(allowed()){panel.hidden=false;update()}
    else if(!panel.hidden)hide();
  }
  function show(which,words){
    const group=$(which);
    if(!words.length){
      group.textContent='No words to show. Use the replay slider below.';
      return;
    }
    const label=which==='room'?'Room':'Earshot';
    for(const {text,start,end} of words){
      const b=document.createElement('button');
      b.textContent=text;
      b.setAttribute('aria-pressed','false');
      b.setAttribute('aria-label',text+', '+label+', near '+(start/1000).toFixed(2)+' seconds. Replay both.');
      b.onclick=()=>{
        if(!allowed()||document.hidden||panel.hidden||!panel.open)return;
        selected()?.setAttribute('aria-pressed','false');
        b.setAttribute('aria-pressed','true');
        const ticket=++chosen, target=document.getElementById('repeat');
        target.open=true;
        // Opening the replay first updates its time selection in a mutation observer.
        queueMicrotask(()=>{
          if(ticket!==chosen||!b.isConnected||!allowed()||document.hidden||!panel.open)return;
          if(repeat.cue(Math.max(0,start/1000-.31),Math.max(end/1000+.25,start/1000+.85)))
            status('Near '+(start/1000).toFixed(2)+' s. First the room, then Earshot. Adjust speed or position below.');
        });
      };
      group.append(b);
    }
  }
  const valid=(a,n)=>Array.isArray(a)&&(a.length===0||a.length>=2&&a.length<=96)&&a.every(w=>
    typeof w?.text==='string'&&w.text.length<=64&&/^[a-z0-9]+(?:'[a-z0-9]+)*$/i.test(w.text)&&
    Number.isInteger(w.start)&&Number.isInteger(w.end)&&w.start>=0&&w.end>w.start&&w.end<=n*6);
  async function check(){
    update();
    if(go.disabled||panel.hidden||$('permission').hidden)return;
    const n=duration(),[room,speech]=tracks();
    const job=request=new AbortController();
    permission.checked=false;permission.disabled=true;
    reset.hidden=false;reset.textContent='Discard pending result';
    status('Checking both clips on QNX… This may take a few seconds.');
    update();onBusy();
    const body=new Float32Array(room.length*2);
    body.set(room);body.set(speech,room.length);
    let message='The word check did not finish. Try again or use the replay slider.';
    try{
      const response=fetch('/words',{method:'POST',body,signal:job.signal,cache:'no-store',
        credentials:'omit',redirect:'error',
        headers:{'Content-Type':'application/octet-stream','X-Earshot-Words':'compare'}});
      body.fill(0);
      const result=await response;
      if(result.status===409)message='Stop the other stream and disconnect the phone before trying again.';
      if(result.status===503)message='The local word model is unavailable. Use the replay slider below.';
      if(!result.ok)throw Error();
      const data=await result.json();
      if(request!==job||!panel.open||!allowed()||document.hidden)return;
      if(data.blocks!==n||!valid(data.room,n)||!valid(data.speech,n))throw Error();
      show('room',data.room);show('speech',data.speech);
      $('permission').hidden=true;
      $('answer').hidden=false;
      reset.textContent='Clear the words';
      status(data.room.length+data.speech.length?'Select a guess to hear both versions. Check the sound before relying on a word.':
        'Neither version yielded a usable guess.');
    }catch{
      if(request===job){reset.hidden=true;status(message)}
    }finally{
      body.fill(0);
      if(request===job){request=null;permission.disabled=false;update();onBusy()}
    }
  }
  reset.onclick=()=>{
    const pending=!!request;
    clear();repeat.stop();
    status(pending?'Result discarded. QNX may still be finishing the request.':'Words cleared. The two recordings are still here.');
    permission.focus({preventScroll:true});
  };
  permission.onchange=update;go.onclick=check;
  panel.addEventListener('toggle',()=>{
    if(!panel.open){if(selected())repeat.stop();clear()}
    else update();
  });
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden){clear();panel.open=false}
    else sync();
  });
  return {hide,sync,get busy(){return !!request}};
};
