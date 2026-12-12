'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const {decode,evidence,rate}=EarshotAudio;
  const buttons=[...document.querySelectorAll('[data-route]')];
  const player=new EarshotPlayer(tick,.49);
  const personal=document.body.dataset.local==='1';
  const originalIntro=$('intro').textContent;
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const unavailable='This recording has no verified match. Try the original mix.';
  const sec=t=>t.toFixed(1)+' s';
  let archive,current,keys=[],ticket=0,request,showing='',choice='room',example=0;
  function position(id,angle){
    const theta=-Math.PI*angle/180;
    const x=224+Math.sin(theta)*148,y=188-Math.cos(theta)*148;
    $(id).setAttribute('transform','translate('+x+' '+y+')');
    return [x,y];
  }
  function draw(after){
    if(!current)return;
    const {local,absent,rotation,angles}=current;
    const view=[local,after,choice].join('/');
    if(view===showing)return;
    showing=view;
    $('stage').textContent=after?(local?'After the turn':'Facing B'):(local?'Voice sample':'Facing A');
    $('degrees').textContent=local?'Your recording':(Math.round(Math.abs(rotation))+'° '+(rotation>0?'left':'right'));
    $('private-caption').setAttribute('visibility',local?'visible':'hidden');
    $('speakers').setAttribute('visibility',local?'hidden':'visible');
    $('heading').style.transform='rotate('+(after&&!local?-rotation:0)+'deg)';
    if(local){
      $('map').setAttribute('aria-label','Your recording. Locations unknown.');
      return;
    }
    const [x,y]=position('first',angles[0]);
    position('second',angles[1]);
    const left=after&&absent;
    $('first').querySelector('text').textContent=left?'C':'A';
    $('first').style.color=left?'#dedfe3':'#baffde';
    $('map').setAttribute('aria-label',left?'A has left. C is now in A’s place. Facing B.':
      after?'Facing B. A is now to the side.':'Facing A. B is to the side.');
    $('trail').setAttribute('d','M'+x+' '+(y+29)+' Q'+(x-35)+' 126 204 178');
    $('trail').style.opacity=!left&&(choice==='follow'||choice==='target')?'1':'0';
  }
  function tick(time,running){
    if(!current)return;
    $('play').textContent=running?'Pause':'Play';
    $('play').classList.toggle('playing',running);
    $('elapsed').textContent=sec(time);
    $('time').value=String(time);
    $('time').setAttribute('aria-valuetext',sec(time)+' of '+sec(player.duration));
    $('fill').style.transform='scaleX('+time/player.duration+')';
    draw(time>=current.first/rate);
  }
  function select(key){
    if(!keys.includes(key))return;
    choice=key;
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.route===key));
    player.select(keys.indexOf(key));
    $('source').textContent=key==='room'?'Original':key==='target'?'Reference':'QNX return';
    $('readout').textContent={
      room:current.local?'Your original stereo clip. Compare it with Follow.':
          'The original stereo recording. Listen for A before and after the turn.',
      ahead:'The voice in front changes when you turn. Listen for B getting louder.',
      follow:current.local?'One match from your recording. Check it by ear. This can pick the wrong person.':
          current.absent?'A has left. This is a false match. A different person is speaking.':
          current.helped?'The voice sample came from the noisy opening. Compare with A alone.':
          'Earshot picked a voice, but this estimate missed the improvement threshold.',
      target:current.absent?'A leaves at the turn. The isolated reference stops there.':
          'Only reader A. This isolated track was kept out of the matching process.'
    }[key];
    draw(player.time()>=current.first/rate);
  }
  function busy(value){
    $('console').setAttribute('aria-busy',String(value));
    for(const id of ['play','again','time','jump'])$(id).disabled=value;
    for(const b of buttons)b.disabled=value||!keys.includes(b.dataset.route);
  }
  function clear(){
    ++ticket;
    request?.abort();request=null;
    player.clear();
    current=null;keys=[];showing='';
    busy(true);
    $('play').textContent='Play';$('play').classList.remove('playing');
    $('fill').style.transform='scaleX(0)';
    return ticket;
  }
  function show(record,signals){
    current=record;
    keys=Object.keys(signals);
    const n=signals.room.length/2-174;
    if(n<record.first||signals.room.length!==record.blocks*192)throw Error('Incomplete recording.');
    const data=keys.map(key=>{
      const raw=signals[key];
      if(raw.length!==signals.room.length)throw Error('Mismatched recordings.');
      const start=(key==='follow'||key==='ahead')?174*2:0;
      return raw.subarray(start,start+n*2);
    });
    for(const b of buttons){
      b.hidden=record.local&&!keys.includes(b.dataset.route);
      b.title=b.dataset.route==='follow'&&!keys.includes('follow')?unavailable:'';
      if(b.dataset.route==='follow')b.textContent=record.local?'Follow':'Follow A';
    }
    $('intro').textContent=record.local?'First hear your stereo clip, then switch to the voice Earshot picked.':originalIntro;
    $('examples').hidden=!!record.local;
    $('detail').textContent=record.description;
    $('hint').textContent=record.local?'Start quietly. Clear the clip below to return to the examples.':
      !signals.follow?'No confident match. Follow A is unavailable. Compare the other recordings.':
      'Start quietly. Switch versions without losing your place.';
    $('time').max=String(n/rate);
    $('duration').textContent=sec(n/rate);
    $('break').parentElement.style.setProperty('--at',100*record.first/n+'%');
    player.set(SpatialFilter.match(data));
    select('room');busy(false);
  }
  async function load(i){
    const op=clear();
    $('readout').textContent='Checking the recordings…';
    const row=archive.clips[i];
    example=i;$('which').value=String(i);
    try{
      const signals=await Promise.all(Object.entries(row.files).map(async ([k,v])=>[k,await evidence(v,row.blocks)]));
      if(op===ticket)show(row,Object.fromEntries(signals));
    }catch(e){
      if(op!==ticket)return;
      $('readout').textContent=e.message+' Choose another recording or reload.';
    }
  }
  $('which').onchange=()=>load(Number($('which').value));
  $('play').onclick=async()=>{
    if(player.playing)return player.pause();
    try{await player.play()}
    catch{$('readout').textContent='Allow audio playback and press Play again.'}
  };
  $('time').oninput=e=>player.seek(+e.target.value);
  $('again').onclick=()=>player.seek(0);
  $('jump').onclick=()=>player.seek(current.first/rate);
  for(const b of buttons)b.onclick=()=>select(b.dataset.route);

  function scorecard(summary){
    const rows=$('outcome-rows');
    for(const [k,name] of [['room','Noisy sample'],['forward','Forward sample'],['follow','Follow A']]){
      const r=summary[k];
      const tr=document.createElement('tr');
      for(const [i,v] of [name,r.helped,r.selected-r.helped,r.n-r.selected,r.false_match].entries()){
        const td=document.createElement(i?'td':'th');td.textContent=String(v);
        if(!i)td.scope='row';
        tr.append(td);
      }
      rows.append(tr);
    }
    const r=summary.follow;
    $('outcomes').textContent='Each method faced the same '+r.n+' conversations twice, once with A present and once without. Follow A improved '+r.helped+' of the '+r.n+' with A and made '+r.false_match+' false '+(r.false_match===1?'match':'matches')+' after A left.';
  }

  function localReady(){
    $('personal').hidden=$('open-local').hidden=false;
    const status=$('private-status'),file=$('file'),when=$('when');
    file.onchange=()=>{
      $('run').disabled=!file.files.length;
      status.textContent=file.files.length?'Ready. Nothing has been sent.':'';
      $('erase').hidden=!file.files.length&&!current?.local;
    };
    $('erase').onclick=()=>{
      clear();
      file.value='';file.disabled=when.disabled=false;$('run').disabled=true;
      $('erase').hidden=true;status.textContent='Recording cleared from the player.';
      $('examples').hidden=false;
      $('intro').textContent=originalIntro;
      if(archive)load(example);
    };
    $('run').onclick=async()=>{
      const f=file.files[0];if(!f)return;
      const op=clear(),first=Number(when.value)*rate;
      const controller=request=new AbortController();
      file.disabled=when.disabled=$('run').disabled=true;
      $('erase').hidden=false;
      status.textContent='Checking both stereo channels…';
      $('readout').textContent='Preparing your recording…';
      try{
        const x=await decode(f,Number(when.value)+12+.01,true,Number(when.value)+1.5);
        if(op!==ticket)return;
        const after=Math.floor(Math.min(rate*12,x.length/2-first)/96)*96;
        if(after<1.5*rate)throw Error('Include another 1.5 seconds after the turn.');
        SpatialFilter.stereo(x.subarray(0,Math.floor(first/96)*192));
        SpatialFilter.stereo(x.subarray(first*2,(first+after)*2));
        const body=new ArrayBuffer(4+(first+after)*8);
        new DataView(body).setUint32(0,first,true);
        new Float32Array(body,4).set(x.subarray(0,(first+after)*2));
        status.textContent='Looking for the voice after the turn. QNX plays the clip through its mixer once a match is found.';
        const response=await fetch('/follow',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body,signal:controller.signal});
        if(!response.ok)throw Error(({400:'Choose a different stereo recording.',409:'QNX is already processing audio. Try again shortly.',422:'No confident match. Try a clearer opening or adjust the turn time.'})[response.status]||'No complete QNX output. Check the local guest and voice models.');
        const returned=new Float32Array(await response.arrayBuffer());
        if(op!==ticket)return;
        const blocks=Math.ceil((first+after)/96);
        if(returned.length!==blocks*192||Number(response.headers.get('X-Blocks'))!==blocks||
          !returned.every(v=>Number.isFinite(v)&&Math.abs(v)<.502))throw Error('Incomplete guest return.');
        const room=new Float32Array(returned.length);
        room.set(new Float32Array(body,4));
        show({first,blocks,local:true,description:'You marked the turn at '+sec(first/rate)+'. The diagram does not estimate your head position.'},
             {room,follow:returned});
        status.textContent=blocks.toLocaleString('en-US')+' QNX blocks returned in order. The two versions are ready.';
        file.value='';
        $('listen').scrollIntoView({behavior:motion.matches?'instant':'smooth'});
      }catch(e){
        if(op!==ticket)return;
        status.textContent=e.message;
        if(archive)load(example);
      }finally{
        if(request===controller||!request){
          request=null;file.disabled=when.disabled=false;$('run').disabled=!file.files.length;
        }
      }
    };
  }
  if(personal)localReady();
  window.addEventListener('pagehide',()=>{
    clear();$('file').value='';
  });
  window.addEventListener('pageshow',e=>{
    if(e.persisted&&archive){
      $('file').value='';$('file').disabled=$('when').disabled=false;
      $('erase').hidden=true;$('run').disabled=true;$('private-status').textContent='';
      load(example);
    }
  });
  (async()=>{
    const response=await fetch('listen/turn-data.json');
    if(!response.ok)throw Error('Missing trial index.');
    archive=await response.json();
    scorecard(archive.summary);
    $('which').replaceChildren(...archive.clips.map((row,i)=>new Option(row.title,String(i))));
    $('which').disabled=false;
    if(!ticket)await load(0);
  })().catch(e=>{$('readout').textContent=e.message+' Check the listening recordings.'});
})();
