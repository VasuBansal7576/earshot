(() => {
  const player=document.getElementById('duet-player');
  const labels={a:'Reader A · enrollment',b:'Reader B · enrollment',mix:'Both readers',exchange:'Staged conversation','focus-a':'Reader A · QNX return','focus-b':'Reader B · QNX return','focus-auto':'Automatic choice · reader A'};
  const buttons=[...document.querySelectorAll('[data-hear]')];
  const overlap=k=>k==='mix'||k.startsWith('focus-');
  let selected='mix';
  player.volume=.45;
  for(const button of buttons)button.onclick=()=>{
    const key=button.dataset.hear;
    const t=selected!==key&&overlap(selected)&&overlap(key)&&player.currentTime<5.85?player.currentTime:0;
    if(selected!==key){
      player.src='audio/voices/'+key+'.mp3';
      player.currentTime=t;
    }
    if(selected===key)player.currentTime=0;
    selected=key;
    for(const b of buttons)b.setAttribute('aria-pressed',String(b===button));
    const state=document.getElementById('duet-state');
    state.textContent=labels[key];
    player.play().catch(e=>{if(e.name!=='AbortError')state.textContent='Tap play to listen.'});
  };
  for(const audio of [main,fault])audio.addEventListener('play',()=>player.pause());
})();
