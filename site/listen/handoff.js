/* The phrase and the real output use the same sequence index throughout.
 * Clock-relative positions in the CPU plot come from QNX finish stamps. */
'use strict';
(() => {
  const by=id=>document.getElementById(id);
  const words=by('words'), out=by('hear-out');
  const feed=['Direct','Backup','Main'];
  const set=(id,text)=>{if(by(id).textContent!==text)by(id).textContent=text};
  const btns=['hear-fail','hear-in','hear-out','hear-reset','lift'];
  let catalog,record,pcm,version=0,visible=false,revealed=false,playingWindow=false;
  let loaded=-1,word=-1,replayEnd=0,animationState,letterFrames=[],bars=[];
  const spot=EarshotSpot(()=>record,()=>player.time());
  const player=new EarshotPlayer((t,playing)=>{
    if(!record||!pcm)return;
    const b=spot.blockAt(t);
    if(playing&&playingWindow&&t>=replayEnd){
      playingWindow=false;player.pause();return;
    }
    if(loaded===b&&animationState===playing)return;
    loaded=b;animationState=playing;
    const w=catalog.words.findIndex(([,from,to])=>t>=from&&t<to);
    if(w!==word){
      letterFrames[word]?.classList.remove('playing');
      letterFrames[w]?.classList.add('playing');word=w;
    }
    by('block').value=b;
    by('needle').style.left=100*t/player.duration+'%';
    set('played',t.toFixed(3)+' s');
    if(revealed){
      const line='Block '+b+' · '+feed[record.sequence[b]];
      set('active-stage',line);
      by('active-stage').dataset.step=record.sequence[b];
      if(b>=record.first-7&&b<=record.last+7||bars.some(x=>x.classList.contains('current')))
        bars.forEach(el=>el.classList.toggle('current',+el.dataset.block===b));
    }
    by('block').setAttribute('aria-valuetext',t.toFixed(3)+' seconds, block '+b+(revealed?', '+feed[record.sequence[b]]:''));
    set('hear-fail',playing?'Ⅱ Pause':t>0?'▶ Resume':'▶ Play clip');
  },.3);

  function select(i){
    player.select(i);
    spot.enable(i===1);
    by('hear-in').setAttribute('aria-pressed',String(i===0));
    out.setAttribute('aria-pressed',String(i===1));
    set('clip-place',(i?'QNX output':'Original room')+' · 8.4 s');
    draw();
  }
  function draw(){
    if(!record||!pcm)return;
    const c=by('roll'),dpr=Math.min(2,devicePixelRatio||1);
    const width=c.width=Math.round(c.clientWidth*dpr),h=c.height=Math.round(c.clientHeight*dpr);
    const ctx=c.getContext('2d'),x=pcm[player.channel];
    const pitch=Math.ceil(3*dpr),k=.47*h/x.reduce((p,v)=>Math.max(p,Math.abs(v)),.01);
    if(revealed){
      ctx.fillStyle='#ff946324';
      ctx.fillRect(width*record.first/record.received,0,width*(record.last-record.first)/record.received,h);
    }
    for(let i=0;i<width;i+=pitch){
      const b=Math.floor(i/width*record.received);
      let p=0;
      const end=Math.min(x.length,Math.ceil((i+pitch)/width*x.length));
      for(let j=Math.floor(i/width*x.length);j<end;j++)p=Math.max(p,Math.abs(x[j]));
      const y=Math.max(1,p*k);
      ctx.fillStyle=revealed&&b>=record.first&&b<record.last?'#ff9463':'#baffde';
      ctx.fillRect(i,h/2-y,pitch-1,2*y);
    }
  }
  async function start(){
    pauseRoom();
    window.dispatchEvent(new CustomEvent('earshot-playback',{detail:'handoff'}));
    for(const a of [fault,...document.querySelectorAll('audio')])a.pause();
    try{await player.play()}catch{set('played','Tap Play to retry.')}
  }
  function go(t,rate=1){
    playingWindow=false;player.seek(t,rate);
  }
  function selectedWindow(speed,at=record.first) {
    if(!pcm)return;
    player.pause();select(1);
    const from=Math.max(0,at*.006-(speed===1 ? .62 : .21));
    replayEnd=Math.min(player.duration,(at+record.last-record.first)*.006+(speed===1 ? .62 : .21));
    go(from,speed);playingWindow=true;start();
  }
  function reveal(){
    if(!record||!pcm)return;
    revealed=true;by('conceal').hidden=true;by('answer-handoff').hidden=false;
    spot.reveal();
    const at=record.word_index!==null?'during “'+catalog.words[record.word_index][0]+'”':'in the pause after “advance”';
    set('cover',record.small*6+' ms on backup.');
    by('cover').focus({preventScroll:true});
    set('covered','The stop came '+at+'. '+record.small+' backup blocks'+(record.raw?' and '+record.raw+' direct blocks':'')+' carried the conversation until the main model returned.');
    set('clip-details','Blocks '+record.first+'–'+(record.last-1)+' · '+record.received.toLocaleString('en-US')+' returned · '+record.silent+' entirely zero. Longest output interval '+record.max_interval_ms.toFixed(2)+' ms.');
    by('narrow').replaceChildren();
    bars=[];
    const blockPeak=[];
    for(let b=record.first-6;b<record.last+6;b++){
      const el=document.createElement('i');
      el.dataset.step=record.sequence[b];el.dataset.block=b;
      const x=pcm[1].subarray(b*192,(b+1)*192);
      blockPeak.push(x.reduce((p,v)=>Math.max(p,Math.abs(v)),0));
      by('narrow').append(el);bars.push(el);
    }
    const maximum=Math.max(.00001,...blockPeak);
    bars.forEach((el,i)=>el.style.height=(10+blockPeak[i]*90/maximum)+'%');
    if(record.word_index!==null)letterFrames[record.word_index].classList.add('at-stop');
    loaded=-1;player.onTick(player.time(),player.playing);draw();
  }
  async function choose(id){
    const v=++version;
    const take=catalog.takes.find(t=>t.id===id)||catalog.takes[0];
    player.clear();player.speed=1;
    loaded=word=-1;playingWindow=revealed=false;
    pcm=record=null;spot.clear();spot.enable(false);
    by('answer-handoff').hidden=true;by('conceal').hidden=false;
    btns.forEach(k=>by(k).disabled=true);
    set('words','Preparing the recording…');
    set('clip-message','Checking the files…');
    set('active-stage','Reveal to inspect');set('played','0.000 s');
    by('active-stage').removeAttribute('data-step');
    by('needle').style.left='0%';by('roll').width=by('roll').width;
    by('take').value=take.id;
    by('input-wav').href=take.files.in.path;by('output-wav').href=take.files.out.path;
    by('block-csv').href='../docs/evidence/field/'+take.records;
    by('kernel-trace').href='../docs/evidence/field/'+take.kernel;
    by('from-clip').href='trace.html?take='+take.id;
    set('join-result','Worker '+take.pids[0]+' stopped. QNX started '+take.pids[1]+'. The kernel recorded the main thread’s death '+take.death_us.toFixed(1)+' µs after the stop request. The guest logged '+take.held+' held tick'+(take.held===1?'':'s')+'.');
    try{
      const data=await Promise.all([EarshotAudio.evidence(take.files.in),EarshotAudio.evidence(take.files.out)]);
      if(v!==version)return;
      pcm=data;record=take;
      words.replaceChildren();
      letterFrames=catalog.words.map(([word,from])=>{
        const button=document.createElement('button');button.textContent=word;
        button.onclick=()=>{go(Math.max(0,from-.035));start()};
        words.append(button,' ');return button;
      });
      player.set(pcm,1);select(1);
      set('clip-message','Real-time replay · Start at low volume.');
      btns.forEach(k=>by(k).disabled=false);
    }catch(e){
      if(v!==version)return;
      set('words','Audio unavailable.');set('clip-message',e.message);
    }
  }
  async function load(){
    if(visible)return;
    visible=true;
    try{
      const r=await fetch('listen/crash/index.json');
      if(!r.ok)throw Error();
      catalog=await r.json();
      const select=by('take');
      catalog.takes.forEach((t,i)=>select.add(new Option(String(i+1),t.id)));
      by('take-choice').hidden=catalog.takes.length<2;
      select.onchange=()=>choose(select.value);
      const id=new URLSearchParams(location.search).get('take');
      await choose(id);
    }catch{
      set('words','Open the recording with Listen.command or the hosted site.');
      set('clip-message','The original files require a local or hosted web page.');
      by('inspect-handoff').hidden=true;
    }
  }
  by('hear-fail').onclick=()=>{
    if(player.playing){player.pause();return}
    if(playingWindow||player.speed!==1)go(0);
    start();
  };
  by('quarter').onclick=()=>selectedWindow(.25);
  by('normal').onclick=()=>selectedWindow(1);
  by('hear-reset').onclick=()=>go(0);
  by('hear-in').onclick=()=>select(0);out.onclick=()=>select(1);
  by('lift').onclick=reveal;
  by('your-spot').onclick=()=>selectedWindow(.25,spot.block);
  by('next-fault').hidden=location.protocol==='file:';
  by('next-fault').onclick=e=>{
    if(e.altKey||e.ctrlKey||e.shiftKey||e.metaKey)return;
    pauseRoom();stopOther();load();
    by('restart-title').focus({preventScroll:true});
  };
  by('block').oninput=()=>go(+by('block').value*.006);
  for(const a of [main,fault])a.addEventListener('play',()=>player.pause());
  document.addEventListener('play',e=>{if(e.target.tagName==='AUDIO')player.pause()},true);
  addEventListener('earshot-playback',e=>{if(e.detail!=='handoff')player.pause()});
  addEventListener('pagehide',e=>{if(e.persisted)player.pause();else player.release()});
  new ResizeObserver(draw).observe(by('roll'));
  const observer=new IntersectionObserver(entries=>{
    if(entries.some(e=>e.isIntersecting)){observer.disconnect();load()}
  },{rootMargin:'500px'});
  observer.observe(by('fault'));
})();
