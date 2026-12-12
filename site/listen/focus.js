'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const {energy,levels}=EarshotFocus;
  const {rate,decode,wav}=EarshotAudio;
  const local=document.body.dataset.local==='1';
  const scenes={
    cafe:['Café','listen/crash/pause-in.wav'],
    across:['Facing one reader','audio/front/771043-room.flac'],
    aside:['Facing away','audio/front/771047-room.flac'],
    kitchen:['Kitchen','listen/kitchen.wav'],
    street:['Street','audio/demos/02_street_original.mp3'],
    applause:['Applause','audio/demos/03_applause_original.mp3'],
    office:['Office','audio/demos/01_office_original.mp3']
  };
  const routes=['Original room','Your mix','Background'];
  const descriptions=['Listen to the original recording.','Change the mix while the sentence plays.',
    'The room after subtracting the estimated speech. Listen for words that slipped through.'];
  const show=(id,on)=>{ $(id).hidden=!on };
  const set=(id,text)=>{ if($(id).textContent!==String(text)) $(id).textContent=text };
  const seconds=t=>t.toFixed(1)+' s';
  const db=n=>n<=-60?'Muted':(n>0?'+':'')+n+' dB';
  const peak=x=>x===0?'Silent':(20*Math.log10(x)).toFixed(1)+' dBFS';
  const player=new EarshotPlayer(tick,.24);
  let generation=0,worker,clip,meters,analysis,busy=false,finished=false,request=0;
  let digest,elapsed,alarms,reduction,paint,renderTimer,saveTimer,rendering=false;
  let urls=[],stems=null,chosen=0,manifest;
  const modeButtons=[...$('modes').querySelectorAll('button')];
  const repeat=EarshotRepeat({
    tracks:()=>player.data?.slice(0,2), second:'My mix',
    pause:()=>player.pause(), position:()=>player.time(),
    level:()=>player.volume
  });
  player.addEventListener('play',()=>repeat.stop());

  function error(message='') {
    set('issue',message);
    show('issue',!!message);
  }
  function settings() {
    const s={speechDB:+$('speechDB').value,roomDB:+$('roomDB').value,profile:+$('profile').value};
    set('speech-label',db(s.speechDB));set('room-label',db(s.roomDB));
    return s;
  }
  function ui(){
    for(const id of ['model','scene','pick','weights','centered'])$(id).disabled=busy;
    $('separate').disabled=busy||!clip;
    $('play').disabled=$('scrub').disabled=!clip;
    $('desk').setAttribute('aria-busy',String(busy||rendering));
    for(const id of ['modes','done','mixset','key','loudness','proof','back'])show(id,finished);
    show('jump',finished && analysis.hard!==null);
    show('processing',busy);
    show('cancel',busy);show('separate',!finished&&!busy);
    show('modelset',!finished);
    show('clear',!!clip?.personal);
    show('save',finished&&!rendering&&urls.length===2);
    set('mode',finished?routes[chosen]+($('centered').checked?' · Speech in front':'')+' · '+($('model').value==='big'?'Large':'Small'):'Original room');
    set('duration',clip?seconds(player.duration):'');
    set('play',player.playing?'Ⅱ Pause':finished?'▶ Play':'▶ Play original');
  }
  function tick(t,playing){
    const f=player.duration>0?t/player.duration:0;
    $('cursor').style.left=(100*f)+'%';
    $('scrub').value=Math.round(f*1000);
    $('scrub').setAttribute('aria-valuetext',seconds(t));
    set('pos',seconds(t));
    set('play',playing?'Ⅱ Pause':finished?'▶ Play':'▶ Play original');
  }
  function draw(){
    const canvas=$('signal'),ctx=canvas.getContext('2d');
    const scale=Math.min(window.devicePixelRatio||1,2);
    const w=canvas.width=Math.round(canvas.clientWidth*scale);
    const h=canvas.height=Math.round(canvas.clientHeight*scale);
    if(!w||!h||!meters)return;
    const count=Math.min(meters[0].length,Math.floor(w/(3*scale)));
    const step=w/count;
    if(finished && analysis.hard!==null){
      const a=analysis.hard/player.duration*w;
      ctx.fillStyle='#baffde12';ctx.fillRect(a,0,2/player.duration*w,h);
      ctx.fillStyle='#baffde75';ctx.fillRect(a,1,Math.min(w-a,2/player.duration*w),2*scale);
    }
    let max=.002;
    for(const row of meters)for(const v of row)max=Math.max(max,v);
    meters.forEach((row,index)=>{
      ctx.fillStyle=index===0?'#baffde':'#ff9463';
      const cell=h/meters.length;
      const y=cell*(index+.5);
      for(let i=0;i<count;i++){
        let v=0;
        for(let j=Math.floor(i*row.length/count);j<(i+1)*row.length/count;j++)v=Math.max(v,row[j]||0);
        const dy=Math.max(scale,cell*.405*Math.pow(v/max,.65));
        ctx.fillRect(i*step,y-dy,step*.61,dy*2);
      }
    });
    if(finished && alarms){
      ctx.fillStyle='#fcf6ae';
      alarms.forEach((a,i)=>{ if(a)ctx.fillRect(i*w/alarms.length,h-3*scale,w/alarms.length+1,3*scale) });
    }
  }
  function paintSoon(){
    cancelAnimationFrame(paint);
    paint=requestAnimationFrame(draw);
  }
  function preview(){
    const bars=new Float32Array(260);
    if(clip)clip.x.forEach((x,i)=>{
      const k=Math.floor(i*bars.length/clip.x.length);
      bars[k]=Math.max(bars[k],Math.abs(x));
    });
    meters=[bars];draw();
  }
  function revoke(){
    clearTimeout(saveTimer);
    for(const url of urls)URL.revokeObjectURL(url);
    urls=[];
    for(const key of ['export','csv'])$(key).removeAttribute('href');
    show('save',false);
  }
  function save(){
    if(!finished||rendering||!alarms)return;
    revoke();
    const rows=['block,start_ms,pattern_code,limiter_reduction_db'];
    alarms.forEach((a,i)=>rows.push([i,6*i,a,reduction[i].toFixed(5)].join(',')));
    urls=[wav(stems[1],true),URL.createObjectURL(new Blob([rows.join('\n')+'\n'],{type:'text/csv'}))];
    $('export').href=urls[0];$('csv').href=urls[1];show('save',true);
  }
  function closeWorker(){
    repeat.clear();
    worker?.terminate(); worker=null;
    clearTimeout(renderTimer);++request;revoke();
    busy=finished=rendering=false;
    if(stems)for(const part of stems.slice(1))part.fill(0);
    if(analysis)for(const row of analysis.tracks)row.fill(0);
    stems=alarms=reduction=analysis=meters=null;
    set('proof-details','');
    progress();
  }
  function clear(){
    generation++;
    player.clear();
    closeWorker();
    clip?.x.fill(0); clip=null; chosen=0;
    $('file').value='';
    $('personal').hidden=true;
    set('fileinfo','Up to 20 s · 25 MB. Stays in this tab.');
    error();set('result','Choose a recording');set('subtitle','Select a scene or choose a file.');
    tick(0,false);ui();draw();
  }
  function ready(){
    if(!clip)return;
    set('result',clip.name);
    set('subtitle',clip.personal?'This recording stays in the tab. Erase it at any time.':
      'Listen to the room first. Then separate speech to try the mix.');
    player.set([clip.x]);preview();ui();
  }
  async function pick(name,file){
    clear();
    const job=generation;
    set('subtitle','Reading audio…');
    try{
      let x;
      if(file) {
        x=await decode(file,20);
      } else {
        const response=await fetch(scenes[name][1],{credentials:'omit'});
        if(!response.ok)throw Error('The example is unavailable. Select another scene.');
        x=await decode(await response.blob(),20);
      }
      if(job!==generation){x.fill(0);return}
      if(energy(x).peak<.00001)throw Error('There is no usable sound in this file. Try a different recording.');
      clip={x,personal:!!file,name:file?'Your recording':scenes[name][0]};
      $('scene').value=name;
      $('centered').checked=name==='across'||name==='aside';
      if(file){
        $('personal').hidden=false;
        set('fileinfo',file.name+' · '+seconds(x.length/32000)+' loaded locally.');
      }
      ready();
    }catch(e){
      if(job!==generation)return;
      $('scene').value='';
      error(e.message);set('subtitle','Choose another scene or recording.');ui();
    }
  }
  function progress(done=0,total=0){
    if(total)$('progress').value=done/total;
    else $('progress').removeAttribute('value');
    set('percent',total?Math.floor(100*done/total)+'%':'');
  }
  function cancel(reason=''){
    const t=player.time();
    closeWorker();
    ready();player.seek(t);error(reason);
  }
  function choose(i) {
    repeat.stop();
    chosen=i;
    player.select(i);
    modeButtons.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)));
    set('subtitle',descriptions[i]); ui();
  }
  function switchData(){
    if(!finished)return;
    const data=levels(stems,$('match').checked);
    if(player.data?.length===3)player.replace(data);
    else {
      const t=player.time(),was=player.playing;
      player.set(data,1);
      if(t<player.duration)player.seek(t);
      choose(1);
      if(was)player.play().catch(showPlayError);
    }
    repeat.set();
  }
  function result(data) {
    if(!stems)stems=[clip.x,null,null];
    if(data.rest)stems[2]=data.rest;
    if(data.id!==request)return;
    rendering=busy=false;finished=true;
    stems[1]=data.mix;
    alarms=data.alarms;reduction=data.reduction;
    const n=alarms.reduce((k,v)=>k+!!v,0);
    set('alert-count',n?seconds(n*.006)+' with a warning flag':'No warning pattern flagged');
    set('peak','Mix peak '+peak(energy(stems[1]).peak));
    meters=analysis.tracks;
    const time=seconds(elapsed/1000);
    set('result',clip.name);
    set('proof-details',($('model').value==='big'?'Large':'Small')+' · UW last.pt · SHA-256 '+digest+
      '. '+alarms.length.toLocaleString('en-US')+' source blocks. '+($('centered').checked?'Direction and speech':'Speech')+' inference took '+time+
      ' in a browser worker, excluding download and mixing. '+n+' blocks flagged. Output aligned by '+
      (+$('profile').value?174:64)+' samples. No QNX scheduling is involved.');
    switchData(); ui();paintSoon();
    saveTimer=setTimeout(save,120);
  }
  function showPlayError(){ error('Playback was interrupted. Press Play to continue.') }
  function onMessage(data){
    switch(data.type){
      case 'verify':set('subtitle','Checking the source file and every assembled model weight…');break;
      case 'ready':{
        digest=data.digest;
        set('subtitle',$('centered').checked?'Finding speech in front…':'Finding the speech in your recording…');
        const copy=clip.x.slice();
        worker.postMessage({type:'separate',id:++request,room:copy,settings:settings()},[copy.buffer]);
        break;
      }
      case 'progress':progress(data.done,data.total);break;
      case 'separated':analysis=data;elapsed=data.elapsed;set('subtitle','Rendering the room and checking warning patterns…');break;
      case 'render':result(data);break;
      case 'error':cancel(data.error==='Failed to fetch'?
        'The model download failed. Retry, or choose the original last.pt under “Already have the model?”.':data.error);break;
    }
  }
  async function separate(){
    if(!clip||busy||finished)return;
    error();
    busy=true;
    progress();ui();
    const job=generation;
    try{
      const file=$('weights').files[0],model=$('model').value;
      const combined=$('centered').checked;
      if(combined) SpatialFilter.stereo(clip.x);
      if(file&&file.size>12000000)throw Error('This checkpoint is too large. Select the original last.pt.');
      set('subtitle',file||local?'Reading the local model…':'Getting the model from Hugging Face…');
      const channel=worker=new Worker('listen/focus-worker.js');
      channel.onmessage=({data})=>{if(channel===worker)onMessage(data)};
      channel.onerror=()=>{if(channel===worker)cancel('This browser could not start the audio engine. Try a recent version of Chrome or Safari.')};
      const manual=file?await file.arrayBuffer():null;
      if(job!==generation||channel!==worker)return;
      channel.postMessage({type:'load',model,local,manual,combined},manual?[manual]:[]);
    }catch(e){if(job===generation)cancel(e.message)}
  }
  function mix(){
    if(!finished)return;
    repeat.stop();
    clearTimeout(renderTimer);revoke();rendering=true;
    const s=settings(),id=++request;ui();
    renderTimer=setTimeout(()=>worker.postMessage({type:'mix',id,settings:s}),85);
  }
  function defaults(){
    $('speechDB').value=6;$('roomDB').value=-20;$('profile').value=0;
    settings();
  }
  function modelInfo(){
    const name=$('model').value;
    if(manifest)$('checkpoint').href=manifest[name].url;
    if(local)set('download','This Mac supplies the UW checkpoint. Audio processing stays in the browser.');
  }
  function forget(){
    clear();$('scene').value='';
    set('subtitle','Audio cleared from this tab. Saved downloads are unchanged.');
    defaults();
  }
  for(const id of ['roomDB','speechDB','profile'])$(id).oninput=mix;
  $('model').onchange=()=>{ $('weights').value='';modelInfo() };
  $('scene').onchange=()=>pick($('scene').value);
  $('file').onchange=()=>{const file=$('file').files[0];if(file)pick('personal',file)};
  $('pick').onclick=()=>$('file').click();
  const drop=$('drop');
  for(const event of ['dragover','dragleave','drop'])drop.addEventListener(event,e=>{
    e.preventDefault();drop.classList.toggle('over',event==='dragover'&&!busy);
    if(event==='drop'&&!busy&&e.dataTransfer.files[0])pick('personal',e.dataTransfer.files[0]);
  });
  $('clear').onclick=forget;
  $('new').onclick=()=>{cancel();defaults();player.seek(0)};
  $('cancel').onclick=()=>cancel();
  $('separate').onclick=separate;
  $('play').onclick=()=>player.playing?player.pause():player.play().catch(showPlayError);
  $('volume').oninput=()=>{
    player.volume=+$('volume').value/100;
    repeat.gain();
    player.select(player.channel);set('vol',$('volume').value+'%');
  };
  $('jump').onclick=()=>{player.seek(analysis.hard);player.play().catch(showPlayError)};
  $('back').onclick=()=>player.seek(player.time()-2);
  $('scrub').oninput=()=>player.seek(player.duration*(+$('scrub').value/1000));
  $('match').onchange=switchData;
  $('reset').onclick=()=>{defaults();mix();choose(1)};
  modeButtons.forEach((b,i)=>b.onclick=()=>choose(i));
  window.addEventListener('resize',paintSoon);
  window.addEventListener('pagehide',()=>{ clear();player.release();$('weights').value='' });
  window.addEventListener('pageshow',e=>{ if(e.persisted)location.reload() });
  fetch('listen/models/manifest.json').then(r=>r.json()).then(m=>{manifest=m;modelInfo()}).catch(()=>{});
  modelInfo();defaults();
  const scene=location.hash.slice(1);
  pick(Object.hasOwn(scenes,scene)?scene:'cafe');
})();
