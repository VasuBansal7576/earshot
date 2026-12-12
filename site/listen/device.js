'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const set=(id,text)=>{if($(id).textContent!==text)$(id).textContent=text};
  const f=n=>n.toLocaleString('en-US'), ms=n=>n.toFixed(2)+' ms';
  const level=peak=>peak ? (20*Math.log10(peak/32768)).toFixed(2)+' dBFS' : 'Zero';
  const palette=['#84969f','#7fb3ff','#baffde','#ff9463'];
  const states=['Raw room','Backup model','Main model','Warning'];
  const tracks=[$('input'),$('output')];
  const rate=16000,frames=134400;
  const named=['crash','pause','burst','siren','stall','baseline'];
  const exposed=['room','street','graph2','faults2','warning2','stall2'];
  let data,pcm,model,row,route=1,paint;
  const player=new EarshotPlayer(tick,.10);
  function error(e){
    $('panel').setAttribute('aria-busy','false');
    set('error',e.message||'The recording could not be opened.');
    $('error').hidden=false;
  }
  async function recording(entry,key){
    if(!entry || entry.path!=='listen/device/'+key+'.wav' || entry.frames!==frames ||
       !Number.isInteger(entry.start_frame)||entry.start_frame<0||entry.start_frame+frames>182400)
      throw Error('Unexpected audio entry.');
    const response=await fetch(entry.path);
    if(!response.ok)throw Error('One of the device recordings is unavailable.');
    const bytes=await response.arrayBuffer();
    if(bytes.byteLength!==44+1900*384)throw Error('Recording length does not match the driver trace.');
    const v=new DataView(bytes);
    if(v.getUint32(0,true)!==0x46464952 || v.getUint16(20,true)!==1 || v.getUint16(22,true)!==2 ||
       v.getUint32(24,true)!==rate || v.getUint16(34,true)!==16 || v.getUint32(40,true)!==1900*384)
      throw Error('Expected 16 kHz stereo PCM.');
    if(globalThis.crypto?.subtle){
      const hash=await crypto.subtle.digest('SHA-256',bytes);
      if(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')!==entry.sha256)
        throw Error('The returned audio does not match the device record.');
    }
    const samples=new Float32Array(frames*2);
    for(let i=0,start=44+entry.start_frame*4;i<samples.length;i++)samples[i]=v.getInt16(start+2*i,true)/32768;
    return samples;
  }

  function moments(r){
    const d=r.faults2.disruptions, w=r.warning2.muted_siren, s=r.stall2.interruption;
    const count=n=>Object.entries(n.steps).map(([key,num])=>num+' '+({BIG:'main',SMALL:'backup',RAW:'raw'})[key]).join(', ');
    return [
      ['Crash','faults2',d.kill.first_missing_big,d.kill.first_big_again,'Main worker killed','A different voice model takes over.',
        'The QNX supervisor restarted the main worker. It returned after '+ms(d.kill.elapsed_ms)+'. In between, the output process used '+count(d.kill)+' blocks.',
        'The yellow window covers the fallback. Listen for a change in texture while the words continue.'],
      ['Pause','faults2',d.pause.first_missing_big,d.pause.first_big_again,'Main worker paused','Alive, but unavailable.',
        'The main worker stopped for '+ms(d.hold_ms)+'. The trace shows '+count(d.pause)+' blocks before the main model returned.',
        'QNX resumed the same process. A brief warm-up rebuilt its streaming history.'],
      ['Burst','faults2',d.loud.first,d.loud.end_exclusive,'Main model gain raised 40 dB','A hundred times the amplitude.',
        'For one second the main worker multiplied its answer by 100. The output stage reduced gain by up to '+d.loud.max_gr_db.toFixed(2)+' dB. The highest submitted sample in the window was '+level(d.loud.peak_s16)+'.',
        'The digital ceiling cannot tell us how loud a pair of headphones will be. Keep playback low.'],
      ['Siren','warning2',w.first_active_period,w.first_active_period+95,'Every slider muted','Listen as the street opens up.',
        'A moving, synthesized siren starts one second into this street recording. The warning detector opened the stereo path within '+w.first_end_ms.toFixed(0)+' ms. The whole street came back with it.',
        'Orange shows the warning path. The highlight marks its first moments. A different siren or a noisy room can fool the detector.'],
      ['Stall','stall2',s.pause_after_publish,s.pause_after_publish+(s.recovered_after_periods??64),'Input driver paused for 30 ms','The clock catches up.',
        'The next handoff took '+ms(s.observed_interval_ms)+'. '+(s.recovered_after_periods===null?'The original timing did not recover.':'After '+s.recovered_after_periods+' periods, ten consecutive submissions were within 3 ms of the previous schedule.'),
        'The file contains the samples in sequence. Step through the highlighted periods to see the delay this WAV cannot reproduce.'],
      ['Baseline','graph2',null,null,'Conversation without injected faults','Start with the room.',
        'The café preset raises speech and reduces other sounds. The main model handled '+f(r.graph2.excerpt.steps.BIG||0)+' of '+f(r.graph2.excerpt.full_periods)+' periods fully inside the excerpt.',
        'Each model receives both channels. Switch mid-phrase to hear what the output process decided to keep.']
    ];
  }
  function tick(time,playing){
    if(!row)return;
    const i=Math.min(frames-1,Math.floor(time*rate)),seq=Math.floor((i+row.start)/96), r=row.result;
    set('play',playing?'Ⅱ Pause':'▶ Play');
    set('timestamp',time.toFixed(3)+' / 8.400 s');
    $('seek').value=i;
    $('needle').style.left=100*i/frames+'%';
    $('seek').setAttribute('aria-valuetext',time.toFixed(3)+' seconds, '+states[r.lane[seq]]);
    set('reading',states[r.lane[seq]]+' · '+ms(r.device_us[seq]/1000));
    set('number','Period '+f(seq+1)+' / 1,900');
    set('decision',states[r.lane[seq]]);
    set('peak',level(r.period_peak_s16[seq]));
    set('limit',(r.reduce_cdb[seq]/100).toFixed(2)+' dB');
    set('elapsed',ms(r.device_us[seq]/1000));
  }
  function draw(){
    if(!row)return;
    const scale=Math.min(2,devicePixelRatio||1);
    const plots=[...tracks.map(x=>x.querySelector('canvas')),$('lanes')];
    plots.forEach((canvas,index)=>{
      const rect=canvas.getBoundingClientRect();
      const w=canvas.width=Math.round(rect.width*scale),h=canvas.height=Math.round(rect.height*scale);
      const g=canvas.getContext('2d');
      if(index===2){
        for(let j=0;j<w;j++){
          const seq=Math.floor((frames*j/w+row.start)/96);
          g.fillStyle=palette[row.result.lane[seq]];
          g.fillRect(j,0,1,h);
        }
        return;
      }
      const sound=player.data[index];
      const step=Math.ceil(scale*2);
      g.fillStyle=route===index?'#baffde':'#93aab2';
      for(let j=0;j<w;j+=step){
        const end=Math.min(frames,Math.floor(frames*(j+step)/w))*2;
        let peak=0;
        for(let k=Math.floor(frames*j/w)*2;k<end;k++)peak=Math.max(peak,Math.abs(sound[k]));
        const height=Math.max(scale,Math.min(h-2,h*peak*1.85));
        g.fillRect(j,(h-height)/2,step*.72,height);
      }
    });
  }
  function chooseRoute(i){
    route=i;player.select(i);
    tracks.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
    $('wav').href=data.samples[row.keys[i]].path;
    $('wav').hidden=false;
    draw();
  }
  function choose(i){
    const [name,key,start,end,...info]=model[i];
    const first=key==='warning2'?'street':'room';
    row={result:data.runs[key],keys:[first,key],start:data.samples[key].start_frame};
    const begin=start===null?0:start*96-row.start;
    row.cue=Math.max(0,begin/rate-.64);
    const box=$('target');
    box.hidden=start===null;
    box.style.left=100*begin/frames+'%';box.style.width=100*(end-start)*96/frames+'%';
    $('events').querySelectorAll('button').forEach((button,j)=>button.setAttribute('aria-pressed',String(i===j)));
    set('test',name+' / Virtual device');
    ['caption','headline','explanation','context'].forEach((id,j)=>set(id,info[j]));
    player.set(row.keys.map(k=>pcm[k]),route);
    player.seek(row.cue);
    chooseRoute(route);
  }
  function table(entries){
    const runs=Object.values(entries);
    const changed=(r,k)=>r[k].changed_frames+r[k].outside_nonzero+r[k].discarded_nonzero;
    const sums=k=>runs.reduce((a,r)=>a+changed(r,k),0);
    set('in-pass',f(sums('input'))+' changed');
    set('out-pass',f(sums('output'))+' changed');
    const total=runs.reduce((n,r)=>n+r.device.capture,0);
    set('accuracy','Across '+runs.length+' trials, the driver handed back '+f(total)+' periods of stereo audio. The direct loopback also checked every sample from source to sink with all processing disabled.');
    for(const [key,label] of [['wire1','Loopback'],['graph1','1 block'],['graph2','2 blocks'],['graph4','4 blocks']]){
      const r=entries[key],tr=$('depths').insertRow();
      const turn=r.host_callback.source_to_same_position;
      const values=[label,ms(r.device_to_submit.p50_ms),ms(turn.p50_ms),ms(r.host_callback.write_intervals.max_ms)];
      for(const value of values)tr.insertCell().textContent=value;
    }
  }
  async function setup(){
    const res=await fetch('listen/device/index.json');
    if(!res.ok)throw Error('Missing device trace.');
    data=await res.json();
    if(data.rate!==rate||data.period!==96||Object.keys(data.runs).length!==7)throw Error('Unexpected device trace.');
    for(const key of exposed.slice(2)){
      for(const name of ['device_us','lane','period_peak_s16','reduce_cdb']){
        const values=data.runs[key][name];
        if(values.length!==1900||!values.every(Number.isFinite))throw Error('Incomplete period trace.');
      }
    }
    pcm=Object.fromEntries(await Promise.all(exposed.map(async key=>[key,await recording(data.samples[key],key)])));
    model=moments(data.runs);
    model.forEach(([name],i)=>{
      const b=document.createElement('button');b.textContent=name;b.id=named[i];
      b.onclick=()=>{
        if(location.protocol!=='file:')history.replaceState(null,'','#'+named[i]);
        choose(i);
      };
      $('events').append(b);
    });
    table(data.runs);
    const byHash=()=>choose(Math.max(0,named.indexOf(location.hash.slice(1))));
    byHash();
    window.addEventListener('hashchange',byHash);
    tracks.forEach((b,i)=>b.onclick=()=>chooseRoute(i));
    $('play').onclick=()=>player.playing?player.pause():player.play().catch(error);
    $('rewind').onclick=()=>player.seek(row.cue);
    $('seek').oninput=()=>player.seek(+$('seek').value/rate);
    for(const [name,dir] of [['prev',-1],['next',1]])$(name).onclick=()=>{
      player.pause();player.seek(player.time()+dir*.006);
    };
    $('volume').oninput=()=>{
      player.volume=+$('volume').value/100;player.select(route);set('amount',$('volume').value+'%');
    };
    document.querySelectorAll('main [disabled]').forEach(el=>el.disabled=false);
    $('panel').setAttribute('aria-busy','false');
    window.addEventListener('resize',()=>{cancelAnimationFrame(paint);paint=requestAnimationFrame(draw)});
  }
  window.addEventListener('pagehide',e=>e.persisted?player.pause():player.release());
  setup().catch(error);
})();
