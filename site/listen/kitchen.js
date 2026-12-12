/* Only a deliberate local Run sends the stereo mix to QNX. */
'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const text=(id,value)=>{if($(id).textContent!==String(value))$(id).textContent=value};
  const show=(id,visible)=>{$(id).hidden=!visible};
  const K=EarshotKitchen,A=EarshotAudio;
  const local=document.body.dataset.local==='1'&&!document.body.dataset.arm;
  const buttons=Array.from($('layers').children);
  const player=new EarshotPlayer(tick,.22);
  const fmt=n=>(n>0?'+':'')+n.toFixed(1)+' dB';
  const time=ms=>(ms/1000).toFixed(3)+' s';
  const stamp=x=>String(x.toFixed(2))+' s';
  let catalog,bed,line,personal,mix,result,processed,operation,route=0;
  let heardAt=null,render=0;
  $('allow').checked=$('consent').checked=false;
  const mic=tableMicrophone({
    begin(){player.pause();permissions()},
    end(){permissions()},
    accept(data){
      try{use(data)}
      catch(e){data.fill(0);error(e)}
    }
  });
  show('privacy-local',local);
  show('live',local);
  const error=e=>text('message',e.message||'The recording could not be opened.');
  function permissions(){
    const locked=!!operation||mic.active,ready=!locked&&!!mix,playable=ready&&!!player.data;
    for(const id of ['level','attempt','choose','consent','mark','model','clip'])$(id).disabled=locked||!bed;
    if(!mic.active)$('record').disabled=locked||!bed||!$('consent').checked;
    for(const id of ['go','begin','where','slow','audition','from-here'])$(id).disabled=!playable;
    $('erase').disabled=mic.active;
    $('allow').disabled=locked;
    $('restart').disabled=$('steady').disabled=!local||!ready||!!personal&&!$('allow').checked;
    $('separate').disabled=!personal||!ready;
    buttons.forEach((b,i)=>{b.disabled=!playable||i===1&&!processed});
    show('erase',!!personal);show('example-options',!personal);
    show('allow-row',local&&!!personal);
    show('device',!!personal);
    show('stop',!!operation&&!['example','decode'].includes(operation.kind));
    $('desk').setAttribute('aria-busy',String(locked));
    $('who').textContent=personal?'Your recording':'Example reader';
    $('save-in').disabled=$('save-out').disabled=$('save-log').disabled=$('hear-mark').disabled=locked;
  }
  function put(tracks){
    if(player.data)for(const channel of player.data)channel.fill(0);
    player.clear();
    if(tracks)player.set(tracks,0);
    player.speed=$('slow').checked ? .5 : 1;
  }
  function clearResult(){
    player.pause();
    put(null);
    processed?.fill(0);
    processed=result=heardAt=null;
    for(const id of ['readout','more','hear-mark','meter'])show(id,false);
    for(const id of ['headline','change','detail','counters','description','scores','pin','hint'])text(id,'');
    text('engine','Kitchen mix');
    text('result-name','Earshot');
    text('elapsed','0.00 s');
    $('playhead').style.left='0';
    $('where').value=0;
    draw();
  }
  function clearMix(){
    clearResult();
    if(mix){mix.room.fill(0);mix.voice.fill(0)}
    mix=null;
  }
  function begin(kind){
    operation?.abort();
    const job=operation=new AbortController();
    job.kind=kind;
    player.pause();
    permissions();return job;
  }
  function end(job){
    if(job!==operation)return;
    operation=null;
    show('progress',false);
    permissions();
  }
  function discard(){
    operation?.abort();operation=null;
    mic.cancel();clearMix();
    personal?.fill(0);personal=null;
    $('allow').checked=false;
    $('clip').value='';$('model').value='';
    $('consent').checked=false;$('record').disabled=true;
    $('progress').value=$('rec-time').value=0;
    show('progress',false);text('rec-state','');
    permissions();
  }
  function use(input){
    const next=K.prepare(input,bed,+$('level').value);
    discard();show('retry',false);
    personal=input;mix=next;
    $('personal').open=false;
    $('mark').value=400;setMark();
    preview();
    text('message','Your sentence is in the kitchen. Play it with and without the other sounds.');
    text('hint',local?'Choose a moment below to run this mix on QNX.':'Choose “Separate in this tab” to bring out speech.');
    permissions();
  }
  function choose(i){
    if(i===1&&!processed)return;
    route=i;
    buttons.forEach((b,k)=>b.setAttribute('aria-pressed',String(i===k)));
    player.select(i===2&&!processed?1:i);
    text('go',player.playing?'Ⅱ Pause':'▶ Play');
    draw();
  }
  function preview(){
    result=K.sound(mix,null);
    put(result.tracks);
    choose(0);
  }
  function tick(t,playing){
    text('go',playing?'Ⅱ Pause':'▶ Play');
    text('elapsed',stamp(t));
    $('where').value=Math.round(t*1000);
    $('where').setAttribute('aria-valuetext',stamp(t));
    $('playhead').style.left=(player.duration?t/player.duration*100:0)+'%';
  }
  async function playAt(at){
    if(!player.data||operation||mic.active)return;
    player.pause();
    player.seek(Math.min(at,player.duration-.05));
    try{await player.play()}catch{error(Error('Allow playback in this tab and press Play again.'))}
  }
  const mask=x=>Number.isFinite(x)?fmt(x):'Unavailable';
  function present(take,pcm,verification,mode,tick=0){
    const proof=take?K.inspect(take,pcm):null;
    const sound=K.sound(mix,pcm,!take);
    clearResult();processed=pcm;
    result={...sound,proof,take,verified:verification,tick};
    put(result.tracks);
    show('readout',true);show('more',true);
    text('change',mask(result.delta));
    text('scores','Kitchen '+mask(result.before)+' · Processed '+mask(result.after));
    text('description',result.delta===null?'The input or output had too little variation for a comparison.':
      Math.abs(result.delta)<.05?'The two scores differ by less than 0.05 dB.':
      result.delta>0?'The processed sound was closer to the supplied voice than the kitchen mix.':
      'The processing moved this sentence farther from the supplied voice. Try a louder voice or compare the original.');
    show('meter',!!proof);show('save-log',!!proof);
    if(proof){
      heardAt=proof.at;
      text('engine',mode==='example'?'QNX recording':'Your QNX take');
      text('pin',heardAt===null?'No signal':'Signal '+time(heardAt));
      text('message',mode==='example'?'Switch between the kitchen and Earshot while the sentence plays.':'Take verified. Play the QNX return and compare it with the kitchen.');
      text('headline',tick?(verification?'The worker was replaced.':'Restart unconfirmed.'):'No restart requested.');
      const offset=heardAt===null?null:Math.round(heardAt-6*tick);
      const timing=offset===null?'':'Signal at '+time(heardAt)+(offset===0?' at the requested time.':
        ', '+Math.abs(offset)+' ms '+(offset<0?'early.':'late.'));
      const returnText=proof.start===null?'No change away from the main model was recorded in the next 42 ms.':
        'Before '+(proof.back===null?'the clip ended':'the main estimate returned')+', '+
        proof.small+' blocks used the backup and '+proof.raw+' used the room.';
      text('detail',tick?(verification?timing+' '+returnText:'The audio was checked, but the log did not confirm one replacement at the request.') :
        'The guest still chooses a source every six milliseconds. A late main estimate can bring in the backup.');
      text('hint',verification?time(heardAt)+' · '+proof.small+' backup blocks near the restart.':
        tick?'The replacement could not be confirmed.':'The worker stayed in service.');
      text('counters',proof.lanes[2]+' main · '+proof.lanes[1]+' backup · '+proof.lanes[0]+' room. '+
        proof.overrides+' warning overrides on the 1,000 returned blocks. '+proof.holds+' additional held ticks. '+
        proof.late.length+' intervals over 12 ms. Longest '+(proof.max/1e6).toFixed(2)+' ms.');
      show('hear-mark',heardAt!==null);
    }else{
      text('engine','In this browser');text('result-name','Browser mix');
      text('message','Your mix is ready. Switch recordings to hear what changed.');
      text('hint','Small speech model · no guest or worker restart');
      text('headline','A local mix.');text('detail','This browser estimated the speech and turned down the rest. Only the examples and a live QNX run have a decision log.');
    }
    choose(mode==='example'?0:1);
  }
  function draw(){
    cancelAnimationFrame(render);
    render=requestAnimationFrame(()=>{
      const canvas=$('waveform'),g=canvas.getContext('2d');
      const scale=Math.min(2,devicePixelRatio||1);
      const w=canvas.width=Math.round(canvas.clientWidth*scale),h=canvas.height=Math.round(canvas.clientHeight*scale);
      if(!w||!h||!player.data)return;
      const x=player.data[player.channel],n=Math.floor(w/(3*scale)),step=w/n;
      const peaks=Array.from({length:n},(_,i)=>{
        let p=0;
        for(let j=Math.floor(i*x.length/n);j<Math.floor((i+1)*x.length/n);j++)p=Math.max(p,Math.abs(x[j]));
        return p;
      });
      const largest=Math.max(.001,...peaks);
      g.fillStyle=['#c9d9df','#baffde','#ffe6a6'][route];
      peaks.forEach((v,i)=>{
        const a=Math.max(scale,(v/largest)**.72*h*.43);
        g.fillRect(i*step,h/2-a,.62*step,2*a);
      });
      if(heardAt!==null){
        const p=heardAt*w/6000;
        g.fillStyle='#132834';g.fillRect(p-4*scale,0,8*scale,h);
        g.fillStyle='#ff9463';g.fillRect(p-1.5*scale,0,3*scale,h);
        g.beginPath();g.moveTo(p-7*scale,0);g.lineTo(p+7*scale,0);g.lineTo(p,10*scale);g.fill();
      }
      if(!result?.proof||$('readout').hidden)return;
      const r=$('routes'),ctx=r.getContext('2d');
      const width=r.width=Math.round(r.clientWidth*scale),height=r.height=Math.round(r.clientHeight*scale);
      const size=heardAt===null?1000:120,left=heardAt===null?0:Math.max(0,Math.min(1000-size,Math.floor(heardAt/6)-34));
      text('low',time(left*6));text('high',time((left+size)*6));
      result.proof.blocks.slice(left,left+size).forEach(({lane},j)=>{
        const p=j*width/size;
        ctx.fillStyle=['#818995','#ce4a13','#1d5476'][lane];
        ctx.fillRect(p,(2-lane)*height/3,Math.max(1,width/size-1),height/3-2);
      });
      if(heardAt!==null){
        const p=(heardAt/6-left)*width/size;
        ctx.fillStyle='#132834';ctx.fillRect(p-scale,0,scale*2,height);
      }
    });
  }

  async function read(file,job){
    const meta=catalog[file];
    if(!meta||meta.path!=='audio/kitchen/'+file||!/^[0-9a-f]{64}$/.test(meta.sha256))
      throw Error('The example index is incomplete.');
    return A.recording(meta,job.signal);
  }
  async function example(){
    const from=document.activeElement;
    const job=begin('example');
    clearMix();show('retry',false);
    text('message','Checking this recording…');
    const tick=+$('attempt').value,level=+$('level').value;
    const key='r14-'+({'-6':'soft',0:'even',6:'loud'})[level]+'-'+tick;
    try{
      if(!catalog){
        const r=await fetch('audio/kitchen/catalog.json',{signal:job.signal});
        if(!r.ok)throw Error('Missing kitchen index.');
        catalog=await r.json();
      }
      if(!bed||!line){
        const input=await Promise.all(['bed.wav','line-14.wav'].map(async (k,i)=>{
          const raw=await read(k,job);
          return A.decode(new File([raw],k),6,!i,6);
        }));
        if(operation!==job)return;
        [bed,line]=input;
      }
      mix=K.prepare(line,bed,level);
      const [info,wave]=await Promise.all([read(key+'.json',job),read(key+'.wav',job)]);
      const trial=JSON.parse(new TextDecoder().decode(info));
      const pcm=await A.decode(new File([wave],key+'.wav'),6,true,6);
      if(operation!==job)return;
      if(globalThis.crypto?.subtle){
        const digest=await crypto.subtle.digest('SHA-256',mix.room);
        const actual=Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
        if(actual!==trial.input_sha256)throw Error('The recording uses a different kitchen mix.');
      }
      if(operation!==job)return;
      if((!tick&&trial.take?.event)||trial.verified&&trial.take?.event?.kind!=='kill')throw Error('Incorrect trial.');
      present(trial.take,pcm,trial.verified,'example',tick);
      if(tick){$('mark').value=String(tick);setMark()}
    }catch{
      if(operation===job){
        if(mix)preview();
        show('retry',true);
        text('message','This example could not be verified. Reopen the listening room or try another recording.');
        text('hint','Use Listen.command for the recorded gallery or Live.command for a local run.');
      }
    }finally{
      const restore=operation===job&&document.activeElement===document.body;
      end(job);
      if(restore&&(from===$('level')||from===$('attempt')))from.focus({preventScroll:true});
    }
  }
  function focus(job){
    return new Promise((resolve,reject)=>{
      const worker=new Worker('listen/focus-worker.js');
      const timer=setTimeout(()=>fail('Processing timed out. Try a local checkpoint.'),75000);
      job.signal.addEventListener('abort',()=>fail('Separation cancelled.'),{once:true});
      function close(){
        clearTimeout(timer);worker.onmessage=worker.onerror=null;worker.terminate();
      }
      function fail(s){close();reject(Error(s))}
      worker.onerror=e=>{e.preventDefault();fail('Could not open the local speech processor.')};
      worker.onmessage=({data})=>{
        if(data.type==='error')return fail(data.error);
        if(data.type==='verify')text('message','Checking model bytes…');
        if(data.type==='ready'){
          if(operation!==job)return;
          text('message','Separating speech in this tab…');
          const x=mix.room.slice();
          worker.postMessage({type:'separate',room:x,id:1,settings:{profile:0,speechDB:6,roomDB:-20}},[x.buffer]);
        }
        if(data.type==='progress')$('progress').value=1000*data.done/data.total;
        if(data.type==='render'&&data.id===1){close();resolve(data.mix)}
      };
      const file=$('model').files[0];
      if(file&&file.size>15000000)return fail('Choose the small model checkpoint.');
      (file?file.arrayBuffer():Promise.resolve(null)).then(manual=>{
        if(!job.signal.aborted)worker.postMessage({type:'load',model:'small',local,manual},manual?[manual]:[]);
      },()=>fail('Could not read that checkpoint.'));
    });
  }
  async function process(kind){
    if(!mix||operation||mic.active||document.hidden)return;
    const browser=kind==='device',tick=kind==='restart'?+$('mark').value:0;
    if(!browser&&(!local||personal&&!$('allow').checked))return;
    const job=begin(kind);
    $('allow').checked=false;
    $('progress').value=0;show('progress',true);
    const bounds=$('desk').getBoundingClientRect();
    if(bounds.top<0||bounds.bottom>innerHeight)$('desk').scrollIntoView({block:'center',behavior:'instant'});
    $('stop').focus({preventScroll:true});
    text('message',browser?'Opening the small model…':'Checking the local QNX session…');
    try{
      if(browser){
        const out=await focus(job);
        if(operation===job)present(null,out,false,'browser');
      }else{
        const trial=await kitchenCapture(mix.room,tick,{signal:job.signal,progress(n,sent){
          $('progress').value=n;
          if(n===1000)text('message','Checking all 1,000 returns against the QNX log…');
          else text('message',sent?'Restart requested. Finishing the take…':
            tick?'Keep this tab open. Cancel before the marker to skip the restart.':'Processing the sentence on QNX…');
        }});
        if(operation===job)present(trial.take,trial.pcm,trial.verified,'guest',tick);
      }
    }catch(e){
      if(operation===job){
        error(e);
        text('hint',processed?'The previous replay is still selected.':'The original mix is still available.');
      }
    }finally{
      if(operation===job&&document.activeElement===$('stop')){
        end(job);$('go').focus({preventScroll:true});
      }else end(job);
    }
  }
  function save(href,name){
    const a=document.createElement('a');
    a.download='Earshot-kitchen-'+name;
    a.href=href;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(href),2500);
  }
  function setMark(){
    const t=+$('mark').value*6;text('target',time(t));
    $('mark').setAttribute('aria-valuetext',time(t));
  }
  $('mark').oninput=setMark;
  $('from-here').onclick=()=>{$('mark').value=String(Math.round(player.time()*1000/6));setMark()};
  $('audition').onclick=()=>playAt(Math.max(0,+$('mark').value*.006-.4));
  $('allow').onchange=permissions;
  $('steady').onclick=()=>process('steady');
  $('restart').onclick=()=>process('restart');
  $('separate').onclick=()=>process('device');
  $('stop').onclick=()=>operation?.abort();
  $('retry').onclick=example;
  $('choose').onclick=()=>$('clip').click();
  $('clip').onchange=async()=>{
    const file=$('clip').files[0];$('clip').value='';
    if(!file||operation||mic.active)return;
    const job=begin('decode');
    try{
      const data=await A.decode(file,6,false,2);
      if(operation!==job){data.fill(0);return}
      use(data);
    }catch(e){if(operation===job)error(e)}
    finally{end(job)}
  };
  $('erase').onclick=()=>{
    discard();$('personal').open=false;
    $('level').value=0;$('attempt').value=400;
    example();
  };
  $('level').onchange=()=>{
    if(!personal){example();return}
    clearMix();$('allow').checked=false;
    mix=K.prepare(personal,bed,+$('level').value);
    preview();permissions();
    text('message','Voice level changed. Run again to hear the new result.');
  };
  $('attempt').onchange=example;
  $('go').onclick=()=>{if(player.playing)player.pause();else playAt(player.time()>=player.duration-.04?0:player.time())};
  $('begin').onclick=()=>player.seek(0);
  $('hear-mark').onclick=()=>{
    if(heardAt===null)return;
    choose(1);playAt(Math.max(0,(heardAt-350)/1000));
  };
  buttons.forEach((button,i)=>{button.onclick=()=>choose(i)});
  $('where').oninput=()=>player.seek(+$('where').value/1000);
  $('slow').onchange=()=>player.seek(player.time(),$('slow').checked ? .5 : 1);
  $('volume').oninput=()=>{
    text('amount',$('volume').value+'%');player.volume=+$('volume').value/100;player.select(player.channel);
  };
  $('save-in').onclick=()=>save(A.wav(mix.room,true),'room.wav');
  $('save-out').onclick=()=>save(A.wav(processed,true),result.take?'qnx.wav':'browser.wav');
  $('save-log').onclick=()=>{
    if(!result?.take)return;
    const body={take:result.take,verified:result.verified,target_ms:result.tick*6,
      voice_db:+$('level').value,before:result.before,after:result.after};
    save(URL.createObjectURL(new Blob([JSON.stringify(body)+'\n'],{type:'application/json'})),'decisions.json');
  };
  window.addEventListener('resize',draw);
  window.addEventListener('pagehide',discard);
  window.addEventListener('pageshow',e=>{if(e.persisted)example()});
  if(local)text('device-copy','Use the small UW checkpoint from this Mac or choose a file. Processing stays in the browser. This route has no worker restart.');
  setMark();
  example();
})();
