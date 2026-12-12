/* A portable, repeatable mix of the current estimates. No clips or filenames
 * go into the scene link or the optional saved gains. */
'use strict';
(() => {
  let revision=0, current=null, worker, restoring=true;
  const offline=document.body.dataset.edition==='remix';
  const key='earshot-studio-v1';
  const ack=s=>$('ack').textContent=s;
  const pack=()=>{
    const gains=solo<0 ? levels.slice() : levels.map((_,i)=>i===solo?0:-60);
    return {levels:gains,profile:Number($('profile').value)};
  };
  const {encode,decode}=EarshotMix;
  const saved=()=>{try{return decode(localStorage.getItem(key))}catch{return null}};
  const toggle=()=>{
    if(offline)return;
    $('restore').hidden=$('clear-settings').hidden=!saved();
    $('restore').disabled=$('keep').disabled=!channels;
  };
  function apply(mix){
    solo=-1;
    mix.levels.forEach((db,i)=>levels[i]=db);
    $('profile').value=mix.profile;
    setMix();
  }
  const player=new EarshotPlayer((t,playing)=>{
    if(!current)return;
    const b=Math.min(current.classes.length-1,Math.floor(t/.006));
    $('seek-print').value=b;
    $('head').style.left=100*t/player.duration+'%';
    $('print-state').textContent=t.toFixed(2)+' s · '+(current.classes[b]?'Room open':'Mix');
    const label=playing?'Pause':'Play mix';
    if($('audition').textContent!==label)$('audition').textContent=label;
  },.28);
  const choice=i=>{
    player.select(i);
    $('audition-in').setAttribute('aria-pressed',String(i===0));
    $('audition-out').setAttribute('aria-pressed',String(i===1));
  };
  $('audition-in').onclick=()=>choice(0);
  $('audition-out').onclick=()=>choice(1);
  $('audition').onclick=()=>{
    stop();
    if(player.playing)player.pause();
    else player.play().catch(e=>ack(e.message));
  };
  $('seek-print').oninput=()=>player.seek(Number($('seek-print').value)*.006);
  if(!offline){
    $('keep').onclick=()=>{
      try{
        localStorage.setItem(key,encode(pack()));
        toggle();ack('Saved just the gains and profile on this device.');
      }catch {ack('Settings cannot be stored in this browser.')}
    };
    $('restore').onclick=()=>{
      const mix=saved();
      if(mix){apply(mix);ack('Loaded your settings for this scene.')}
      else {toggle();ack('No saved settings on this device.')}
    };
    $('clear-settings').onclick=()=>{
      try{localStorage.removeItem(key);toggle();ack('Removed your saved settings.')}
      catch {ack('Storage is unavailable.')}
    };
  }
  function invalidate(){
    revision++;
    player.clear();current=null;
    $('printed').hidden=true;
    $('bounce').disabled=!channels;
    $('bounce').textContent='Render mix';
    if($('save').hasAttribute('href'))URL.revokeObjectURL($('save').href);
    $('save').removeAttribute('href');
    if(!offline){
      const scene=$('room').selectedOptions[0]?.dataset.id;
      $('mix-link').hidden=!scene||!channels;
      if(!$('mix-link').hidden)
        $('mix-link').href='studio.html?scene='+scene+'&mix='+encode(pack());
      else $('mix-link').removeAttribute('href');
      const live=$('live-levels');
      live.hidden=document.body.dataset.local!=='1'||!channels;
      if(!live.hidden)live.href='live.html#mix='+encode({...pack(),profile:0});
      else live.removeAttribute('href');
    }
    ack('');toggle();
    $('info').textContent=solo<0?'Render to apply the warning detector, fitting and limiter in this tab.':
      'Solo is active. Render uses only '+labels[solo]+' plus any warning overrides.';
  }
  function draw(){
    if(!current)return;
    const c=$('bands'),ctx=c.getContext('2d'),dpr=Math.min(2,devicePixelRatio||1);
    const w=c.width=Math.floor(c.clientWidth*dpr),h=c.height=Math.floor(c.clientHeight*dpr);
    const {out,classes}=current;
    const peak=out.reduce((p,x)=>Math.max(p,Math.abs(x)),.01);
    for(let i=0;i<classes.length;i++)if(classes[i]){
      ctx.fillStyle='#ff946340';
      ctx.fillRect(i*w/classes.length,0,Math.ceil(w/classes.length),h);
      ctx.fillStyle='#ff9463';ctx.fillRect(i*w/classes.length,0,Math.ceil(w/classes.length),5*dpr);
    }
    ctx.fillStyle='#baffde';
    for(let i=0;i<w;i+=Math.ceil(2*dpr)) {
      const end=Math.min(out.length,Math.ceil((i+Math.ceil(2*dpr))*out.length/w));
      let v=0;
      for(let j=Math.floor(i*out.length/w);j<end;j++)v=Math.max(v,Math.abs(out[j]));
      const y=Math.max(1,v*h*.42/peak);
      ctx.fillRect(i,h/2-y,Math.ceil(2*dpr)-1,y*2);
    }
  }
  function receive({data}){
    if(data.id!==revision)return;
    $('bounce').disabled=false;$('bounce').textContent='Render mix';
    if(data.error){ack(data.error);return}
    current=data;
    $('printed').hidden=false;
    $('save').href=EarshotAudio.wav(data.out,true);
    $('seek-print').max=data.classes.length-1;
    choice(1);
    player.set([data.room,data.out],1);
    const peak=data.out.reduce((x,y)=>Math.max(x,Math.abs(y)),0);
    const count=data.classes.reduce((n,x)=>n+Number(x!==0),0);
    const db=peak>0 ? (20*Math.log10(peak)).toFixed(2)+' dBFS peak' : 'Silent';
    $('howmuch').textContent=db+' · '+count+' open blocks';
    $('info').textContent='Orange marks where Earshot restored the room. Download is the processed stereo WAV.';
    ack('');draw();
  }
  $('bounce').onclick=()=>{
    if(!channels)return;
    stop();invalidate();
    const {levels,profile}=pack();
    $('bounce').disabled=true;$('bounce').textContent='Rendering…';
    const id=revision;
    try {
      if(!worker){
        worker=new Worker(offline?window.remixWorker:'listen/dsp-worker.js');
        worker.onmessage=receive;
        worker.onerror=()=>{
          worker.terminate();worker=null;invalidate();
          ack('The renderer needs WebAssembly. Try the hosted site or the local app.');
        };
      }
      const tracks=channels.slice(0,20).map(([x])=>x);
      worker.postMessage({id,room:original,settings:{profile,mix:{tracks,levels}}});
    } catch(e) {invalidate();ack(e.message)}
  };
  $('profile').onchange=invalidate;
  new ResizeObserver(draw).observe($('bands'));
  addEventListener('studio-preview',()=>player.pause());
  addEventListener('mixchange',invalidate);
  if(!offline)addEventListener('studio-ready',()=>{
    const query=new URLSearchParams(location.search);
    if(restoring&&query.has('mix')){
      const mix=decode(query.get('mix'));
      if(mix&&query.get('scene')===$('room').selectedOptions[0]?.dataset.id){
        apply(mix);ack('Loaded the linked mix. Press play when ready.');
      }else ack('Invalid mix link. Showing the original settings.');
    }
    restoring=false;
  });
  addEventListener('pagehide',e=>{
    stop();player.pause();
    if(!e.persisted){invalidate();worker?.terminate();player.release()}
  });
  invalidate();
})();
