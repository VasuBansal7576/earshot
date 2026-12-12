/* QNX has already rendered these presets. Keep the seven returns on one
 * sample clock. No room audio or personal choices leave this page. */
'use strict';
(()=>{
  const names={room:'Original',cafe:'Café',street:'Street',focus:'Focus',home:'Home',nature:'Nature',raw:'Flat'};
  const description={
    room:'The unprocessed stereo recording before QNX.',
    cafe:'Emphasize all speech and keep a little room sound.',
    street:'Keep speech above the background. An alarm can still reopen the room.',
    focus:'Request speech alone. Some room sounds can remain in the speech estimate.',
    home:'Make the voice a little clearer while keeping more of the room.',
    nature:'Raise birds, crickets, ocean and thunder estimates. Bring speech down a little.',
    raw:'Request equal levels for speech and background. The QNX warning path and peak limit still apply.'
  };
  const tasks={
    kitchen:'Listen for the dishes behind the voice. How much of the kitchen would you keep?',
    park:'Listen for the birds. Can you keep them in the picture and still follow the voice?'
  };
  const note=s=>$('audition-status').textContent=s;
  const play=$('listen-set'),namesToggle=$('reveal'),seek=$('audition-seek');
  const canvas=$('audition-bars'),ctx=canvas.getContext('2d');
  const settings=Object.keys(names), selector=[...document.querySelectorAll('[data-space]')];
  const choices=$('preset-choices'), rooms=new Map();
  const heard=new Set();
  let room='kitchen',deck,controller,loading=false,open=false,slot=0,order=[],levels=[],bars=[];
  const listener=new EarshotPlayer(tick,.42);
  const title=i=>i===0||open?names[order[i]]:'ABCDEF'[i-1];

  for(let n=1;n<=6;n++){
    const b=document.createElement('button');
    b.type='button';b.dataset.slot=n;
    choices.append(b);
  }
  const slots=[...document.querySelectorAll('[data-slot]')];
  const disabled=value=>{
    for(const node of [...slots,seek,play,namesToggle,$('even')])node.disabled=value;
  };
  const busy=value=>{
    loading=value;
    $('preset-deck').setAttribute('aria-busy',String(value));
    disabled(value||!deck);
  };

  function shuffle(){
    const list=settings.slice(1);
    for(let i=list.length-1;i>0;i--){
      const j=Math.floor(Math.random()*(i+1));
      [list[i],list[j]]=[list[j],list[i]];
    }
    order=['room',...list]; open=false; slot=0; heard.clear();
  }

  async function getDeck(name,signal){
    if(rooms.has(name))return rooms.get(name);
    const res=await fetch('../docs/evidence/field/presets.json',{signal});
    if(!res.ok)throw Error('Missing capture list');
    const file=await res.json(),item=file.rooms[name];
    if(file.delay!==64||file.sample_rate!==16000||file.frames!==96000)throw Error('Unexpected time base');
    const entries=await Promise.all(settings.map(async key=>{
      const clip=item.audio[key];
      if(clip.file!==name+'-'+key+'.flac')throw Error('Wrong preset');
      const bytes=await EarshotAudio.recording({...clip,path:'audio/presets/'+clip.file},signal);
      const audio=await EarshotAudio.decode(new Blob([bytes]),6);
      if(audio.length!==2*file.frames)throw Error('Short preset recording');
      const data=key==='room'?audio.subarray(0,audio.length-file.delay*2):audio.subarray(file.delay*2);
      // Match the power of the samples that actually overlap after alignment.
      let sum=0;
      for(const x of data)sum+=x*x;
      const rms=Math.sqrt(sum/data.length);
      if(!Number.isFinite(rms)||Math.abs(20*Math.log10(rms)-clip.rms_dbfs)>.01)throw Error('Level mismatch');
      return [key,{data,rms}];
    }));
    const result={item,clips:Object.fromEntries(entries)};
    if(!signal.aborted)rooms.set(name,result);
    return result;
  }

  function levelsForRoom(){
    const min=Math.min(...order.map(k=>deck.clips[k].rms));
    levels=order.map(k=>min/deck.clips[k].rms);
    const x=deck.clips.room.data;
    bars=Array.from({length:96},(_,i)=>{
      const a=Math.floor(i*x.length/96),b=Math.floor((i+1)*x.length/96);
      let energy=0;
      for(let n=a;n<b;n++)energy+=x[n]*x[n];
      return Math.sqrt(energy/(b-a));
    });
    const top=Math.max(...bars);
    bars=bars.map(v=>Math.max(.04,Math.sqrt(v/top)));
  }

  function draw(){
    if(!canvas.clientWidth||!ctx)return;
    const width=Math.round(canvas.clientWidth*devicePixelRatio),height=Math.round(canvas.clientHeight*devicePixelRatio);
    if(width!==canvas.width||height!==canvas.height){canvas.width=width;canvas.height=height}
    ctx.clearRect(0,0,width,height);
    const current=Number(seek.value)/1000;
    bars.forEach((level,i)=>{
      const w=width/bars.length;
      ctx.fillStyle=i/bars.length<current?'#baffde':'#708a98';
      ctx.fillRect(i*w,(1-level)*height/2,Math.max(1,w*.6),level*height);
    });
    ctx.fillStyle='#ff9463';ctx.fillRect(current*(width-3),0,3,height);
  }
  new ResizeObserver(draw).observe(canvas);

  function status(){
    if(!deck)return;
    note(open?'Names shown':heard.size+' of 6 tried');
  }
  function tick(t,playing){
    play.textContent=playing?'Pause':'Play';
    $('audition-time').textContent=t.toFixed(1)+' / 6 s';
    seek.value=Math.round(1000*t/(listener.duration||6));
    seek.setAttribute('aria-valuetext',t.toFixed(1)+' seconds');
    // Count listening only while playback runs, including rapid switching.
    if(playing&&slot>0&&!heard.has(slot)){
      heard.add(slot);slots[slot].classList.add('heard');status();
    }
    draw();
  }
  function showRecipe(){
    const area=$('recipe');
    area.hidden=!open||!deck;
    if(area.hidden)return;
    const key=order[slot],row=deck.item.runs[key],gain=n=>n===-60?'mute':(n>0?'+':'')+n+' dB';
    $('audition-setting').textContent=names[key]+' · '+(slot?'QNX recording':'Unprocessed');
    $('recipe-title').textContent=slot?gain(row.settings.g_voice_db)+' speech':'The room';
    $('recipe-body').textContent=description[key];
    const link=$('edit-setting');
    link.hidden=!slot;
    const live=$('live-setting');
    live.hidden=!slot||document.body.dataset.local!=='1';
    if(!row){
      $('recipe-values').textContent='Original stereo mix. No gain adjustment, alarm override or peak limiting in QNX.';
      return;
    }
    const s=row.settings,bank=row.ladder;
    const extra=key==='nature'?' · Four nature sounds +4 dB':'';
    $('recipe-values').textContent='Background '+gain(s.g_rest_db)+extra+'. Of 1,000 blocks, '+
      (bank.big||0)+' used the main model, '+(bank.small||0)+' the backup and '+(bank.raw||0)+
      ' the room. '+row.override+' blocks opened for a warning or missing monitor.';
    const mix=EarshotMix.encode({levels:[...s.gains,s.g_rest_db],profile:0});
    link.href='studio.html?scene='+deck.item.studio_scene+'&mix='+mix;
    live.querySelector('a').href='live.html#mix='+mix;
  }
  function route(i){
    slot=i;
    slots.forEach((b,j)=>{
      b.classList.toggle('blind',!!j&&!open);
      b.classList.toggle('heard',heard.has(j));
      b.textContent=title(j);
      b.setAttribute('aria-pressed',String(j===slot));
      b.setAttribute('aria-label',j&&!open?'Setting '+title(j):title(j));
    });
    namesToggle.textContent=open?'Hide and shuffle':'Show names';
    $('audition-name').textContent=slot&&!open?'Setting '+title(slot):title(slot);
    if(deck){
      listener.volume=.42*($('even').checked?levels[slot]:1);
      listener.select(slot);
      status();
    }
    showRecipe();
  }

  function install(){
    shuffle();
    levelsForRoom();
    listener.set(order.map(k=>deck.clips[k].data));
    route(0);
  }

  async function choose(name){
    if(controller)controller.abort();
    const request=controller=new AbortController();
    room=name;listener.clear();deck=null;bars=[];
    shuffle();route(0);tick(0,false);busy(true);
    $('retry-set').hidden=true;
    selector.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.space===name)));
    $('task').textContent=tasks[name];
    note('Loading the '+name+'…');
    try{
      const current=await getDeck(name,request.signal);
      if(request.signal.aborted||controller!==request)return;
      deck=current;install();busy(false);
    }catch(e){
      if(controller!==request||request.signal.aborted)return;
      controller.abort();busy(false);
      $('retry-set').hidden=false;
      note('Can’t verify these recordings.');
    }
  }
  for(const b of selector)b.onclick=()=>{
    if(b.dataset.space!==room||(!loading&&!deck))choose(b.dataset.space);
  };
  for(const [i,b] of slots.entries())b.onclick=()=>route(i);
  $('even').onchange=()=>route(slot);
  play.onclick=()=>{
    if(listener.playing){listener.pause();return}
    listener.play().catch(()=>{listener.pause();note('Press Play to retry.')});
  };
  seek.oninput=()=>listener.seek(listener.duration*Number(seek.value)/1000);
  namesToggle.onclick=()=>{
    if(open){listener.pause();install();return}
    open=true;route(slot);
  };
  $('retry-set').onclick=()=>choose(room);
  function show(){
    if(location.hash==='#presets'){
      if(!deck&&!loading)choose(room);
      return;
    }
    listener.pause();
    if(loading){controller.abort();busy(false)}
  }
  window.addEventListener('hashchange',show);
  window.addEventListener('pagehide',e=>{
    controller?.abort();busy(false);listener.pause();
    if(!e.persisted)listener.release();
  });
  window.addEventListener('pageshow',show);
  show();
})();
