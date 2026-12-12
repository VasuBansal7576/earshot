/* Opt-in local processing in Studio. Model setup finishes before any worker
 * receives a clip. Changing scene or cancelling discards the pending result. */
'use strict';
(()=>{
  const view=id=>$('personal-'+id),local=document.body.dataset.local==='1';
  const file=view('file'),model=view('model'),start=view('start'),sample=view('example');
  const meter=view('meter'),cancel=view('cancel'),notice=view('status');
  const manual='Choose a five-output last.pt under “Use a model file instead”.';
  let task=null;
  function update(){
    const busy=!!task;
    file.disabled=model.disabled=busy;
    start.hidden=sample.hidden=busy;
    start.disabled=!file.files.length;
    sample.disabled=!original||$('room').value==='private';
    cancel.hidden=meter.hidden=!busy;
    view('forget').hidden=busy||!file.files.length;
    view('reset').hidden=busy||!model.files.length;
    view('source').textContent=(model.files.length?'Using your model file.':
      local?'This Mac supplies the model.':'Starting downloads an 11.4 MB model from Hugging Face.')+
      ' Processing can take a minute or more.';
  }
  function abort(message){
    const previous=task;
    task=null;
    previous?.abort();
    notice.textContent=message;
    update();
  }
  file.onchange=model.onchange=()=>{notice.textContent='';update()};
  view('forget').onclick=()=>{file.value='';update();file.focus()};
  view('reset').onclick=()=>{model.value='';update();model.focus()};
  cancel.onclick=()=>{abort('Cancelled. The mixer is unchanged.');file.focus()};
  function discard(){
    file.value=model.value='';
    abort('');
  }
  addEventListener('pagehide',()=>{
    discard();
    if($('room').value==='private'){
      clearSource();
      $('room').value=previousScene;
    }
  });
  addEventListener('pageshow',e=>{if(e.persisted&&!original)load()});
  addEventListener('studio-source',discard);
  addEventListener('studio-ready',update);

  async function engine(signal,manualFile){
    async function read(path,limit,headers={}){
      const response=await fetch(path,{credentials:'omit',signal,headers,referrerPolicy:'no-referrer'});
      if(!response.ok||Number(response.headers.get('content-length'))>limit)
        throw Error('Could not load the model. '+manual);
      const raw=new Uint8Array(await response.arrayBuffer());
      if(raw.length>limit)throw Error('Unexpected model file.');
      return raw;
    }
    const map=await read('listen/models/big5.json',8192);
    const meta=await EarshotBank.manifest(map);
    if(manualFile&&manualFile.size!==meta.bytes)throw Error('Wrong file size. '+manual);
    const checkpoint=manualFile ? manualFile.arrayBuffer().then(b=>new Uint8Array(b)):
      local?read('/model/big5',meta.bytes,{'X-Earshot-Model':'1'}):read(meta.url,meta.bytes);
    const [code,header,dft,weights]=await Promise.all([
      read('listen/bank.wasm',50000),read('listen/models/big5.layout',40000),
      read('listen/models/fourier.dft',530000),checkpoint
    ]);
    signal.throwIfAborted();
    notice.textContent='Checking the model and starting the sound mixer…';
    const payload=await EarshotBank.assemble(map,header,dft,weights);
    weights.fill(0);
    return {code,model:payload};
  }

  function separate(engine,room,signal){
    return new Promise((resolve,reject)=>{
      const workers=[],parts=[],times=[0,0,0,0];
      const count=Math.max(1,Math.min(4,Math.floor((navigator.hardwareConcurrency||2)/2)));
      let started=0,next=0,complete=0,ended=false;
      const stop=()=>finish(signal.reason);
      const timer=setTimeout(()=>finish(Error('This took too long. Try a shorter recording.')),300000);
      function finish(error){
        if(ended)return;
        ended=true;
        clearTimeout(timer);
        signal.removeEventListener('abort',stop);
        for(const w of workers)w.terminate();
        if(error)reject(error);
        else{
          try{resolve(EarshotBank.combine(parts,room.length/2))}
          catch(e){reject(e)}
        }
        for(const part of parts)part?.fill(0);
      }
      function send(w){
        if(next<4)w.postMessage({type:'render',group:next++,room});
      }
      function receive(w,d){
        if(ended)return;
        if(d.type==='ready'){
          if(++started===count){
            notice.textContent='Separating 20 sounds…';
            meter.value=0;
            workers.forEach(send);
          }
        }else if(d.type==='progress'){
          times[d.group]=d.done/d.total;
          meter.value=25*times.reduce((a,b)=>a+b,0);
        }else if(d.type==='audio'&&d.group>=0&&d.group<4&&!parts[d.group]){
          parts[d.group]=d.audio;
          if(++complete===4)finish();
          else send(w);
        }else finish(Error(d.message||'Could not separate this clip.'));
      }
      signal.addEventListener('abort',stop,{once:true});
      try{
        for(let i=0;i<count;i++){
          const w=new Worker('listen/bank-worker.js');
          workers.push(w);
          w.onerror=()=>finish(Error('This browser could not start the sound mixer.'));
          w.onmessage=e=>{try{receive(w,e.data)}catch(error){finish(error)}};
          w.postMessage({type:'load',...engine});
        }
      }catch(e){finish(e)}
    });
  }

  async function mix(useScene){
    if(task)return;
    const clip=file.files[0],manualFile=model.files[0];
    if(useScene?!original||$('room').value==='private':!clip)return;
    const job=task=new AbortController(),signal=job.signal;
    let input,weights,stems;
    stop();
    window.dispatchEvent(new Event('studio-preview'));
    meter.removeAttribute('value');
    notice.textContent='Preparing the recording…';
    update();
    cancel.focus({preventScroll:true});
    try{
      if(!useScene&&clip.size>20000000)throw Error('Choose a recording under 20 MB.');
      input=useScene?original.slice():await EarshotAudio.decode(clip,12);
      signal.throwIfAborted();
      notice.textContent=manualFile||local?'Reading the model…':'Getting the model from Hugging Face…';
      const net=await engine(signal,manualFile);
      weights=net.model;
      signal.throwIfAborted();
      const begin=performance.now();
      stems=await separate(net,input,signal);
      signal.throwIfAborted();
      const elapsed=((performance.now()-begin)/1000).toFixed(1);
      const count=input.length/2,all=new Float32Array(count*22);
      for(let i=0;i<count;i++){all[i]=input[2*i];all[i+count]=input[2*i+1]}
      all.set(stems,2*count);
      if(useScene||!$('private-option'))previousScene=$('room').value;
      clearSource();
      customSource(all,count,useScene?1:2);
      file.value=model.value='';
      notice.textContent='20 estimates ready in '+elapsed+' s of processing. Press Play loop. Try Speech, then Solo on one channel.';
      if(cancel===document.activeElement)$('play').focus({preventScroll:true});
    }catch(e){
      if(task===job)notice.textContent=e instanceof TypeError?'Could not load the model. '+manual:e.message;
    }finally{
      input?.fill(0);weights?.fill(0);stems?.fill(0);
      if(task===job){task=null;job.abort();update()}
    }
  }
  start.onclick=()=>mix(false);
  sample.onclick=()=>mix(true);
  update();
})();
