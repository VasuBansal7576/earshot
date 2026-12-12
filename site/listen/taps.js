'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const write=(id,s)=>{if($(id).textContent!==s)$(id).textContent=s};
  const mix=[...$('mix').children];
  const actions=[
    ['Lift the voice','Speech goes from 0 to +6 dB. Listen for what changes around the clatter.'],
    ['Lower the room','Everything else goes to −20 dB. Listen for dishes that stay attached to the words.'],
    ['Choose Nature','Nature asks QNX for extra sound estimates. The preset changes several gains together.'],
    ['Return to Café','Café restores +6 dB for speech and −20 dB for other sounds. The extra tracks stay enabled.'],
    ['Open Fit','This tap changes only the phone screen. The audio keeps the same profile.'],
    ['Try mild loss','QNX applies the mild profile. Watch how the gains change across frequencies.'],
    ['Try sloping loss','The sloping profile asks for more help at the high end of the spectrum.'],
    ['Try moderate loss','This uncalibrated setting stays on through the restart. Listen for a change in the room.'],
    ['Open Chaos','The fault controls are now visible. The two speech workers are still running.'],
    ['Arm the stop','One tap arms the command. Both process numbers stay the same.'],
    ['Confirm the stop','The next tap stops the main worker. Listen for a break and check the process numbers.']
  ];
  const player=new EarshotPlayer(tick,.2);
  const colors=['#e3d8ff','#ff996f','#baffde'];
  const labels=['Room','Backup','Main'];
  const fmt=n=>n.toLocaleString('en-US');
  const percent=n=>100*n/data.blocks+'%';
  let data,step=0,block=0,channel=1,start=0,mode='',busy=false;
  let buffer,job=0,shot='',images=new Map(),shown=-1,disposed=false,cue=null;
  function message(t){write('status',t)}
  function notice(reason=''){
    $('error').hidden=!reason;write('error',reason);
    if(reason)message(reason);
  }
  function loadPicture(name){
    if(images.has(name))return images.get(name);
    const task=EarshotAudio.recording(data.files[name]).then(async bytes=>{
      if(disposed)return;
      const url=URL.createObjectURL(new Blob([bytes],{type:'image/png'}));
      try{
        const img=new Image();img.src=url;await img.decode();
        if(img.naturalWidth!==780||img.naturalHeight!==1688)throw Error();
        return url;
      }catch(e){URL.revokeObjectURL(url);throw e}
    }).catch(()=>{images.delete(name);return null});
    images.set(name,task);
    return task;
  }
  async function screen(done){
    const act=data.steps[step],name=done?act.after:act.before;
    if(name===shot)return;
    const current=step;
    shot=name;
    $('spot').hidden=true;
    const url=await loadPicture(name);
    if(shot!==name||disposed)return;
    if(!url){
      $('phone').hidden=true;
      write('snapshot','Image unavailable. Select this tap again to retry.');
      shot='';return;
    }
    $('phone').src=url;$('phone').alt=actions[current][0]+(done?' · after':' · before')+' the recorded tap';
    $('phone').hidden=false;
    write('snapshot','Screenshot · '+(done?'After':'Before')+' tap '+(current+1)+' of 11');
    const spot=$('spot');
    spot.style.left=100*act.x/390+'%';spot.style.top=100*act.y/844+'%';
    spot.style.width=(100*act.width/390)+'%';spot.style.height=(100*act.height/844)+'%';
    spot.setAttribute('aria-label',actions[current][0]+' · play this tap');
    spot.hidden=done;
    if(!done)loadPicture(act.after);
  }
  function status(){
    const active=busy||player.playing;
    write('play',active&&mode==='tap'?(busy?'Cancel':'Pause tap'):'Play this tap');
    write('run',active&&mode==='all'?(busy?'Cancel':'Pause all'):'Play all 39 s');
    $('play').dataset.state=active&&mode==='tap'?'playing':'idle';
    $('spot').disabled=active;
    $('prev').disabled=!step;
    $('next').disabled=step===actions.length-1;
    mix.forEach((b,i)=>b.setAttribute('aria-pressed',String(channel===i)));
  }
  function panel(){
    const s=data.steps[step],a=data.restart;
    $('step').selectedIndex=step;
    write('number',String(step+1).padStart(2,'0')+' / 11');
    write('change',actions[step][1]);
    $('selection').style.left=percent(s.start);$('selection').style.width=percent(s.end-s.start);
    $('stamp').style.left=percent(s.marker);
    let note='Tap bracket · blocks '+fmt(s.bracket[0])+'–'+fmt(s.bracket[1])+
        '. The strip follows QNX output, even while you listen to Room.';
    if(step===9)note='Armed only. Main process '+a.main+' and backup '+a.backup+' are still running.';
    if(step===10){
      note='Main '+a.main+' → '+a.replacement+'. Backup '+a.backup+' stayed.';
      if(data.fallback!==null&&data.back!==null)note+=' Main returned after '+(data.back-data.fallback)+' fallback blocks.';
    }
    write('receipt',note);status();
  }
  function show(b){
    block=Math.max(0,Math.min(data.blocks-1,b));
    const i=data.steps.findIndex(s=>s.end>block);
    if(shown!==i){step=shown=i;panel()}
    screen(block>=data.steps[i].marker);
    const lane=Number(data.routes[block]);
    write('clock',(block*.006).toFixed(2)+' s');
    write('block','Block '+fmt(block));
    const override=Number(data.override[block]);
    write('lane','QNX · '+labels[lane]+(override===6?' · monitor unavailable':override?' · override':''));
    $('lane').style.color=colors[lane];
    $('seek').value=block;
    $('seek').setAttribute('aria-valuetext','Block '+fmt(block)+', '+(block*.006).toFixed(2)+' seconds');
    $('pointer').style.left=percent(block);
  }
  function tick(t){
    if(!mode||!data)return;
    const last=start+Math.round(player.duration/.006)-1;
    show(Math.min(last,start+Math.floor(t/.006)));
  }
  function stop(){
    job++;mode='';busy=false;player.clear();status();
  }
  function move(b){
    cue=null;
    stop();show(b);notice();
    message('Recorded controls. Press Play this tap or the highlighted button.');
  }
  function draw(){
    if(!data)return;
    const c=$('bars'),ctx=c.getContext('2d'),ratio=Math.min(2,devicePixelRatio||1);
    const w=c.width=Math.round(c.clientWidth*ratio),h=c.height=Math.round(c.clientHeight*ratio);
    const bins=Math.floor(w/(ratio*3));
    for(let i=0;i<bins;i++){
      let peak=0,lane=2;
      for(let j=Math.floor(i*data.blocks/bins);j<(i+1)*data.blocks/bins;j++){
        peak=Math.max(peak,data.peaks[j]);lane=Math.min(lane,Number(data.routes[j]));
      }
      const y=Math.max(ratio,h*.43*Math.pow(peak/33000,.37));
      ctx.fillStyle='#b1ccd4';
      ctx.fillRect(w*i/bins,h*.46-y,w/bins*.62,2*y);
      ctx.fillStyle=colors[lane];ctx.fillRect(w*i/bins,h-4*ratio,w/bins+1,4*ratio);
    }
  }
  async function play(next){
    if(mode===next&&(busy||player.playing)){
      if(busy){stop();message('Stopped loading. You can try again.')}
      else{player.pause();message('Paused. Select the same button to continue.')}
      return;
    }
    const resume=mode===next&&player.data;
    if(!resume)stop();
    const id=++job;
    mode=next;busy=true;notice();status();
    try{
      const activated=player.activate();
      if(!buffer){
        message('Verifying both kitchen recordings…');
        buffer=Promise.all(['in.wav','out.wav'].map(name=>EarshotAudio.evidence(data.files[name],data.blocks)));
        buffer.catch(()=>{buffer=null});
      }
      const [audio]=await Promise.all([buffer,activated]);
      if(job!==id||disposed)return;
      if(!resume){
        const s=data.steps[step];
        start=mode==='all'?0:s.start;
        const end=mode==='all'?data.blocks:s.end;
        player.set(audio.map(x=>x.subarray(start*192,end*192)),channel);
        if(next==='tap'&&cue!==null&&cue>=start&&cue<end)player.seek((cue-start)*.006);
        cue=null;
      }
      if(mode==='all')for(const s of data.steps){loadPicture(s.before);loadPicture(s.after)}
      await player.play();
      if(id!==job)return;
      busy=false;status();
      message(mode==='all'?'Playing one continuous recording.':'Playing the passage around this tap.');
    }catch{
      if(job!==id)return;
      stop();notice('Could not play the complete recording. Check the files and try again.');
    }
  }
  player.addEventListener('pause',()=>{if(data)status()});
  player.addEventListener('ended',()=>{
    if(!mode)return;
    const whole=mode==='all';
    const last=whole?data.blocks-1:data.steps[step].end-1;
    stop();show(last);
    message(whole||step===10?'Recording complete. Replay a tap or switch to Room.':'Select the next tap to continue, or play this one again.');
  });
  async function capture(){
    const packed=$('tap-files');
    if(packed){
      const {index,files}=JSON.parse(packed.textContent);
      packed.remove();
      // Keep the same byte counts and SHA checks as the hosted player.
      for(const [name,info] of Object.entries(index.files)){
        const encoded=files[name];
        if(!encoded?.startsWith('data:'))throw Error();
        for(const link of document.querySelectorAll('.links a')){
          if(link.getAttribute('href')===info.path){
            link.href=encoded;
            link.download=name;
          }
        }
        info.path=encoded;
      }
      return index;
    }
    const response=await fetch('listen/controller/index.json');
    if(!response.ok)throw Error();
    return response.json();
  }
  async function load(){
    const d=await capture();
    if(d.steps.length!==actions.length||d.blocks!==6500||d.peaks.length!==6500||
       !/^[0-2]{6500}$/.test(d.routes)||!/^[0-6]{6500}$/.test(d.override)||
       d.steps.some((s,i)=>s.start!==(i?d.steps[i-1].end:0)||s.end<=s.marker||s.marker<s.start)||
       d.steps.at(-1).end!==6500)throw Error();
    if(disposed)return;
    data=d;
    actions.forEach(([name],i)=>$('step').add(new Option(name,String(i))));
    for(const id of ['play','run','restart','seek','step'])$(id).disabled=false;
    mix.forEach((b,i)=>{
      b.disabled=false;
      b.onclick=()=>{channel=i;player.select(i);status()};
    });
    $('step').onchange=()=>move(data.steps[+$('step').value].start);
    $('prev').onclick=()=>move(data.steps[step-1].start);
    $('next').onclick=()=>move(data.steps[step+1].start);
    $('restart').onclick=()=>move(data.steps[10].start);
    $('seek').oninput=()=>{
      const b=+$('seek').value;
      if(mode==='all'&&!busy)player.seek(b*.006);
      else {
        move(b);cue=b;
        message('Press Play this tap to listen from the selected block.');
      }
    };
    $('play').onclick=()=>play('tap');
    $('spot').onclick=()=>{stop();cue=null;play('tap')};
    $('run').onclick=()=>play('all');
    $('volume').oninput=()=>{player.volume=+$('volume').value/100;player.select(channel);write('level',$('volume').value+'%')};
    write('totals',fmt(data.blocks)+' blocks returned · '+data.held+' held ticks · '+
      data.silent+' all-zero blocks · '+data.late.length+' output intervals over 12 ms.');
    draw();show(location.hash==='#restart'?data.steps.at(-1).start:0);
  }
  window.addEventListener('resize',draw);
  window.addEventListener('pagehide',()=>{
    disposed=true;job++;player.release();buffer=null;
    images.forEach(x=>x.then(url=>{if(url)URL.revokeObjectURL(url)}));
    images.clear();
  });
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
  load().catch(()=>notice('Could not load the kitchen run. Open the listening room from the project launcher and refresh.'));
})();
