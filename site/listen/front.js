'use strict';
(()=>{
  const $=id=>document.getElementById(id), all=s=>[...document.querySelectorAll(s)];
  const {expand,match,mix}=SpatialFilter;
  const names=[...$('place').options].map(o=>o.value);
  const descriptions=[
    'Play Room, then switch to Front mid-sentence. Target lets you check the voice across from you.',
    'The person you want is a little off center. Listen for consonants that come through or drop out.',
    'Four other readers and strong reflections. Use Target to learn the voice, then try Front.',
    'No one else is talking. Switch between Room and Front to check for distortion.',
    'The person you want is to the side. Listen to Target first. Front may bring up the wrong voice.',
    'Both voices come from straight ahead. Direction alone cannot tell them apart.'
  ];
  const buttons=all('[data-path]'), choices=all('[data-measure]');
  const player=new EarshotPlayer(tick,.48);
  player.addEventListener('play',()=>window.dispatchEvent(new Event('earshot-angle-play')));
  window.addEventListener('earshot-conversation-play',()=>player.pause());
  let study,module,chosen=0,metric=1,version=0,cancel,session=null,privateFile=false,download=null;
  let waveform=null,frame=0,task=null,clipId=0,decoder;
  function msg(text){$('message').textContent=text}
  function setPress(node,value){node.setAttribute('aria-pressed',String(value))}
  function sign(x){return Math.abs(x)<.005?'0.00 dB':(x>0?'+':'')+x.toFixed(2)+' dB'}
  function guide(text){$('guide').textContent=text}
  function clearURL(){
    if(download)URL.revokeObjectURL(download);
    download=null;
    $('save').removeAttribute('href');
    $('save').hidden=true;
  }
  function stopWorker(){
    if(task){task.terminate();task=null}
  }
  function discard(){
    ++version;
    cancel?.abort();stopWorker();
    clearURL();cancelAnimationFrame(frame);
    player.clear();
    if(privateFile&&session){
      for(const t of [...session.browser,session.input,session.output])t.fill(0);
    }
    session=null;
    $('private').value='';
    waveform=null;
    updatePlay(false);
    $('clock').textContent='—';
    $('sound').style.setProperty('--progress','0%');
    $('wave').getContext('2d').clearRect(0,0,$('wave').width,$('wave').height);
  }
  function busy(value){
    $('console').setAttribute('aria-busy',String(value));
    $('play').disabled=$('position').disabled=$('qnx').disabled=$('background').disabled=value||!session;
    $('retry').hidden=true;
    for(const b of buttons)b.disabled=value||!session;
  }
  function label(){
    const record=session?.fitted;
    $('badge').textContent=record?'QNX · Moderate':privateFile?'This tab':'Stereo filter';
    $('heading').textContent=privateFile?'Your recording':'Room '+study.rooms[chosen].seed;
    $('provenance').textContent=record?'Recorded QNX output · Matched playback levels · Original WAVs available':
      privateFile?'Browser only · No fitting or warning monitor · Start quietly':
      'Simulated room · Matched playback levels · Start quietly';
    ['Room',record?'QNX speech':'Front','Target'].forEach((name,i)=>{
      buttons[i].textContent=record?['QNX speech','QNX forward',''][i]:name;
      buttons[i].hidden=i===2&&(privateFile||record);
    });
    $('qnx').hidden=privateFile;
    $('qnx').textContent=record?'← Back to stereo filter':'Compare fitted QNX returns ↗';
    setPress($('qnx'),!!record);
    $('swap').hidden=!privateFile&&!study.rooms[chosen].files.speech;
    $('bed').hidden=!privateFile;
    $('erase').hidden=!privateFile;
    $('picker').hidden=privateFile;
    $('choose').textContent=privateFile?'Pick another recording':'Try your own stereo file ↗';
    if(privateFile)guide('Switch between your recording and the voice in front. Adjust the amount of the original room you hear.');
    else if(record)guide('Both clips passed through the same QNX mix. Switch from the standard speech model to the forward estimate.');
    else guide(descriptions[chosen%6]);
  }

  function directions(row){
    const svg=$('voices');
    svg.replaceChildren();
    $('plan').setAttribute('aria-label',!row?'Forward direction only. Source locations unavailable.':
      'Target '+bearing(row.angles[0])+'. Other voices '+(row.angles.slice(1).map(bearing).join(', ')||'none')+'.');
    $('bearing').textContent=row?bearing(row.angles[0]):'Unknown positions';
    for(const k of all('#key .wanted,#key .other'))k.hidden=!row||k.className==='other'&&row.angles.length===1;
    if(!row)return;
    const draw=(name,attrs,parent=svg)=>{
      const n=document.createElementNS('http://www.w3.org/2000/svg',name);
      for(const [key,v] of Object.entries(attrs))n.setAttribute(key,v);
      parent.append(n);
      return n;
    };
    const used=[];
    row.angles.forEach((angle,i)=>{
      const theta=-angle*Math.PI/180,talker=!i,color=talker?'#baffde':'#ffad78';
      let r=148;
      // The radius separates overlapping marks. Only the angle encodes position.
      while(used.some(([a,d])=>Math.abs(theta-a)*r<42&&Math.abs(r-d)<38)&&r>76)r-=44;
      used.push([theta,r]);
      const x=223+Math.sin(theta)*r,y=174-Math.cos(theta)*r;
      draw('line',{x1:223,y1:174,x2:x,y2:y,stroke:color,opacity:.48,'stroke-width':1.5,'stroke-dasharray':talker?'0':'3 5'});
      const group=draw('g',{transform:'translate('+x+' '+y+')','data-talker':talker?'wanted':'other'});
      draw('circle',{r:21,fill:color,opacity:.12},group);
      draw('circle',{r:15,fill:color},group);
      draw('path',{fill:'#132834',d:'M-3.7 -4a3.7 3.7 0 1 0 7.4 0a3.7 3.7 0 1 0 -7.4 0 M-7 7a7 6 0 0 1 14 0Z'},group);
    });
  }
  function bearing(x){return Math.abs(x)<.5?'Straight ahead':Math.round(Math.abs(x))+'° '+(x>0?'left':'right')}
  function updatePlay(playing){
    const key=playing?'Pause':'Play';
    if($('play').title!==key){
      $('play').title=key;
      $('play').setAttribute('aria-label',key);
      $('play').querySelector('path').setAttribute('d',playing?'M6 4H10V20H6Z M14 4H18V20H14Z':'M6 3 21 12 6 21Z');
    }
  }
  function draw(){
    const el=$('wave'),ctx=el.getContext('2d'),dpr=Math.min(devicePixelRatio||1,2);
    const width=Math.max(1,Math.floor(el.clientWidth*dpr)),height=Math.floor(el.clientHeight*dpr);
    if(el.width!==width||el.height!==height){el.width=width;el.height=height}
    ctx.clearRect(0,0,width,height);
    if(!player.data||!waveform)return;
    const at=player.time()/player.duration;
    for(let i=0;i<waveform.length;i++){
      ctx.fillStyle=i/waveform.length<=at?'#baffde':'#6b8590';
      const col=width/waveform.length;
      const size=Math.max(2,Math.round(waveform[i]*height));
      ctx.fillRect(Math.floor(i*col),(height-size)/2,Math.max(1,Math.round(col*.63)),size);
    }
  }
  function waves(){
    const data=player.data[player.channel],bars=new Float32Array(126);
    let peak=1e-6;
    for(let i=0;i<data.length;i++){
      const j=Math.floor(i*bars.length/data.length);
      bars[j]=Math.max(bars[j],Math.abs(data[i]));peak=Math.max(peak,bars[j]);
    }
    waveform=bars.map(x=>.95*Math.sqrt(x/peak));
    draw();
  }
  function tick(time,playing){
    const value=time/Math.max(.001,player.duration);
    $('clock').textContent=time.toFixed(1)+' / '+Math.round(player.duration*10)/10+' s';
    $('position').value=Math.round(value*1000);
    $('position').setAttribute('aria-valuetext',time.toFixed(1)+' seconds');
    $('sound').style.setProperty('--progress',100*value+'%');
    updatePlay(playing);
    draw();
  }
  function feedback(){
    if(!session)return;
    clearURL();
    const i=player.channel;
    if(session.fitted){
      const mode=i?'forward':'speech';
      const {backup,holds,warnings}=session.row.decisions[mode];
      const score=study.hearing.pairs.find(p=>Number(p.scene)===session.row.seed)[mode];
      msg('HASPI '+score.toFixed(3)+' · '+backup+' of 1,000 blocks on backup or raw audio · '+holds+' held ticks · '+warnings+' warning blocks');
      $('save').href=session.row.files[mode].path;
      $('save').download=session.row.seed+'-'+mode+'.wav';
      $('save').textContent='Original WAV ↓';
      $('save').hidden=false;
    }else if(privateFile){
      msg(i?'Direction only. A side voice can drop out.':'Your input. Nothing was uploaded.');
      $('save').href=download=EarshotAudio.wav(session.browser[1],true);
      $('save').download='earshot-forward.wav';
      $('save').textContent='Save the Front mix ↓';
      $('save').hidden=false;
    }else {
      msg(['Start quietly. Switch to Front as the sentence plays.',
           'Browser estimate from the two microphones. No voice sample.',
           'Only the desired voice in the room. The filter never receives this track.'][i]);
    }
  }
  function select(i){
    if(!session||!player.data||i>=player.data.length)return;
    player.select(i);
    buttons.forEach((b,j)=>setPress(b,i===j));
    $('cone').style.opacity=i===1?'1':'.34';
    waves();feedback();
  }
  async function loaded(file,signal){
    const res=await fetch(file.path,{credentials:'omit',signal,mode:'same-origin'});
    if(!res.ok)throw Error('The recording did not load. Check your connection.');
    const data=await res.arrayBuffer();
    if(globalThis.crypto?.subtle){
      const digest=await crypto.subtle.digest('SHA-256',data);
      if([...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('')!==file.sha256)
        throw Error('A file differs from the recorded study.');
    }
    return data;
  }
  async function decoded(file,n,gain,signal){
    const bytes=await loaded(file,signal);
    decoder??=new OfflineAudioContext(2,1,16000);
    const audio=await decoder.decodeAudioData(bytes);
    if(audio.numberOfChannels!==n||audio.length!==96000||audio.sampleRate!==16000)
      throw Error('The recording has the wrong format.');
    const data=new Float32Array(audio.length*n);
    for(let c=0;c<n;c++){
      const x=audio.getChannelData(c);
      for(let i=0;i<x.length;i++)data[i*n+c]=x[i]/gain;
    }
    return data;
  }
  function compute(room,signal){
    return new Promise((resolve,reject)=>{
      const worker=task=new Worker('listen/front-worker.js');
      const abort=()=>{worker.terminate();reject(new DOMException('Cancelled','AbortError'))};
      signal.addEventListener('abort',abort,{once:true});
      const finish=()=>{
        signal.removeEventListener('abort',abort);
        worker.terminate();
        if(task===worker)task=null;
      };
      worker.onerror=e=>{e.preventDefault();finish();reject(Error('WebAssembly audio is unavailable. Try a recent browser.'))};
      worker.onmessage=({data})=>{finish();data.error?reject(Error(data.error)):resolve(data.voice)};
      const copy=room.slice();
      worker.postMessage({module,room:copy},[copy.buffer]);
    });
  }
  async function load(i,file){
    discard();
    const stamp=version,signal=(cancel=new AbortController()).signal;
    busy(true);
    chosen=i;
    privateFile=!!file;
    const row=privateFile?null:study.rooms[i];
    $('place').value=study.rooms[i].kind;
    $('take').textContent=String(Math.floor(i/6)+1).padStart(2,'0')+' / 30';
    $('background').value=0;
    document.querySelector('#bed output').textContent='0%';
    for(const b of all('.cells button')){b.setAttribute('aria-current',String(!!row&&Number(b.dataset.id)===i))}
    for(const b of all('.listening-case'))b.setAttribute('aria-current',String(!!row&&Number(b.dataset.seed)===row.seed));
    label();directions(row);
    msg(privateFile?'Reading your stereo file in this tab…':'Loading room and target…');
    try{
      const [room,target]=privateFile?[await EarshotAudio.decode(file,30),null]:await Promise.all([
        decoded(row.files.room,2,row.gain,signal),decoded(row.files.target,1,row.gain,signal)]);
      if(stamp!==version)return;
      msg('Separating the voice in front…');
      const voice=await compute(room,signal);
      if(stamp!==version)return;
      const n=voice.length-64;
      const input=room.slice(0,n*2),output=expand(voice,n,64);
      const browser=match(target?[input,output,expand(target,n)]:[input,output]);
      session={row,input,output,browser,fitted:false};
      player.set(browser);select(0);busy(false);
      if(row)history.replaceState(null,'','?room='+row.seed+location.hash);
    }catch(e){
      if(stamp!==version)return;
      busy(false);
      msg(e.message||'Cannot prepare audio.');
      $('retry').hidden=privateFile;
      $('swap').hidden=true;
    }
  }
  async function compare(){
    const s=session,stamp=version;
    if(!s||!s.row?.files.speech)return;
    const offset=player.time(),active=player.channel===1?1:0;
    player.pause();busy(true);msg('Loading recorded QNX returns…');
    try{
      if(!s.returns){
        const data=await Promise.all(['speech','forward'].map(k=>EarshotAudio.evidence(s.row.files[k],1000)));
        if(stamp!==version)return;
        s.returns=match(data.map(x=>x.subarray(174*2)));
      }
      s.fitted=!s.fitted;
      label();player.set(s.fitted?s.returns:s.browser,active);
      player.seek(offset>=player.duration?0:offset);select(active);busy(false);
    }catch(e){
      if(stamp!==version)return;
      busy(false);msg('Could not verify the QNX returns. Try the comparison again.');
    }
  }
  $('qnx').onclick=compare;
  $('choose').onclick=()=>$('private').click();
  $('private').onchange=()=>{
    const file=$('private').files[0];
    if(file&&study&&module)load(chosen,file);
  };
  $('erase').onclick=()=>{load(chosen);$('choose').focus({preventScroll:true})};
  $('background').oninput=()=>{
    const amount=+$('background').value;
    document.querySelector('#bed output').textContent=amount+'%';
    cancelAnimationFrame(frame);
    frame=requestAnimationFrame(()=>{
      if(!privateFile||!session)return;
      session.browser=match([session.input,mix(session.input,session.output,amount/100)]);
      player.replace(session.browser);select(1);
    });
  };
  $('play').onclick=async()=>{
    if(player.playing){player.pause();return}
    try{await player.play()}catch{msg('Your browser stopped playback. Press Play to retry.')}
  };
  $('position').oninput=()=>player.seek(+$('position').value/1000*player.duration);
  buttons.forEach((b,i)=>b.onclick=()=>select(i));
  $('place').onchange=()=>load(names.indexOf($('place').value));
  $('back').onclick=()=>load((chosen+174)%180);
  $('next').onclick=()=>load((chosen+6)%180);
  $('retry').onclick=()=>module?load(chosen):start();

  function drawMatrix(){
    const labels=[...$('place').options].map(o=>o.textContent);
    const name=metric?'SI-SNR':'SNR';
    choices.forEach(b=>setPress(b,+b.dataset.measure===metric));
    const matrix=$('matrix');
    matrix.replaceChildren();
    for(const [g,key] of names.entries()){
      const row=document.createElement('div'),cells=document.createElement('div');
      const title=document.createElement('b'),avg=document.createElement('strong');
      title.textContent=labels[g];
      avg.textContent=sign(study.groups[key].mean[metric]);
      avg.setAttribute('aria-label','Mean '+avg.textContent);
      row.className='matrix-row';cells.className='cells';
      row.append(title,cells,avg);matrix.append(row);
      for(let t=0;t<30;t++){
        const i=g+6*t,r=study.rooms[i],delta=r.after[metric]-r.before[metric];
        const b=document.createElement('button');
        b.dataset.id=i;
        b.title=labels[g]+', room '+(t+1)+' · '+name+' '+sign(delta);
        b.setAttribute('aria-label',b.title);
        b.setAttribute('aria-current',String(!privateFile&&chosen===i));
        b.style.background='color-mix(in srgb, '+(delta<0?'#c65523':'#00785c')+' '+Math.min(100,Math.abs(delta)/12*100)+'%,#e3e5d9)';
        b.tabIndex=t===Math.floor(chosen/6)?0:-1;
        b.onclick=()=>{
          load(i);
          $('place').focus({preventScroll:true});
          $('audition').scrollIntoView({block:'start'});
        };
        b.onkeydown=e=>{
          const cols=getComputedStyle(cells).gridTemplateColumns.split(' ').length;
          const offset={ArrowRight:1,ArrowLeft:-1,ArrowUp:-cols,ArrowDown:cols,Home:-t,End:29-t}[e.key];
          if(offset===undefined)return;
          e.preventDefault();
          const next=cells.children[t+offset];
          if(next){b.tabIndex=-1;next.tabIndex=0;next.focus()}
        };
        cells.append(b);
      }
    }
    $('figure').textContent=(metric?'SI-SNR allows for a change in overall level.':'SNR includes overall level changes.')+
      ' Both compare with the target in the simulated room. Each row ends with the mean change from the two-microphone average. Color saturates at ±12 dB.';
  }
  for(const b of choices)b.onclick=()=>{if(study){metric=+b.dataset.measure;drawMatrix()}};
  function listening(){
    const {challenge,pairs,demo}=study.hearing;
    const diff=challenge.forward_minus.speech,mean=challenge.mean;
    const value=x=>x.toFixed(3), signed=x=>(x>0?'+':'')+value(x);
    const add=(parent,tag,text)=>{
      const node=document.createElement(tag);
      node.textContent=text||'';
      parent.append(node);
      return node;
    };
    $('listening-finding').textContent='Forward scored higher in '+diff.higher+' of '+challenge.n+
      ' rooms. The mean was '+value(mean.unaided)+' for the original room, '+value(mean.speech)+
      ' with speech focus and '+value(mean.forward)+' with Forward.';
    const chart=$('listening-chart');
    chart.replaceChildren();
    for(let g=0;g<3;g++){
      const group=add(chart,'div'),label=$('place').options[g].textContent;
      add(group,'h3',label);
      const axis=add(group,'div');
      axis.className='axis';
      for(const marker of ['0','0.5','1'])add(axis,'span',marker);
      for(let j=0;j<6;j++){
        const i=g+6*j,row=study.rooms[i],p=pairs[3*j+g],delta=p.forward-p.speech;
        if(+p.scene!==row.seed||!row.files.speech||!row.files.forward)throw Error('Missing listening comparison');
        const b=add(group,'button');
        b.className='listening-case'+(delta<0?' lower':'');
        b.dataset.seed=row.seed;
        b.title=label+', room '+(j+1)+'. Speech '+value(p.speech)+', Forward '+value(p.forward)+'. Listen to both.';
        b.setAttribute('aria-label',b.title);
        add(b,'span',String(j+1).padStart(2,'0'));
        const scale=add(b,'span');
        scale.className='comparison-scale';
        scale.style.setProperty('--a',p.speech*100+'%');
        scale.style.setProperty('--b',p.forward*100+'%');
        add(scale,'i');
        add(b,'b',signed(delta));
        b.onclick=async()=>{
          $('audition').scrollIntoView({block:'start'});
          $('place').focus({preventScroll:true});
          const pending=load(i),stamp=version;
          await pending;
          if(version!==stamp||session?.row!==row)return;
          await compare();
          if(version===stamp&&session?.fitted)$('play').focus({preventScroll:true});
        };
      }
    }
    $('listening-interval').textContent='Each row shows Forward minus speech focus. Mean '+signed(diff.change)+
      ', paired bootstrap 95% interval '+diff.interval.map(signed).join(' to ')+
      '. We used the first six rooms per group, chosen before scoring. Sentences can repeat. No human listeners took part.';
    const original=$('demo-change');
    original.replaceChildren();
    for(const [key,name] of [['mild','Mild'],['moderate','Moderate'],['sloping_hf','High-frequency loss']]){
      const group=demo[key],shift=group.forward_minus.speech;
      const line=add(original,'p');
      add(line,'b',name);
      add(line,'span',signed(shift.change)+' mean change');
      add(line,'span',shift.higher+' higher · '+shift.lower+' lower');
    }
    $('listening').hidden=false;
  }
  async function start(){
    const id=++clipId;
    try{
      busy(true);
      const res=await fetch('listen/front-data.json',{credentials:'omit'});
      if(!res.ok)throw Error('Recording index unavailable.');
      const data=await res.json();
      if(data.rooms.length!==180||data.rooms.some((r,i)=>r.seed!==771043+i||r.kind!==names[i%6]))
        throw Error('Recording index incomplete.');
      const compiled=await WebAssembly.compile(await loaded(data.engine));
      if(id!==clipId)return;
      study=data;module=compiled;
      const requested=Number(new URLSearchParams(location.search).get('room'))-771043;
      chosen=Number.isInteger(requested)&&requested>=0&&requested<180?requested:0;
      drawMatrix();listening();
      for(const k of ['choose','place','back','next','private'])$(k).disabled=false;
      const groups=data.groups;
      const better=names.slice(0,3).reduce((s,k)=>s+groups[k].better[1],0);
      const change=names.slice(0,3).reduce((s,k)=>s+groups[k].mean[1],0)/3;
      $('success').textContent='With a voice near the center and other talkers to the sides, SI-SNR improved in '+better+' of 90 rooms. The mean change was '+sign(change)+'.';
      $('limit').textContent='When the desired speaker was off to the side, SI-SNR fell in '+groups.off_axis.worse[1]+' of 30 rooms. The mean change was '+sign(groups.off_axis.mean[1])+'.';
      const t=data.timing;
      $('timing').textContent='QNX processed 180,000 calls on an Apple Silicon virtual machine. The median was '+t.p50_ms.toFixed(2)+' ms, the 99th percentile '+t.p99_ms.toFixed(2)+' ms. '+t.over_6ms+' calls exceeded 6 ms. The slowest took '+t.max_ms.toFixed(2)+' ms. Transfer and playback time are separate.';
      await load(chosen);
      if(location.hash==='#listening'&&scrollY===0)$('listening').scrollIntoView({block:'start'});
    }catch{
      if(id!==clipId)return;
      busy(false);$('retry').hidden=false;
      msg('Cannot load the filter. Check your connection or use a browser with WebAssembly SIMD.');
    }
  }
  new ResizeObserver(draw).observe($('sound'));
  window.addEventListener('pagehide',()=>{
    ++clipId;discard();
    privateFile=false;decoder=null;
  });
  window.addEventListener('pageshow',e=>{if(e.persisted)start()});
  start();
})();
