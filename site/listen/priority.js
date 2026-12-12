'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const write=(id,s)=>{if($(id).textContent!==s)$(id).textContent=s};
  const {rate,place,blockAt,recordings}=EarshotPressure;
  const titles=['No load','Backup AI','Output first','Low priority'];
  const notes=[
    'The main model supplies almost the entire recording. The original room comes through during warm-up.',
    'The competing tasks run at the priority of the main model. The smaller model, on another CPU at priority 21, supplies most of the recording.',
    'Both models can fall behind. At priority 62, the output task keeps delivering the room while the models catch up.',
    'All four CPUs are busy at priority 22. Output at priority 10 has to wait. The AI still supplies most of the packets once processing resumes.'
  ];
  const fmt=n=>n.toLocaleString('en-US');
  const time=ms=>ms>=1000?(ms/1000).toFixed(3)+' s':ms.toFixed(2)+' ms';
  const enabled=['play','again','load','clock','joined','scrub','buffer'];
  const selection=Number(new URL(location.href).searchParams.get('row'));
  let runs,source,selected=selection>=1&&selection<=4&&Number.isInteger(selection)?selection-1:3;
  let schedule,clock=true,link,request;
  const buttons=[],plots=[];
  const player=new EarshotPlayer((t,playing)=>{
    const at=Math.min(134399,Math.floor(t*rate));
    const seq=blockAt(schedule[selected].starts,at);
    $('scrub').value=at;
    $('needle').style.left=100*at/134400+'%';
    write('play',playing?'Ⅱ Pause':'▶ Play');
    write('pos',t.toFixed(3)+' / 8.400 s');
    const msg=seq<0?'Waiting for packet '+fmt((~seq)+1):'Packet '+fmt(seq+1)+' / 1,400';
    write('packet',msg);
    $('packet').classList.toggle('hot',seq<0);
    $('scrub').setAttribute('aria-valuetext',t.toFixed(3)+' seconds. '+msg);
  },.15);

  function draw(){
    if(!schedule)return;
    plots.forEach((canvas,i)=>{
      const {width,height}=canvas.getBoundingClientRect(),scale=Math.min(2,devicePixelRatio||1);
      const w=canvas.width=Math.round(width*scale),h=canvas.height=Math.round(height*scale);
      if(!w||!h)return;
      const g=canvas.getContext('2d'),r=schedule[i];
      const samples=r.pcm.length/2;
      g.fillStyle=i===selected?'#baffde':'#9db5bd';
      for(let b=0;b<w;b+=Math.ceil(2*scale)){
        const a=2*Math.floor(b*samples/w),end=2*Math.min(samples,Math.floor((b+Math.ceil(2*scale))*samples/w));
        let peak=0;
        for(let k=a;k<end;k++)peak=Math.max(peak,Math.abs(r.pcm[k]));
        const high=Math.max(1,peak*h*.96);
        g.fillRect(b,h/2-high,Math.max(1,scale*1.4),2*high);
      }
      for(const [a,b] of r.gaps){
        g.fillStyle='#ff946329';g.fillRect(w*a/samples,0,w*(b-a)/samples,h);
        g.fillStyle='#ff9463';g.fillRect(w*a/samples,h/2-scale,Math.max(1,w*(b-a)/samples),scale*2);
      }
    });
  }

  function describe(){
    const r=runs[selected],s=schedule[selected];
    write('fifo','FIFO '+r.priority);
    write('name',titles[selected]);write('other',r.hog_priority?'FIFO '+r.hog_priority:'None');
    write('blocked',fmt(r.blocked_ticks));
    write('gap',time(r.max_finish_interval_ms));
    write('wire',time(r.largest_return_interval_ms));
    write('lost',clock?time(s.largest/16):'Clock off');
    write('explain',notes[selected]);
    write('quality','Speech SI-SNR was '+r.target_si_snr_db.toFixed(2)+' dB over the first six seconds of joined packets. The score leaves out the wait.');
    const labels=['Main AI','Backup AI','Raw room'];
    $('steps').replaceChildren(...['BIG','SMALL','RAW'].map((key,i)=>{
      const count=r.ladder[key]||0;
      const row=document.createElement('div');
      row.className='step step'+i;
      row.innerHTML='<span>'+labels[i]+'</span><i><b></b></i><span>'+fmt(count)+'</span>';
      row.querySelector('b').style.width=count/r.received*100+'%';
      return row;
    }));
    for(const [i,b] of buttons.entries())b.setAttribute('aria-pressed',String(selected===i));
    for(const [i,s] of schedule.entries()){
      buttons[i].querySelector('small').textContent=clock?
        (s.largest?time(s.largest/16)+' wait':'No wait'):'1,400 packets';
    }
    draw();player.onTick(player.time(),player.playing);
  }

  function choose(i){
    selected=i;player.select(i);describe();
    if(link)URL.revokeObjectURL(link);
    link=EarshotAudio.wav(source[i],true);
    $('download').href=link;
    $('download').download='earshot-'+runs[i].name+'-original-packets.wav';
    $('download').hidden=false;
    const url=new URL(location.href);url.searchParams.set('row',i+1);
    history.replaceState(null,'',url);
  }
  function mix(){
    const reserve=clock?+$('buffer').value:null;
    schedule=source.map((data,i)=>place(data,runs[i].arrivals_ns,reserve));
    const channels=schedule.map(s=>s.pcm);
    if(!player.data)player.set(channels,selected);
    else player.replace(channels);
    write('tip',clock?'Orange marks simulated waiting time. The audio plays as its packets become available.':
      'All returned packets are joined in order. This hides any wait between them.');
    $('clock').setAttribute('aria-pressed',String(clock));
    $('joined').setAttribute('aria-pressed',String(!clock));
    $('buffer').disabled=!clock;
    write('budget',clock?reserve+' ms':'Off');
    describe();
  }
  function fail(e){
    write('error',e.message+' Reload to retry.');
    $('error').hidden=false;$('board').setAttribute('aria-busy','false');
  }
  for(const id of enabled)$(id).disabled=true;
  $('play').onclick=()=>player.playing?player.pause():player.play().catch(fail);
  $('again').onclick=()=>player.seek(0);
  $('load').onclick=()=>player.seek(.68);
  $('scrub').oninput=()=>player.seek(+$('scrub').value/rate);
  $('volume').oninput=()=>{
    player.volume=+$('volume').value/100;player.select(selected);write('vol',$('volume').value+'%');
  };
  $('clock').onclick=()=>{clock=true;mix()};
  $('joined').onclick=()=>{clock=false;mix()};
  $('buffer').oninput=()=>{
    cancelAnimationFrame(request);request=requestAnimationFrame(mix);
  };
  window.addEventListener('pagehide',e=>{
    if(e.persisted){player.pause();return}
    cancelAnimationFrame(request);player.release();
    if(link)URL.revokeObjectURL(link);
  });
  recordings().then(({info,audio})=>{
    source=audio;runs=info.runs;
    write('repeated',info.repeat_equal?'Two separate no-load runs produced identical output samples. This is a single repeat.':'Two separate no-load runs differed.');
    for(const [i,r] of runs.entries()){
      const b=document.createElement('button');
      b.innerHTML='<span><b>'+titles[i]+'</b><small></small></span><canvas aria-hidden="true"></canvas>';
      b.onclick=()=>choose(i);
      b.dataset.row=r.name;
      buttons.push(b);plots.push(b.querySelector('canvas'));
      $('tracks').append(b);
    }
    for(const id of enabled)$(id).disabled=false;
    mix();choose(selected);
    new ResizeObserver(draw).observe($('tracks'));
    $('board').setAttribute('aria-busy','false');
  }).catch(fail);
})();
