/* Matched playback only. Every mix, except Room and Target, came from QNX.
   Keep the numerical comparisons separate from the playback gains. */
'use strict';
(()=>{
  const $=id=>document.getElementById('conversation-'+id);
  const types=[...$('mode').children],names=types.map(b=>b.dataset.take);
  const label={cafe:'Café',street:'Street',kitchen:'Kitchen',park:'Park',home_alone:'Home',talk_with_friend:'Friend'};
  const descriptions={
    target:'Just the voice you want to hear. This separate reference never goes to either model.',
    room:'The full stereo room, before any QNX processing.',
    fit:'The guest applies the hearing profile and limiter with both model workers paused. Alerts can still bring the room back.',
    speech:'Speech from any direction. Listen for the other people as well.',
    front:'Sounds from straight ahead. This can keep dishes and voices together.',
    combined:'The forward estimate goes through the speech model. A voice to the side may disappear.'
  };
  const open=document.getElementById('scene-scores');
  const scoreRoot=document.getElementById('room-scores');
  const button=$('play'),seek=$('seek'),menu=$('scene'),status=$('status');
  const fmt=x=>x.toFixed(3), signed=x=>(x>=0?'+':'−')+fmt(Math.abs(x));
  let study,clip,choice=0,offset=0,pending=false,version=0,controller,decoder,timing;
  const flags=['Mix','Siren','Three beeps','Four beeps','Horn','Tone','No monitor result'];
  const strip=$('strip'),reading=$('readout');
  let spans,opened='',lastValue='';
  function cursor(t){
    const frame=Math.min(95825,Math.max(0,Math.floor(16000*t)));
    strip.style.setProperty('--here',100*frame/95826+'%');
    if(!spans)return;
    const state=spans.find(([end])=>end>frame)?.[1];
    const next=(state?flags[state]+' · room restored':'Selected mix')+opened;
    if(next!==lastValue)reading.textContent=lastValue=next;
  }
  function drawRoute(key){
    const reference=['room','target'].includes(key);
    spans=reference?null:timing?.[key];
    lastValue='';
    strip.replaceChildren();
    if(!spans){
      reading.textContent=reference?'Original recording · no guest decisions':'Guest timeline unavailable';
    }else{
      let start=0,total=0;
      for(const [end,state] of spans){
        if(state){
          const chunk=document.createElement('i');
          chunk.style.left=100*start/study.frames+'%';
          chunk.style.width=100*(end-start)/study.frames+'%';
          strip.append(chunk);total+=end-start;
        }
        start=end;
      }
      opened=total?' · '+(total/16000).toFixed(2)+' s in orange':' · no override';
    }
    cursor(Number(seek.value)*study.frames/16000000);
  }
  const player=new EarshotPlayer((t,running)=>{
    if(!pending)button.textContent=running?'Ⅱ Pause':t>0?'▶ Resume':'▶ Play';
    seek.value=1000*t/(player.duration||6);
    seek.setAttribute('aria-valuetext',t.toFixed(1)+' seconds');
    $('time').textContent=t.toFixed(1)+' s';
    cursor(t);
  },.45);

  function node(tag,text,cls){
    const n=document.createElement(tag);
    n.textContent=text;
    if(cls)n.className=cls;
    return n;
  }
  function select(i){
    choice=i;
    const key=names[i];
    player.select(i);
    types.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
    $('file').textContent=types[i].textContent+' FLAC ↓';
    $('file').href=clip.files[key].path;
    $('guide').textContent=descriptions[key];
    drawRoute(key);
  }
  function clear(){
    ++version;
    controller?.abort();
    pending=false;
    player.pause();
    button.textContent=player.time()>0?'▶ Resume':'▶ Play';
    status.textContent='';
  }
  function change(){
    clear();player.clear();
    offset=0;seek.value=0;$('time').textContent='0.0 s';
    seek.setAttribute('aria-valuetext','0.0 seconds');
    clip=study.clips[+menu.value];
    timing=study.timings?.[clip.id];
    select(0);button.textContent='▶ Play';
    open.open=false;
    scoreRoot.replaceChildren();
    names.forEach((name,i)=>{
      if(name==='target')return;
      const row=node('div','','row');
      row.append(node('span',types[i].textContent),node('b',fmt(clip.scores[name])));
      scoreRoot.append(row);
    });
    scoreRoot.append(node('p','HASPI for the moderate profile, before level matching.'));
  }
  async function decode(file,signal){
    const bytes=await EarshotAudio.recording(file,signal);
    decoder??=new OfflineAudioContext(2,1,16000);
    const track=await decoder.decodeAudioData(bytes);
    if(track.sampleRate!==16000||track.length!==study.frames||track.numberOfChannels!==2)
      throw Error('Unexpected audio format.');
    const a=track.getChannelData(0),b=track.getChannelData(1);
    const pcm=new Float32Array(track.length*2);
    let power=0;
    for(let i=0;i<track.length;i++){
      pcm[2*i]=a[i];pcm[2*i+1]=b[i];
      if(!(Math.max(Math.abs(a[i]),Math.abs(b[i]))<.491))throw Error('Unexpected level.');
      power+=a[i]**2+b[i]**2;
    }
    if(Math.abs(Math.sqrt(power/pcm.length)-clip.rms)>1e-6)throw Error('Unmatched levels.');
    return pcm;
  }
  async function play(){
    const token=++version;
    pending=true;
    button.textContent='Cancel';
    status.textContent=player.data?'':'Checking the six recordings…';
    window.dispatchEvent(new Event('earshot-conversation-play'));
    try{
      controller=new AbortController();
      const load=player.data?null:Promise.all(names.map(key=>decode(clip.files[key],controller.signal)));
      const [,tracks]=await Promise.all([player.activate(),load]);
      if(token!==version)return;
      if(tracks){player.set(tracks,choice);player.seek(player.duration*offset)}
      pending=false;status.textContent='';
      await player.play();
    }catch(e){
      if(token!==version)return;
      clear();status.textContent='Playback stopped. Use the FLAC link or press Play to retry.';
    }
  }
  player.addEventListener('ended',()=>{
    if($('loop').checked&&!document.hidden)play();
  });
  button.onclick=()=>player.playing||pending?clear():play();
  types.forEach((b,i)=>b.onclick=()=>select(i));
  menu.onchange=change;
  seek.oninput=()=>{
    offset=+seek.value/1000;
    cursor(offset*study.frames/16000);
    if(player.data)player.seek(offset*player.duration);
    else{
      const t=(offset*study.frames/16000).toFixed(1);
      $('time').textContent=t+' s';seek.setAttribute('aria-valuetext',t+' seconds');
    }
  };
  window.addEventListener('earshot-angle-play',clear);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)clear()});
  window.addEventListener('pagehide',e=>{
    clear();player.clear();offset=0;
    if(!e.persisted){player.release();decoder=null}
  });
  window.addEventListener('pageshow',e=>{if(e.persisted&&study)change()});

  function report(){
    const {primary,all,groups,off_axis:side}=study;
    const {delta:d,means:m}=primary;
    $('finding').textContent='In the '+primary.n+' café and conversation recordings, the average HASPI score was '+
      fmt(m.speech)+' with speech alone and '+fmt(m.combined)+' with both filters. Both scored higher in '+
      d.higher+' and lower in '+d.lower+'. The 95% paired interval for the change was '+signed(d.ci95[0])+' to '+signed(d.ci95[1])+'.';
    for(const [key,item] of Object.entries(groups)){
      const {means,delta}=item;
      const line=node('div','','conversation-group');
      const source=node('span',label[key]);
      source.append(node('small',' · '+item.n));
      const score=node('span',fmt(means.speech)+' → '+fmt(means.combined));
      const gain=node('b',signed(delta.mean),delta.mean<0?'less':'more-score');
      const bar=node('span','','delta-view');
      bar.setAttribute('aria-hidden','true');
      const mark=document.createElement('i');
      const a=means.speech,b=means.combined;
      mark.style.left=Math.min(a,b)*100+'%';
      mark.style.width=Math.abs(a-b)*100+'%';
      mark.className=b<a?'drop':'gain';
      bar.append(mark);
      line.append(source,bar,score,gain);
      $('rows').append(line);
    }
    const delay=study.prepare_ms/1000;
    $('siren').textContent='Each of these 57 rooms also includes a simulated siren. The warning detector brought back the original room for '+
      (100*study.warnings/study.blocks).toFixed(1)+'% of blocks on these two settings. Orange marks those decisions in the player. The filter can make little difference while the room is back.';
    $('cost').textContent='Preparing a six-second clip took a median of '+delay.toFixed(2)+' s including transfer. In a separate test with the desired voice off to the side, the combined estimate was further from that voice in '+side.worse+' of '+side.n+' cases by SI-SNR. Try the “Off to the side” example above.';
    $('aggregate').textContent='Across all '+all.n+' rooms, the mean score was '+fmt(all.means.room)+' for the room, '+
      fmt(all.means.fit)+' with fitting, '+fmt(all.means.speech)+' for speech, '+fmt(all.means.front)+' for direction and '+
      fmt(all.means.combined)+' with both. Both filters together scored higher than speech alone in '+
      all.delta.higher+' and lower in '+all.delta.lower+'.';
  }
  async function start(){
    const response=await fetch('listen/conversation.json',{credentials:'omit'});
    if(!response.ok)throw Error('Missing scene list');
    study=await response.json();
    if(study.frames!==95826||study.primary.n!==57||study.all.n!==170||study.clips.length<6)throw Error('Unexpected scene list');
    try{
      const response=await fetch('listen/conversation-timing.json',{credentials:'omit'});
      if(!response.ok)throw Error();
      const {frames,clips}=await response.json();
      if(frames!==study.frames)throw Error();
      for(const {id} of study.clips)for(const key of ['fit','speech','front','combined']){
        let end=0;
        for(const [pos,state] of clips[id][key]){
          if(!Number.isInteger(pos)||pos<=end||!Number.isInteger(state)||!flags[state])throw Error();
          end=pos;
        }
        if(end!==frames)throw Error();
      }
      study.timings=clips;
    }catch{study.timings=null}
    study.clips.forEach((item,i)=>{
      const reason=item.why.includes('highest')?' · largest gain':item.why.includes('lowest')?' · largest loss':'';
      const option=node('option',label[item.recipe]+' '+item.id+reason);
      option.value=String(i);
      menu.append(option);
    });
    report();change();
    document.getElementById('conversation').hidden=false;
    if(location.hash==='#conversation'&&scrollY===0)document.getElementById('conversation').scrollIntoView({block:'start'});
  }
  start().catch(()=>{
    const section=document.getElementById('conversation');
    section.hidden=false;
    section.replaceChildren(node('p','The conversation recordings are unavailable. Refresh this page to retry.'));
  });
})();
