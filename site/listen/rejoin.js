/* Playback can trail the latest guest output while the meters keep moving. */
'use strict';
window.EarshotRejoinControls = (ctx,source,gain,stop) => {
  const $=id=>document.getElementById(id);
  const box=$('follow-audio'),button=$('again-two'),help=$('again-help');
  const state=$('again-mode'),delay=$('again-delay'),progress=$('again-progress');
  const monitor=new AudioWorkletNode(ctx,'earshot-rejoin',{
    numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[2],
    processorOptions:{recording:true}
  });
  const normal='Hear the last two seconds again while QNX keeps going. Playback then catches up over ten seconds.';
  let active=false,closed=false,pending=false;

  function change(mode,lag=0){
    active=mode==='repeat'||mode==='catch';
    pending=false;
    box.dataset.phase=mode;
    button.disabled=mode==='wait';
    button.textContent=active?'Skip to now':'Repeat 2 s';
    $('ab-qnx').disabled=$('ab-room').disabled=active;
    progress.hidden=!active;
    progress.value=lag;
    delay.textContent=active?' · '+(lag/16000).toFixed(1)+' s behind':'';
    if(active)progress.setAttribute('aria-valuetext',(lag/16000).toFixed(1)+' seconds behind');
    help.textContent=active?
      'The meters, mix controls and Last phrase follow the current stream. Skip to now jumps over the remaining audio.':normal;
    const title={wait:'Waiting for sound',ready:'Ready to repeat',repeat:'Replaying',catch:'Catching up at 1.2×',current:'Caught up'};
    if(state.textContent!==title[mode])state.textContent=title[mode];
  }
  monitor.onprocessorerror=()=>{if(!closed)stop()};
  monitor.port.onmessage=({data})=>{if(!closed)change(data.state,data.delay)};
  button.onclick=()=>{
    if(closed||pending||button.disabled)return;
    pending=true;
    $('ab-qnx').disabled=$('ab-room').disabled=true;
    monitor.port.postMessage(active?'now':'again');
  };
  change('wait');
  source.connect(monitor).connect(gain);
  box.hidden=false;
  return {
    get active(){return active||pending},
    close(){
      closed=true;
      box.hidden=true;
      button.onclick=null;
      monitor.port.onmessage=null;
      monitor.port.postMessage('close');
      monitor.disconnect();
      change('wait');
    }
  };
};
