(async()=>{
  const container=$('recording');
  try{
    const {meta,data}=await EarshotRemix.decode(container.textContent);
    const builtIn=meta.kind<2;
    const name=builtIn?@@SCENES@@[meta.scene]:'My clip';
    $('example-credits').hidden=!builtIn;
    $('room-name').textContent=name;
    $('origin').textContent=meta.kind===0||meta.kind===3?'Separated on QNX.':'Separated in a browser.';
    $('copy-type').textContent=(meta.n/16000).toFixed(2)+' seconds · 20 estimates';
    if(builtIn&&meta.scene%6===3)$('hint').textContent='Can you bring the birds back without turning up the park? Play the loop, choose Speech, then try Speech + birds.';
    function restore(){
      stop();
      $('profile').value=String(meta.profile);
      meta.levels.forEach((v,i)=>levels[i]=v);
      solo=meta.solo;
      setMix();
      offset=meta.offset/16000;
      $('seeker').value=1000*meta.offset/n;
      $('elapsed').textContent=offset.toFixed(1)+' s';
      document.querySelector('.ruler div').style.width=100*meta.offset/n+'%';
    }
    window.remixWorker=URL.createObjectURL(new Blob([@@WORKER@@],{type:'text/javascript'}));
    $('surface').hidden=false;
    prepare(data,meta.n);
    restore();
    $('message').textContent='The saved mix is ready. Move any fader or select a preset.';
    $('back').onclick=()=>{
      restore();
      $('message').textContent='Saved mix and playback position restored.';
    };
    addEventListener('pagehide',event=>{if(!event.persisted)URL.revokeObjectURL(window.remixWorker)});
  }catch(e){
    $('surface').hidden=true;
    $('message').textContent='Could not open this copy. '+e.message;
  }finally{container.remove()}
})();
