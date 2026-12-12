/* A Studio link is data for review. Only the two buttons write to the guest.
 * No playback, profile, horn, fault or source command is part of a transfer. */
'use strict';
window.EarshotCarry=({names,db,send,canSend,refresh})=>{
  const $=id=>document.getElementById('carry-'+id);
  const status=text=>{if($('state').textContent!==text)$('state').textContent=text};
  const valid=x=>Number.isFinite(x)&&x>=-60&&x<=12;
  const match=(a,b)=>!!a&&!!b&&a.multi===b.multi&&a.levels.every((x,i)=>x===b.levels[i]);
  const snapshot=s=>{
    if(!s||![0,1].includes(s.tracks)||!Array.isArray(s.gains)||s.gains.length!==20||
       !s.gains.every(valid)||!valid(s.g_rest_db)||s.gains[17]!==s.g_voice_db)return null;
    return {levels:[...s.gains,s.g_rest_db],multi:!!s.tracks,preset:s.preset};
  };
  const parse=raw=>{
    const text=raw.trim();
    if(!text||text.length>2048)return null;
    let code=text;
    if(!/^[0-3][a-z0-9]{42}$/.test(text)){
      try{
        const url=new URL(text);
        if(!['https:','http:'].includes(url.protocol)||url.username||url.password||
           !url.pathname.endsWith('/studio.html')||url.searchParams.getAll('mix').length!==1)return null;
        code=url.searchParams.get('mix');
      }catch{return null}
    }
    const mix=EarshotMix.decode(code);
    if(!mix)return null;
    const {levels}=mix;
    const multi=levels.slice(0,20).some((v,i)=>i!==17&&v!==levels[20]);
    return {levels,multi};
  };
  let current,proposed,before,applied,pending,timeout,unavailable,reason='',lastDraw;
  const rows=[];
  for(const i of [17,20,...names.map((_,i)=>i).filter(i=>i!==17)]){
    const entry=document.createElement('div');
    const label=document.createElement('span'),old=document.createElement('span'),next=document.createElement('b');
    label.textContent=names[i]||'Background';
    entry.append(label,old,next);
    $('table').append(entry);rows.push({i,entry,old,next});
  }
  function draw(){
    $('details').hidden=!proposed;
    if(proposed){
      const key=JSON.stringify([current,proposed]);
      if(key!==lastDraw){
        lastDraw=key;
        for(const {i,entry,old,next} of rows){
          const changed=current&&current.levels[i]!==proposed.levels[i];
          entry.dataset.changed=changed?'1':'0';
          old.textContent=current?db(current.levels[i])+' →':'—';
          next.textContent=db(proposed.levels[i]);
        }
        const count=rows.filter(r=>r.entry.dataset.changed==='1').length;
        $('summary').textContent=(current?count+' of 21 gains change. ':'')+
          (proposed.multi?'Individual sounds on.':'Speech and background only.')+
          ' Your current hearing profile stays.';
      }
    }
    $('input').disabled=!!pending;
    $('apply').disabled=!current||!!pending||!!unavailable||!proposed||match(current,proposed);
    $('undo').hidden=!before;
    $('undo').disabled=!!pending||!!unavailable||!match(applied,current);
    if(pending)status('Checking the levels on QNX…');
    else if(!current&&proposed&&applied)status('Connection lost. Check the levels after reconnecting.');
    else if(reason)status(reason);
    else if(!proposed)status($('input').value.trim()?'That mix is invalid. Copy the full Studio link.':'');
    else if(unavailable)status(unavailable);
    else if(match(current,proposed))status('These levels are already on QNX.');
    else status('Review the changes above before applying.');
  }
  function end(message){
    clearTimeout(timeout);pending=null;
    reason=message;
    if(deferred){
      deferred=false;
      readHash();
      reason=message+' Review the new link separately.';
    }
  }
  function update(state,busy,locked){
    current=snapshot(state);
    unavailable=!current||!canSend()?'Waiting for the QNX controller.':
      busy||state.streaming?'Stop playback and wait for the guest to be ready.':
      locked?'Select a regular scene and turn off Face forward to transfer levels.':'';
    if(pending){
      if(!current||!canSend()){
        end('Connection lost. Check all levels before playing. Some commands may have reached QNX.');
      }else if(match(current,pending.target)){
        if(pending.undo){
          before=applied=null;
          end('QNX confirmed your previous levels.');
        }else{
          before=pending.original;applied=pending.target;
          end('QNX confirmed all 21 levels. Start quietly.');
        }
      }
    }
    if(applied&&current&&!pending&&!match(current,applied)){
      before=applied=null;
      reason='The mix changed again. Undo is no longer available.';
    }
    draw();
    return !!pending;
  }
  function reject(){
    if(!pending)return;
    end('Could not confirm all 21 levels. Check the sliders before playing. Some levels may have changed.');
    refresh();
  }
  function transfer(undo){
    const target=undo?before:proposed;
    if(!target||pending||unavailable||!current||!canSend()||match(target,current)||
       (undo&&!match(applied,current)))return;
    const commands=[],levels=target.levels;
    if(undo&&['raw','focus','home','street','cafe','nature'].includes(target.preset)){
      commands.push({t:'preset',name:target.preset});
    }else{
      commands.push({t:'set',g_voice_db:levels[17],g_rest_db:levels[20]});
      // A change in background resets every non-speech gain on QNX.
      for(let i=0;i<20;i++){
        if(i!==17&&levels[i]!== (current.levels[20]===levels[20]?current.levels[i]:levels[20]))
          commands.push({t:'tracks',value:i+' '+levels[i]});
      }
    }
    commands.push({t:'tracks',value:target.multi?'on':'off'});
    pending={original:current,target,undo};
    timeout=setTimeout(reject,4500);
    refresh();
    try{for(const command of commands)send(command)}catch{reject()}
  }
  $('input').oninput=()=>{
    proposed=parse($('input').value);
    reason='';draw();
  };
  $('apply').onclick=()=>transfer(false);
  $('undo').onclick=()=>transfer(true);
  // Same-tab navigation can change the code without reloading the app.
  // Keep the previous review visible until any in-flight transfer finishes.
  let previous=null,deferred=false;
  function readHash(){
    if(pending){deferred=true;return}
    if(!location.hash.startsWith('#mix=')){
      if(previous!==null&&$('input').value===previous){
        $('input').value='';$('input').oninput();
      }
      previous=null;
      return;
    }
    const raw=location.hash.slice(5);
    previous=raw.length>2048?'…':raw;
    $('input').value=previous;
    $('input').oninput();
    const panel=document.getElementById('carry');
    panel.open=true;
    requestAnimationFrame(()=>panel.scrollIntoView({block:'start'}));
  }
  window.addEventListener('hashchange',readHash);
  readHash();
  return {update,reject};
};
