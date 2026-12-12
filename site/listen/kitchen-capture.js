/* One requested take. All speech input is the six-second mixture. */
'use strict';
globalThis.kitchenCapture = (room,mark,{signal,progress=()=>{}}={})=>new Promise((resolve,reject)=>{
  const total=1000,width=192;
  const valid=state=>state?.engine==='onnxruntime'&&state.preset==='cafe'&&state.profile==='normal'&&
    state.g_voice_db===6&&state.g_rest_db===-20&&!state.horn&&!state.tracks&&!state.stopped_pid;
  const ready=s=>s.ai_pid>1&&s.ai_pid===s.ai_ready_pid&&s.small_pid>1&&s.small_pid===s.small_ready_pid&&
    s.ai_pid!==s.small_pid&&Number.isSafeInteger(s.action_serial)&&Number.isSafeInteger(s.source_sessions);
  if(document.body.dataset.local!=='1'||document.body.dataset.arm||document.hidden||signal?.aborted||
     location.hostname!=='127.0.0.1'||location.protocol!=='http:'||!(room instanceof Float32Array)||
     room.length!==total*width||!room.every(v=>Math.abs(v)<=.5)||
     !Number.isSafeInteger(mark)||(mark!==0&&(mark<150||mark>830))){
    reject(Error('Start a new six-second take in the local listening room.'));return;
  }
  const base='ws://'+location.host;
  const control=new WebSocket(base+'/control');
  const pcm=new Float32Array(total*width);
  let audio,last,before,started=false,seen=0,sent=false,done=false;
  const timeout=setTimeout(()=>fail('QNX did not finish this take.'),20500);
  function cleanup(){
    done=true;clearTimeout(timeout);
    signal?.removeEventListener('abort',cancel);
    document.removeEventListener('visibilitychange',hide);
    window.removeEventListener('pagehide',cancel);
    for(const socket of [control,audio]){
      if(!socket)continue;
      socket.onmessage=socket.onerror=socket.onclose=socket.onopen=null;
      socket.close();
    }
  }
  function fail(message){
    if(done)return;
    cleanup();pcm.fill(0);
    reject(Error(message+(sent?' A restart had already been requested.':'')));
  }
  const cancel=()=>fail('Take cancelled.');
  const hide=()=>{if(document.hidden)cancel()};
  signal?.addEventListener('abort',cancel,{once:true});
  document.addEventListener('visibilitychange',hide);
  window.addEventListener('pagehide',cancel);
  control.onclose=control.onerror=()=>fail('QNX controls disconnected.');
  control.onmessage=({data})=>{
    if(done)return;
    try{
      const state=JSON.parse(data);
      if(state.t!=='stats')return;
      if(!valid(state))return fail('Use the café preset, normal profile, individual tracks off and experimental horn off.');
      last=state;
      if(before){
        if(last.source_sessions>before.source_sessions+1||last.small_pid!==before.small_pid||
          last.action_serial>before.action_serial+Number(sent))fail('The source or controls changed.');
        return;
      }
      if(state.streaming||!ready(state))return fail('Wait for both workers and stop the other stream.');
      before=state;
      audio=new WebSocket(base+'/listen?source=recording&take=kitchen');
      audio.binaryType='arraybuffer';
      audio.onclose=audio.onerror=()=>fail('Keep the guest idle and disconnect phone controls before trying again.');
      audio.onopen=()=>{if(!done)audio.send(room)};
      audio.onmessage=receive;
    }catch{fail('Could not open this QNX session.')}
  };
  function receive({data}){
    if(done)return;
    try{
      if(typeof data==='string'){
        const msg=JSON.parse(data);
        if(msg.error)return fail(msg.error);
        if(!started){
          if(!msg.can_inspect||msg.source!=='recording'||msg.loop_frames!==96000||
            msg.frames!==96||msg.rate!==16000||msg.forward||msg.combined)
            return fail('The QNX stream does not match this recording.');
          started=true;return;
        }
        if(seen!==total||!!mark!==sent)throw Error();
        const {take,replacement}=msg;
        const proof=EarshotKitchen.inspect(take,pcm);
        if(!sent&&(take.event||replacement))throw Error();
        const verified=sent&&take.event?.kind==='kill'&&replacement?.serial===before.action_serial+1&&
          replacement.old===before.ai_pid&&Number.isSafeInteger(replacement.new)&&replacement.new>1&&
          replacement.new!==replacement.old;
        cleanup();
        resolve({pcm,take,proof,verified:!!verified,replacement});
        return;
      }
      // Up to one window of packets may already be in flight after inspect.
      if(seen===total)return;
      const head=new DataView(data);
      if(!started||head.byteLength!==8+width*8||head.getUint32(0,true)!==seen)throw Error();
      const pair=new Float32Array(data,8);
      for(let i=0;i<width;i++){
        if(!Object.is(pair[i],room[seen*width+i])||!(Math.abs(pair[i+width])<=.501188))throw Error();
        pcm[seen*width+i]=pair[i+width];
      }
      seen++;
      if(mark&&seen===mark){
        if(sent||control.readyState!==WebSocket.OPEN||document.hidden||signal?.aborted||
          !valid(last)||!ready(last)||last.streaming!==1||last.source_sessions!==before.source_sessions+1||
          last.action_serial!==before.action_serial||last.ai_pid!==before.ai_pid)
          return fail('The worker or source changed. No restart requested.');
        control.send(JSON.stringify({t:'chaos',action:'kill_ai'}));
        sent=true;
      }
      if(seen===total)audio.send('inspect 1000');
      if(seen%20===0||seen===mark)progress(seen,sent);
    }catch{fail('The audio, restart or timing log did not match.')}
  }
});
