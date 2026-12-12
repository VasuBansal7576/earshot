/* Independent rerender of the first residual warning, kept separate from the paired study. */
'use strict';
(()=>{
  const $=key=>document.getElementById('open-'+key);
  const names={target_speech:'First voice',other_talker_1:'Second voice',other_talker_2:'Third voice',
    cafe_babble:'Café chatter',cafe_music:'Music',dishes:'Dishes'};
  const codes=['None','Siren','Three beeps','Four beeps','Horn','Tone'];
  let evidence,sample,worker,ticket=0,timer,controller,items=[],pending=null,calculating=false;
  const player=new EarshotPlayer((t,playing)=>{
    $('play').textContent=playing?'Ⅱ Pause':t?'▶ Resume':'▶ Play';
    $('seek').value=t*1000;
    $('seek').setAttribute('aria-valuetext',t.toFixed(2)+' seconds');
  },.18);
  const toggle=disabled=>{
    $('ready').setAttribute('aria-busy',String(disabled));
    for(const item of [$('seek'),$('play'),$('mute')])item.disabled=disabled;
  };
  const note=s=>{$('message').textContent=s};
  function stop(){
    clearTimeout(timer);controller?.abort();worker?.terminate();
    controller=worker=pending=null;calculating=false;player.clear();ticket++;
    $('ready').hidden=true;$('get').hidden=false;$('get').disabled=false;
    $('info').textContent='';
  }
  function fail(){
    stop();note('Could not reproduce this mix. Please reload the sounds.');
    if(document.activeElement===document.body)$('get').focus({preventScroll:true});
  }
  async function load(){
    $('get').disabled=true;
    const key=++ticket;
    note('Loading the individual sounds…');
    timer=setTimeout(fail,25000);
    try{
      controller=new AbortController();
      const {signal}=controller;
      const read=async file=>{
        if(!file?.path.startsWith('audio/openings/'+sample.name+'/')||file.path.includes('..'))throw Error();
        const raw=await EarshotAudio.recording(file,signal);
        return EarshotAudio.decode(new File([raw],'stem.wav'),6,true,6);
      };
      const files=sample.assets;
      const [bytes,original,removed,...parts]=await Promise.all([
        EarshotAudio.recording({path:'listen/earshot.wasm',sha256:evidence.files['site/listen/earshot.wasm']},signal),
        ...['mix_binaural','siren_passing',...sample.sources].map(name=>read(files[name]))
      ]);
      if(key!==ticket)return;
      worker=new Worker('listen/opening-worker.js');
      worker.onerror=fail;
      worker.onmessage=({data})=>{
        if(data.error)return fail();
        if(data.ready&&key===ticket){
          $('ready').hidden=false;$('get').hidden=true;
          $('few').hidden=!sample.smallest.length;
          if(document.activeElement===document.body)items[0].focus({preventScroll:true});
          return setMask(sample.tests.length-1);
        }
        calculating=false;
        if(pending!==null)return send();
        if(data.ticket!==ticket)return;
        clearTimeout(timer);
        const test=sample.tests[data.mask];
        if(!test||JSON.stringify(test.kept)!==JSON.stringify(data.segments)||
           JSON.stringify(test.sum)!==JSON.stringify(data.sum))return fail();
        let last=0,total=0;
        const active=new Set();
        $('bars').replaceChildren();
        for(const [end,code] of data.segments){
          if(code){
            active.add(codes[code]);
            const el=document.createElement('span');
            el.style.left=last/10+'%';el.style.width=(end-last)/10+'%';
            $('bars').append(el);total+=end-last;
          }
          last=end;
        }
        if(last!==1000)return fail();
        player.set([data.room,data.muted],Number($('mute').checked));
        toggle(false);
        note(total?[...active].join(' / ')+' · '+total+' of 1,000 blocks open':'No opening on these sounds.');
        $('info').textContent=(total?'Orange shows where the detector opened. ':'')+
          (test.differences?'Summing the separate recordings changes '+test.differences+' decisions.':
          'Summing the separate recordings gave the same 1,000 decisions.');
        $('ready').dataset.mask=String(data.mask);
      };
      worker.postMessage({bytes,original,removed,parts},[bytes,original.buffer,removed.buffer,...parts.map(x=>x.buffer)]);
    }catch{if(key===ticket)fail()}
  }
  function setMask(mask){
    if(!worker)return;
    player.pause();player.clear();toggle(true);
    items.forEach((box,i)=>{box.checked=!!(mask>>i&1)});
    note('Checking this combination in the browser…');
    clearTimeout(timer);timer=setTimeout(fail,12000);
    // Keep source controls focusable. If a new choice arrives during a
    // render, retain only the most recent selection.
    pending=mask;
    if(!calculating)send();
  }
  function send(){
    const mask=pending;pending=null;calculating=true;
    worker.postMessage({mask,ticket:++ticket});
  }
  async function init(){
    try{
      const response=await fetch('listen/openings.json');
      if(!response.ok)throw Error();
      evidence=await response.json();sample=evidence.rooms[0];
      if(!sample||sample.tests.length!==2**sample.sources.length)throw Error();
      const first=sample.guest[sample.first_arm].codes.find(x=>x[1]>0&&x[1]<6);
      const spans=sample.guest[sample.first_arm].codes;
      const start=(spans[spans.indexOf(first)-1]?.[0]||0)*.006;
      const title=sample.name.endsWith('_cafe')?'Café':'Conversation';
      $('question').textContent='In '+evidence.rooms.length+' of the 57 rooms, the QNX detector still opened without the added siren. Try '+
        title+' '+sample.id+'. The first response was “'+codes[sample.signal]+'” at '+start.toFixed(3)+' s.';
      items=sample.sources.map(name=>{
        const label=document.createElement('label'),box=document.createElement('input');
        box.type='checkbox';
        box.onchange=()=>setMask(items.reduce((v,b,i)=>v+(b.checked?1<<i:0),0));
        label.append(box,names[name]||name.replaceAll('_',' '));
        $('sources').append(label);
        return box;
      });
      const index=sample.sources.indexOf('target_speech');
      const matched=sample.tests.every(t=>{
        const includes=!!(t.mask & (1<<index));
        return !t.differences&&t.kept.some(([,k])=>k===1)===includes;
      });
      if(index!==-1&&matched&&Object.values(sample.guest).every(g=>g.different===0)){
        const count=sample.tests.length/2;
        $('result').textContent='The first voice alone did it. All '+count+
          ' combinations with that voice triggered a siren response. None of the '+count+
          ' without it did. Both ways of rebuilding the mixes agreed. The full mix matched every QNX decision.';
        $('answer').hidden=false;
      }
      $('get').disabled=false;
    }catch{note('This recording is unavailable. The other comparisons still work.')}
  }
  $('get').onclick=load;
  $('reset').onclick=()=>setMask(sample.tests.length-1);
  $('clear').onclick=()=>setMask(0);
  $('few').onclick=()=>setMask(sample.smallest[0]);
  $('mute').onchange=()=>player.select(Number($('mute').checked));
  $('seek').oninput=()=>player.seek(+$('seek').value*.001);
  $('play').onclick=async()=>{
    if(player.playing)return player.pause();
    document.dispatchEvent(new Event('play-subset'));
    try{await player.play()}catch{note('Allow audio in this tab, then press Play.')}
  };
  document.addEventListener('play-main',()=>player.pause());
  window.addEventListener('pagehide',stop);
  init();
})();
