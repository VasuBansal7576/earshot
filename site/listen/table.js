'use strict';
(() => {
  const $=id=>document.getElementById(id), all=q=>Array.from(document.querySelectorAll(q));
  const text=(id,value)=>{$(id).textContent=value};
  const seats=all('[data-seat]'), mixes=all('[data-mix]');
  const names=['left','center','right'], labels=['Left','Center','Right'];
  const local=document.body.dataset.local==='1'&&!document.body.dataset.arm;
  const player=new EarshotPlayer(tick,.45);
  const canvas=$('wave'),ctx=canvas.getContext('2d');
  const bars=seats.map(b=>Array.from({length:5},()=>{
    const i=document.createElement('i');
    b.querySelector('span').append(i);
    return i;
  }));
  let facing=1, mode=0, order, clip=null, graph, result=null;
  let turning=false, reading=false, solo=false, ready=false, seen=false, guess=null;
  let task=null, timeout, version=0, lastBar=0;
  const mic=tableMicrophone({
    begin(){player.pause();turning=true;text('notice','');permissions()},
    end(){turning=false;permissions()},
    accept:personal
  });

  function randomOrder() {
    const seat=order?.indexOf('0');
    const choices=EarshotTable.orders.filter(s=>s.indexOf('0')!==seat);
    return choices[Math.floor(Math.random()*choices.length)];
  }
  function target(){return order.indexOf('0')}
  function channel(){return solo?6:mode*3+facing}
  function permissions() {
    const blocked=turning||reading||!ready||!!task;
    $('deck').setAttribute('aria-busy',String(!!task||reading));
    for(const node of [...seats,...mixes,$('play'),$('again'),$('seek'),$('solo'),$('retry')])node.disabled=blocked;
    for(const id of ['choose','level','shuffle','consent']) $(id).disabled=turning||reading||!!task;
    if(!turning)$('record').disabled=reading||!!task||!$('consent').checked;
    $('guess').disabled=blocked||!seen;
    $('guess').hidden=guess!==null;
    $('run').disabled=blocked||!!clip&&!$('agree').checked||!!result?.timing;
    $('agree').disabled=blocked||!!result?.timing;
    $('erase').hidden=!clip;
    text('voice-name',clip?'Your clip':'Example reader');
  }
  function draw(t) {
    const data=graph?.[channel()];
    if(!data)return;
    const ratio=Math.min(2,devicePixelRatio||1);
    const width=Math.round(canvas.clientWidth*ratio),height=Math.round(canvas.clientHeight*ratio);
    if(canvas.width!==width)canvas.width=width;
    if(canvas.height!==height)canvas.height=height;
    const k=t/player.duration;
    ctx.clearRect(0,0,width,height);
    const step=width/data.length;
    for(let i=0;i<data.length;i++){
      const h=Math.max(2,height*data[i]);
      ctx.fillStyle=i/data.length<k?'#baffde':'#8097a2';
      ctx.fillRect(i*step,(height-h)/2,Math.max(1,step*.59),h);
    }
    ctx.fillStyle='#ffad7f';
    ctx.fillRect(Math.min(k*width,width-3),0,3,height);
  }
  function tick(t,playing) {
    $('seek').value=Math.round(1000*t/player.duration)||0;
    $('seek').setAttribute('aria-valuetext',t.toFixed(1)+' of '+player.duration.toFixed(1)+' seconds');
    text('time',t.toFixed(1)+' / '+player.duration.toFixed(1)+' s');
    text('play',playing&&!solo?'Pause':'Play table');
    text('solo',playing&&solo?'Pause voice':'Play the voice alone');
    $('solo').setAttribute('aria-pressed',String(playing&&solo));
    draw(t);
    if(!playing || performance.now()-lastBar>80){
      lastBar=performance.now();
      bars.forEach((wave,seat)=>{
        const data=graph?.[seat+3];
        wave.forEach((el,i)=>{
          const j=Math.floor(t/player.duration*data?.length)+i-2;
          const v=playing&&!solo&&data ? data[Math.max(0,Math.min(data.length-1,j))] : null;
          el.style.height=v===null?'':Math.round(16+84*v)+'%';
        });
      });
    }
  }
  function waveform(track){
    return Array.from({length:108},(_,i)=>{
      const a=Math.floor(i*track.length/108),b=Math.floor((i+1)*track.length/108);
      let energy=0;
      for(let j=a;j<b;j++) energy+=track[j]*track[j];
      return Math.min(1,Math.sqrt(energy/(b-a))*6.3);
    });
  }
  function show() {
    for (const [k,b] of seats.entries()){
      b.setAttribute('aria-pressed',String(facing===k));
      const marked=guess!==null&&k===target();
      b.classList.toggle('target',marked);
      b.setAttribute('aria-label',labels[k]+(marked?', target voice':''));
    }
    for (const [i,b] of mixes.entries())b.setAttribute('aria-pressed',String(mode===i&&!solo));
    $('face').style.transform='rotate('+40*(facing-1)+'deg)';
    text('guess','Choose '+names[facing]);
    if(!ready)return;
    player.select(channel());
    tick(player.time(),player.playing);
    const answer=guess===null?'':' The voice is '+names[target()]+'.';
    text('guide',solo?'That’s the voice to find. Press Play table to hear all three.':
      (mode===0?'Everyone · Facing '+names[facing]+'. Try In front to bring out one reader.':
        'In front · Facing '+names[facing]+'. Tap a different seat to turn while they read.')+answer);
  }
  async function start(only) {
    if(!ready||task||turning||reading)return;
    if(player.playing&&solo===only){player.pause();return}
    const restart=solo!==only&&!player.playing;
    solo=only;
    if(restart)player.seek(0);
    show();
    const id=version;
    try{
      if(!player.playing)await player.play();
      if(id!==version)return;
      if(!solo&&player.playing)seen=true;
      permissions();
    }catch{if(id===version)text('guide','Could not start playback. Check your output and try again.')}
  }
  function report() {
    const reveal=guess!==null&&ready;
    $('outcome').hidden=!reveal;
    if(!reveal)return;
    const correct=guess===target();
    text('answer',correct?'You found the voice.':'It was '+names[target()]+'.');
    text('retry','Replay facing '+names[target()]);
    text('result',correct?
      'You chose '+names[guess]+'. Try listening to the other seats and notice which words disappear.':
      'You chose '+names[guess]+'. Listen again with the filter facing the '+names[target()]+' seat.');
    $('numbers').replaceChildren();
    const showDb=n=>n===null?'—':(n>0?'+':'')+n.toFixed(1);
    result.scores.forEach(({room,forward,change},i)=>{
      const tr=document.createElement('tr'),th=document.createElement('th');
      th.scope='row';th.textContent=labels[i];tr.append(th);
      if(i===target()){
        tr.className='target';
        th.setAttribute('aria-label',labels[i]+', target voice');
      }
      for(const x of [room,forward,change]){
        const td=document.createElement('td');
        td.textContent=showDb(x);
        tr.append(td);
      }
      $('numbers').append(tr);
    });
    text('parity',result.parity?
      'The browser and QNX differed by at most '+result.parity.peak.toExponential(2)+' in sample value. Playback uses the QNX estimate.':
      'The filter ran in this tab. Your voice clip has stayed in the browser.');
    $('local').hidden=!local;
    $('agree-row').hidden=!clip;
    if(result.timing){
      const {blocks,p99,max}=result.timing;
      text('receipt',blocks.toLocaleString('en-US')+' blocks checked. Filter time on QNX was '+(p99/1000).toFixed(1)+' µs at the 99th percentile and '+(max/1000).toFixed(1)+' µs at most. Timing excludes transport and playback.');
    }
  }

  function closeWorker(){
    ++version;
    clearTimeout(timeout);
    task?.terminate();
    task=null;
  }
  function clearResult(){
    ready=false;
    player.clear();
    if(result)for(const x of result.tracks)x.fill(0);
    result=graph=null;
    ctx.clearRect(0,0,canvas.width,canvas.height);
    $('numbers').replaceChildren();
    $('outcome').hidden=true;
    $('agree').checked=false;
    text('parity','');text('receipt','');
    text('time','');text('play','Play table');text('solo','Play the voice alone');
    $('seek').value=0;
    $('solo').setAttribute('aria-pressed','false');
    for(const wave of bars)for(const bar of wave)bar.style.height='';
  }
  function failed(reason,guest){
    closeWorker();
    if(guest)text('receipt',reason);
    else {text('notice',reason);text('engine','Unavailable');text('guide','Choose a clip or shuffle the seats to try again.')}
    permissions();
  }
  function prepare({guest=false,reshuffle=false}={}) {
    if(turning||reading)return;
    closeWorker();
    const id=version;
    player.pause();
    const at=player.time();
    if(reshuffle){order=randomOrder();facing=1;mode=0;guess=null}
    if(!guest){
      if(guess===null)seen=false;
      clearResult();
      solo=false;
      text('engine','Preparing…');text('guide','Building three listening directions…');
      text('notice','');
    }else{
      if(!local||!ready||guess===null||(clip&&!$('agree').checked))return;
      text('receipt','Checking all three directions on this Mac…');
    }
    show();
    try {
      const worker=task=new Worker('listen/table-worker.js');
      timeout=setTimeout(()=>{
        if(id===version)failed(guest?'The guest timed out. Try again when the guest is free.':
          'Loading the table timed out. Shuffle to try again.',guest);
      },guest?60000:30000);
      permissions();
      worker.onerror=e=>{
        e.preventDefault();
        if(id===version)failed('Could not start the filter. Open the listening room from the launcher.',guest);
      };
      worker.onmessage=({data})=>{
        if(id!==version)return;
        if(data.error)return failed(data.error,guest);
        closeWorker();
        if(guest){
          // Guest comparison is the same take. Discard tab buffers before
          // replacing them and preserve the active seat and playback time.
          player.clear();
          result.tracks.forEach(x=>x.fill(0));
        }
        result=data;graph=result.tracks.map(waveform);
        ready=true;
        player.set(result.tracks,channel());
        if(guest)player.seek(at);
        text('engine',result.engine);
        report();show();permissions();
      };
      worker.postMessage({order,db:Number($('level').value),privateClip:clip,guest});
    }catch{failed('The listening room could not start. Open it with the local launcher.',guest)}
  }
  function personal(samples){
    mic.cancel();
    clip?.fill(0);
    clip=samples;
    $('personal').open=false;
    $('agree').checked=false;
    text('rec-state','');text('notice','');
    prepare({reshuffle:true});
  }
  function erase(){
    reading=false;
    mic.cancel();closeWorker();clearResult();
    clip?.fill(0);clip=null;
    guess=null;seen=false;solo=false;
    $('clip').value='';
    $('level').value='0';
    $('personal').open=false;
    text('rec-state','');text('notice','');text('result','');text('answer','');
    permissions();
  }

  function turnTo(seat, mix) {
    if(!ready||task||turning)return;
    facing=seat;
    mode=mix;
    solo=false;
    if(player.playing)seen=true;
    show();permissions();
  }
  seats.forEach((b,i)=>{
    b.onclick=()=>turnTo(i,1);
    b.onkeydown=e=>{
      if(e.shiftKey||e.ctrlKey||e.metaKey||e.altKey)return;
      const seat=({ArrowLeft:Math.max(i-1,0),ArrowRight:Math.min(i+1,2),Home:0,End:2})[e.key];
      if(!Number.isInteger(seat))return;
      e.preventDefault();
      turnTo(seat,1);
      seats[seat].focus();
    };
  });
  mixes.forEach((b,i)=>{b.onclick=()=>turnTo(facing,i)});
  $('play').onclick=()=>start(false);
  $('solo').onclick=()=>start(true);
  $('again').onclick=()=>player.seek(0);
  $('seek').oninput=()=>player.seek(player.duration*Number($('seek').value)/1000);
  $('level').onchange=()=>prepare();
  $('shuffle').onclick=()=>prepare({reshuffle:true});
  $('guess').onclick=()=>{
    if(!ready||task||turning||!seen||guess!==null)return;
    guess=facing;
    report();show();permissions();
    $('answer').focus({preventScroll:true});
    $('outcome').scrollIntoView({block:'nearest'});
  };
  $('retry').onclick=()=>{
    player.pause();
    turnTo(target(),1);
    player.seek(0);
    $('play').focus({preventScroll:true});
    $('deck').scrollIntoView({block:'nearest'});
    start(false);
  };
  $('run').onclick=()=>prepare({guest:true});
  $('agree').onchange=permissions;
  $('choose').onclick=()=>$('clip').click();
  $('clip').onchange=async e=>{
    const file=e.target.files[0];
    e.target.value='';
    if(!file||task||turning||reading)return;
    const id=++version;
    player.pause();
    reading=true;
    permissions();
    text('notice','Reading your clip…');
    try{
      const samples=await EarshotAudio.decode(file,6,false,2);
      if(id!==version){samples.fill(0);return}
      reading=false;
      personal(samples);
    }catch(error){
      if(id!==version)return;
      reading=false;
      text('notice',error.message||'Choose a short WAV file and try again.');
      permissions();
    }
  };
  $('erase').onclick=()=>{
    erase();
    prepare({reshuffle:true});
    text('notice','Clip cleared. The example is back.');
    $('personal').querySelector('summary').focus();
  };
  addEventListener('resize',()=>{if(ready)draw(player.time())});
  addEventListener('pagehide',()=>{
    erase();
    player.release();
  });
  addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
  $('private-local').hidden=!local;
  $('consent').checked=$('agree').checked=false;
  prepare({reshuffle:true});
})();
