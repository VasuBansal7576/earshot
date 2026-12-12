/* The two runs share a listening protocol, never audio samples or a clock. */
'use strict';
window.earshotStall=async function(chosen,info,inspect){
  const $=id=>document.getElementById('stall'+(id?'-'+id:''));
  const buttons=[...document.querySelectorAll('[data-cut]')];
  const path='listen/stalls/',base=await fetch(path+'index.json');
  if(!base.ok)throw Error('Missing time map');
  const table=await base.json(),run=table[chosen];
  const {rate,frames}=table,duration=frames/rate;
  if(!run||run.clock_sha256!==info.host_delivery.timing_sha256||rate!==16000||duration!==6)
    throw Error('Wrong recording');
  const fmt=n=>n.toLocaleString('en-US');
  const clock=$('clock'),play=$('play'),cursor=$('position'),status=$('status'),save=$('save');
  const canvas=$('canvas'),g=canvas.getContext('2d'),control=$('near');
  const cache=new Map();
  let audio,clip,track,request=0,raf=0,origin=0,position=0,sound=null,door=null;
  let peaks=[],fraction=0;
  const point=run.source_frame/rate,delay=(run.return_gap_ns/1e6).toFixed(3);
  $('fact').textContent='The Mac waited '+delay+' ms between source blocks '+fmt(run.after_seq)+' and '+
    fmt(run.before_seq)+', the longest return interval in this run. Compare the same six seconds three ways.';
  $('tick').onclick=()=>{halt();inspect(run.before_seq)};
  for(const b of buttons){
    const r=run.clips[b.dataset.cut];
    if(b.dataset.cut!=='file')b.querySelector('small').textContent=
      r.waiting_ms?fmt(r.waiting_ms)+' ms waiting':'No wait after start';
    b.onclick=()=>{if(b.getAttribute('aria-pressed')!=='true'||!sound)select(b.dataset.cut)};
  }
  function resize(){
    const dpr=Math.min(devicePixelRatio||1,2),w=canvas.clientWidth,h=canvas.clientHeight;
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);g.scale(dpr,dpr);
    peaks=[];
    if(sound&&w){
      const count=Math.max(1,Math.floor(w/4)),l=sound.getChannelData(0),r=sound.getChannelData(1);
      for(let i=0;i<count;i++){
        let peak=0;
        for(let k=Math.floor(frames*i/count);k<Math.floor(frames*(i+1)/count);k++)
          peak=Math.max(peak,Math.abs(l[k]),Math.abs(r[k]));
        peaks.push(Math.sqrt(peak/.501188));
      }
    }
    draw();
  }
  function draw(){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    g.clearRect(0,0,w,h);
    if(!sound)return;
    for(const [a,b] of clip.gaps){
      const x=w*a/frames;
      g.fillStyle='#ffd5b1';g.fillRect(x,0,Math.max(2,w*(b-a)/frames),h);
      g.fillStyle='#b54714';g.fillRect(x,0,2,h);
    }
    const x=position/duration*w;
    peaks.forEach((v,i)=>{
      const left=i*w/peaks.length,height=Math.max(1,h*.92*v);
      g.fillStyle=left<x?'#1747ce':'#667780';
      g.fillRect(left,h/2-height/2,2.6,height);
    });
    g.fillStyle='#132834';g.fillRect(Math.min(w-2,x),0,2,h);
    clock.textContent=position.toFixed(2)+' s';
    cursor.value=String(position);
    cursor.setAttribute('aria-valuetext',position.toFixed(2)+' seconds of six');
  }
  function now(){return track?Math.min(duration,Math.max(0,audio.currentTime-origin)):position}
  function frame(){
    if(!track)return;
    position=now();draw();raf=requestAnimationFrame(frame);
  }
  function halt(){
    cancelAnimationFrame(raf);
    fraction++;
    if(track){
      position=now();
      track.onended=null;
      // Taper only the player's volume at a user-initiated seek or stop.
      const at=audio.currentTime;
      door.gain.cancelScheduledValues(at);
      door.gain.setTargetAtTime(0,at,.002);
      track.stop(at+.015);
      track=null;
    }
    play.textContent=position>=duration?'Replay':'Play';
    draw();
  }
  async function start(at){
    halt();
    if(!sound)return;
    const id=++fraction;
    try{
      audio??=new AudioContext();
      await audio.resume();
      if(id!==fraction||!sound)return;
      const node=audio.createBufferSource(),amplitude=audio.createGain();
      node.buffer=sound;node.connect(amplitude);amplitude.connect(audio.destination);
      const when=audio.currentTime;
      position=at>=duration?0:at;
      origin=when-position;
      const end=origin+duration,edge=Math.min(.008,(end-when)*.4);
      amplitude.gain.setValueAtTime(0,when);
      amplitude.gain.linearRampToValueAtTime(.8,when+edge);
      amplitude.gain.setValueAtTime(.8,end-edge);
      amplitude.gain.linearRampToValueAtTime(0,end);
      node.onended=()=>{
        if(track!==node)return;
        cancelAnimationFrame(raf);
        position=duration;track=null;play.textContent='Replay';draw();
      };
      node.start(when,position);
      track=node;door=amplitude;play.textContent='Pause';frame();
    }catch{
      if(id===fraction)status.textContent='Playback is unavailable here. Download the recording below.';
    }
  }
  async function decode(file){
    if(cache.has(file.sha256))return cache.get(file.sha256);
    const res=await fetch(path+file.file);
    if(!res.ok)throw Error('Missing clip');
    const bytes=await res.arrayBuffer();
    const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    if(Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')!==file.sha256||
        file.frames!==frames||bytes.byteLength!==56+8*frames)throw Error('Clip mismatch');
    const b=new AudioBuffer({numberOfChannels:2,sampleRate:rate,length:frames});
    const l=b.getChannelData(0),r=b.getChannelData(1),pcm=new DataView(bytes,56);
    for(let i=0;i<frames;i++){
      l[i]=pcm.getFloat32(8*i,true);r[i]=pcm.getFloat32(8*i+4,true);
      if(!(Math.max(Math.abs(l[i]),Math.abs(r[i]))<=.501188))throw Error('Invalid sample');
    }
    cache.set(file.sha256,b);return b;
  }
  async function select(key){
    const id=++request;
    halt();sound=null;position=0;clip=run.clips[key];
    play.disabled=control.disabled=cursor.disabled=true;
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.cut===key));
    clock.textContent='0.00 s';cursor.value=0;play.textContent='Play';
    $('key').hidden=!clip.gaps.length;
    status.textContent='Checking this stereo excerpt…';
    save.removeAttribute('href');resize();
    try{
      const pcm=await decode(clip);
      if(id!==request)return;
      sound=pcm;resize();
      status.textContent=key==='file'?'The file plays consecutive source blocks with all arrival gaps removed.':
        'Playback began '+fmt(clip.startup_ms)+' ms after the first packet in the full run. '+
        (clip.gaps.length?'In this excerpt it waited '+fmt(clip.waiting_ms)+' ms for audio.':
          'This excerpt played through without stopping.');
      save.href=path+clip.file;
      play.disabled=control.disabled=cursor.disabled=false;
    }catch{
      if(id===request)status.textContent='Could not verify the audio. Choose this mode again to retry.';
    }
  }
  play.onclick=()=>track?halt():start(position);
  control.onclick=()=>start(Math.max(0,point-1.15));
  cursor.oninput=()=>{
    const pos=Number(cursor.value);
    if(track)start(pos);
    else{halt();position=pos;play.textContent=pos>=duration?'Replay':'Play';draw()}
  };
  new ResizeObserver(resize).observe(canvas);
  window.addEventListener('pagehide',()=>{halt();audio?.close();audio=null});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)halt()});
  $('').hidden=false;
  if(location.hash==='#stall')$('').scrollIntoView();
  await select('adaptive');
};
