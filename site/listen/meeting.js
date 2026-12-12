'use strict';
(() => {
  const script={
    brief:['What are they going to design?', 'A remote control. Listen for the agreement from across the table.'],
    finance:['Which part of the project is next?', 'The discussion moves on to project finances.'],
    controls:['How many remote controls did the parents have?', 'Four or five. A second speaker agrees while the first is still talking.']
  };
  const keys=['room','earshot','headset'];
  const modes=[...$('meeting-versions').children],go=$('meeting-go'),seek=$('meeting-seek');
  const clock=$('meeting-time'),menu=$('agenda'),status=$('meeting-status');
  let active=0, token=0, pending=false, path='', cut=null, offset=0;
  const transport=new EarshotPlayer((t,running)=>{
    if(!pending)go.textContent=running?'Ⅱ Pause':t>0?'▶ Resume':'▶ Listen';
    seek.value=t*1000/(transport.duration||12);
    seek.setAttribute('aria-valuetext',t.toFixed(1)+' seconds');
    clock.textContent=t.toFixed(1)+' s';
  },.37);
  function select(i){
    active=i;
    transport.select(i);
    modes.forEach((b,j)=>b.setAttribute('aria-pressed',j===i));
    $('meeting-wav').href='listen/meeting/'+path+'-'+keys[i]+'.wav';
    $('meeting-wav').textContent=modes[i].textContent+' WAV ↓';
  }
  function cancel(){
    token++;
    if(pending)status.textContent='Stopped. Press Listen to retry.';
    pending=false;transport.pause();
    if(!transport.data)go.textContent='▶ Listen';
  }
  function change(){
    cancel();transport.clear();offset=0;path=menu.value;cut=null;
    select(0);seek.value=0;clock.textContent='0.0 s';
    $('meeting-question').textContent=script[path][0];
    $('meeting-answer').textContent=script[path][1];
    $('meeting-details').open=false;
    $('meeting-live').hidden=!document.body.dataset.local;
    $('meeting-live').href='live.html#meeting_'+path;
    status.textContent='12 seconds · Start quietly. Switch recordings while listening.';
  }
  async function prepare(id){
    const response=await fetch('listen/meeting/index.json');
    if(!response.ok)throw Error('Missing capture details.');
    const index=await response.json();
    if(id!==token)return;
    const info=index.cuts.find(row=>row.scene===path);
    if(info.blocks!==2000||index.delay!==64)throw Error('Unexpected recording length.');
    const tracks=await Promise.all(keys.map(async (name,i)=>{
      const entry=info.files[name];
      const data=await EarshotAudio.evidence(entry,2000);
      const trim=i===1?index.delay*2:0;
      const x=data.slice(trim,trim+data.length-index.delay*2);
      for(let j=0;j<x.length;j++){
        x[j]*=entry.gain;
        if(!(Math.abs(x[j])<.81))throw Error('Playback level mismatch.');
      }
      return x;
    }));
    if(id!==token)return;
    cut=info;
    transport.set(tracks,active);
    transport.seek(transport.duration*offset);
  }
  go.onclick=async()=>{
    if(pending||transport.playing){cancel();return}
    pauseRoom();stopOther();
    const id=++token;
    pending=true;go.textContent='Cancel';status.textContent='Checking all three recordings…';
    try{
      const activation=transport.activate();
      await Promise.all([activation,transport.data?null:prepare(id)]);
      if(id!==token)return;
      pending=false;
      status.textContent='QNX returned '+cut.blocks.toLocaleString('en-US')+' blocks. '+cut.lane.SMALL+' used the smaller model and '+cut.lane.RAW+' used the direct path.';
      await transport.play();
    }catch(e){
      if(id!==token)return;
      cancel();
      status.textContent=e.message+' Use the WAV links or retry.';
    }
  };
  menu.onchange=change;
  seek.oninput=()=>{
    offset=+seek.value/1000;
    if(transport.data)transport.seek(transport.duration*offset);
    else clock.textContent=(offset*12).toFixed(1)+' s';
  };
  modes.forEach((b,i)=>b.onclick=()=>select(i));
  addEventListener('earshot-playback',cancel);
  for(const a of [main,fault])a.addEventListener('play',cancel);
  document.addEventListener('play',e=>{if(e.target.tagName==='AUDIO')cancel()},true);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)cancel()});
  addEventListener('pagehide',e=>{cancel();if(!e.persisted)transport.release()});
  change();
  if(location.protocol==='file:'||!window.AudioContext){
    go.disabled=true;seek.disabled=true;
    status.textContent='Use the WAV links or open the hosted site to switch recordings as they play.';
  }
})();
