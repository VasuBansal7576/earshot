/* Trial numbers follow the original CSV. Classification marks cover the block
   being processed. Latencies refer to its end, measured from scheduled onset. */
'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const write=(id,value)=>{if($(id).textContent!==value)$(id).textContent=value};
  const set=(element,value)=>element.setAttribute('aria-pressed',String(value));
  const names={wail:'Wail siren',yelp:'Yelp siren',hilo:'Two-tone siren',T3:'Three beeps',T4:'Four beeps'};
  const codes=['Muted','Siren','Smoke pattern','CO pattern','Horn','Unclassified tone'];
  const correct=kind=>({T3:2,T4:3}[kind]||1);
  const mark=c=>c.named===null?'miss':Math.min(...c.ears)<-1e-6?'dim':'ok';
  const format=x=>x.toFixed(2).replace('-','−');
  const signed=x=>(x>0?'+':'')+format(x);
  const db=x=>signed(x)+' dB';
  const percent=x=>(x*100).toFixed(1)+'%';
  const timing=ms=>ms===null?'Never':ms<1000?ms.toFixed(1)+' ms':(ms/1000).toFixed(3)+' s';
  const label=c=>names[c.kind]+' · '+c.room.split('_').pop()+' · '+db(c.snr);
  const num=i=>String(i).padStart(3,'0');
  const buttons=[],picks=document.querySelectorAll('.shortcuts button');
  const interactive=['play','restart','jump','scrub'];
  let book,request,item,levels,decoder,copyTimer;
  const player=new EarshotPlayer((t,playing)=>{
    const block=Math.min(book.blocks-1,Math.floor(t/.006));
    let state=0;
    for (const [at,code] of item.spans) {
      if(block<at)break;
      state=code;
    }
    $('scrub').value=block;
    $('scrub').setAttribute('aria-valuetext',t.toFixed(3)+' s, '+codes[state]);
    write('state',codes[state]);
    write('pos',t.toFixed(3)+' s');
    write('play',playing?'Ⅱ Pause':'▶ Play');
    $('cursor').style.left=100*t/player.duration+'%';
  },.15);

  function graph(){
    const canvas=$('signal'),rect=canvas.getBoundingClientRect(),scale=Math.min(2,devicePixelRatio||1);
    const width=canvas.width=Math.round(rect.width*scale),height=canvas.height=Math.round(rect.height*scale);
    if(!item||!width||!height)return;
    const ctx=canvas.getContext('2d'),x=i=>i*width/book.blocks;
    function draw(bars,at,color) {
      ctx.fillStyle='#ffffff36';
      ctx.fillRect(0,at-1,width,1);
      if(!bars)return;
      const col=width*10/book.blocks;
      ctx.fillStyle=color;
      bars.forEach((bar,i)=>{
        const h=bar*.00185*height;
        if(h>.2)ctx.fillRect(i*col,at-h,Math.max(1,col*.78),2*h);
      });
    }
    draw(item.cue,.235*height,'#ff9463');
    draw(levels,.765*height,'#baffde');
    ctx.fillStyle='#ffffff1c';ctx.fillRect(0,.465*height,width,.07*height);
    item.spans.forEach(([a,code],i)=>{
      if(!code)return;
      ctx.fillStyle=code===correct(item.kind)?'#baffde':'#ff9463';
      ctx.fillRect(x(a),.465*height,x((item.spans[i+1]?.[0]??book.blocks)-a),.07*height);
    });
  }

  function envelope(a){
    const bars=new Float32Array(Math.ceil(book.blocks/10));
    for(let i=0;i<a.length;i+=192) {
      let e=0;
      for(let j=i;j<i+192;j++)e+=a[j]*a[j];
      const k=Math.floor(i/1920);
      bars[k]=Math.max(bars[k],Math.sqrt(e/192));
    }
    const peak=Math.max(1e-8,...bars);
    return bars.map(x=>x*100/peak);
  }

  async function open(c,signal){
    const response=await fetch('audio/warnings/'+num(c.id)+'.mp3',{signal});
    if(!response.ok)throw Error('This recording is unavailable.');
    const bytes=await response.arrayBuffer();
    if(!crypto.subtle)throw Error('Open over HTTPS or localhost to check the recording.');
    const digest=await crypto.subtle.digest('SHA-256',bytes);
    const hash=Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
    if(hash!==c.mp3)throw Error('The recording failed its integrity check.');
    if(signal.aborted)return;
    const n=book.samples,rate=book.rate;
    decoder??=new OfflineAudioContext(2,1,rate);
    const audio=await decoder.decodeAudioData(bytes);
    // Some decoders expose LAME delay and padding, with or without the
    // Xing frame. Only accept these exact shapes from this checked encoder.
    const extra=audio.length-2*n-book.gap;
    const padding=({0:0,1152:1105,1728:1681})[extra];
    if(audio.numberOfChannels!==2||padding===undefined||audio.sampleRate!==rate)
      throw Error('This browser decoded an unexpected number of samples.');
    const left=audio.getChannelData(0),right=audio.getChannelData(1);
    return [padding,padding+n+book.gap].map(at=>{
      const a=new Float32Array(n*2);
      for(let i=0;i<n;i++){
        a[2*i]=left[at+i];a[2*i+1]=right[at+i];
      }
      return a;
    });
  }

  function describe(c){
    const status=mark(c),scene=c.room.split('_').pop();
    write('trial','Trial '+num(c.id)+' · '+scene);
    write('snr',db(c.snr));
    write('result',names[c.kind]);
    write('subtitle',c.named===null?'It opened briefly for a tone. It never recognized the four-beep pattern.':
      c.opened<c.named?'Sound passed through before the pattern had a name.':
      'The detector named the warning as it opened the room.');
    write('code',c.kind==='T4'?'CO pattern':c.kind==='T3'?'Smoke pattern':'Siren');
    write('which','Trial '+num(c.id)+' · '+label(c));
    write('verdict',status==='miss'?'Never named.':status==='dim'?'Named but quieter.':'Named and passed.');
    write('opened',timing(c.opened));write('named',timing(c.named));
    write('delta',db(c.delta));
    write('ears',signed(c.ears[0])+' / '+db(c.ears[1]));
    write('projection',db(c.projection));
    write('energy',percent(c.settled));write('early',percent(c.first));
    write('explain','With the extra gain off, the room changed by '+db(c.unity)+'. '+
      (status==='ok'?'Both ears reached at least the input level with the gain on.':
       'Even with extra gain, some sound was lost.'));
    write('hash','Input PCM SHA-256 '+c.original+' · Output PCM SHA-256 '+c.output+' · MP3 SHA-256 '+c.mp3);
  }

  function error(e){
    write('error',e.message+' Choose another trial or reload.');
    $('error').hidden=false;
    $('desk').setAttribute('aria-busy','false');
  }
  async function choose(id,link=true){
    if(!book||!Number.isInteger(id)||id<1||id>book.cases.length) {
      $('number').value=item?.id??407;return;
    }
    request?.abort();
    const {signal}=request=new AbortController();
    player.clear();
    clearTimeout(copyTimer);write('copy','Copy trial link');
    $('desk').setAttribute('aria-busy','true');
    $('error').hidden=true;levels=null;
    for(const key of interactive)$(key).disabled=true;
    write('state','Loading…');write('pos','0.000 s');write('play','▶ Play');
    $('cursor').style.left='0%';$('scrub').value=0;
    if(item){
      const previous=buttons[item.id-1];
      set(previous,false);previous.tabIndex=-1;
    }
    item=book.cases[id-1];
    const button=buttons[id-1];
    set(button,true);button.tabIndex=0;
    for(const p of picks)set(p,+p.dataset.case===id);
    $('number').value=id;
    $('prev').disabled=id===1;$('next').disabled=id===book.cases.length;
    if(link){
      const url=new URL(location.href);
      url.searchParams.set('case',id);
      history.replaceState(null,'',url);
    }
    describe(item);graph();
    try{
      const tracks=await open(item,signal);
      if(signal.aborted)return;
      levels=envelope(tracks[1]);graph();
      player.set(tracks,player.channel,book.rate);
      for(const key of interactive)$(key).disabled=false;
    }catch(e){if(!signal.aborted){write('state','No audio');error(e)}}
    finally{if(!signal.aborted)$('desk').setAttribute('aria-busy','false')}
  }

  function buildGrid(){
    const fragment=document.createDocumentFragment();
    for(const [kind,name] of Object.entries(names)){
      const row=document.createElement('div'),title=document.createElement('b'),marks=document.createElement('div');
      row.className='maprow';title.textContent=name;marks.className='choices';
      for(const c of book.cases.filter(x=>x.kind===kind)){
        const b=document.createElement('button');
        b.className=mark(c);b.tabIndex=-1;set(b,false);
        b.title='Trial '+c.id+', '+label(c)+', '+({miss:'missed',dim:'quieter',ok:'named and passed'})[b.className];
        b.setAttribute('aria-label',b.title);
        b.addEventListener('click',()=>choose(c.id));
        b.addEventListener('keydown',event=>{
          const columns=getComputedStyle(marks).gridTemplateColumns.split(' ').length;
          const move={ArrowLeft:-1,ArrowRight:1,ArrowDown:columns,ArrowUp:-columns,Home:1-c.id,End:500-c.id}[event.key];
          if(move===undefined)return;
          event.preventDefault();
          if(!buttons[c.id+move-1])return;
          choose(c.id+move);buttons[c.id+move-1].focus();
        });
        marks.append(b);buttons.push(b);
      }
      row.append(title,marks);fragment.append(row);
    }
    $('map').replaceChildren(fragment);
  }

  $('play').onclick=()=>player.playing?player.pause():player.play().catch(error);
  $('restart').onclick=()=>player.seek(0);
  $('jump').onclick=()=>player.seek(Math.max(0,item.onset/book.rate+item.opened/1000-.006));
  $('scrub').oninput=()=>player.seek(+$('scrub').value*.006);
  $('volume').oninput=()=>{
    player.volume=+$('volume').value/100;player.select(player.channel);write('vol',$('volume').value+'%');
  };
  for(const [i,id] of ['input','output'].entries())$(id).onclick=()=>{
    player.select(i);set($('input'),i===0);set($('output'),i===1);
  };
  $('prev').onclick=()=>choose(item?.id-1);
  $('next').onclick=()=>choose(item?.id+1);
  $('number').onchange=()=>choose($('number').valueAsNumber);
  $('number').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
  for(const e of picks)e.onclick=()=>choose(+e.dataset.case);
  $('copy').onclick=async()=>{
    const url=new URL(location.href);
    url.searchParams.set('case',item.id);url.hash='recording';
    try{await navigator.clipboard.writeText(url.href);write('copy','Link copied')}
    catch{history.replaceState(null,'',url);write('copy','Link in address bar')}
    clearTimeout(copyTimer);copyTimer=setTimeout(()=>write('copy','Copy trial link'),2500);
  };
  window.addEventListener('pagehide',e=>e.persisted?player.pause():player.release());
  new ResizeObserver(graph).observe($('signal'));
  (async()=>{
    const r=await fetch('audio/warnings/index.json');
    if(!r.ok)throw Error('The trial index is unavailable.');
    book=await r.json();
    if(book.rate!==16000||book.blocks!==1667||book.cases.length!==500||book.cases.some((c,i)=>c.id!==i+1))
      throw Error('Incomplete trial index.');
    buildGrid();
    const count=book.cases.filter(c=>!c.first).length;
    write('onset','In '+count+' of 500 trials, none of the first 100 milliseconds of warning energy reached a fully open path. Later sound can still be loud enough to lift the average.');
    const id=Number(new URL(location.href).searchParams.get('case'));
    await choose(book.cases[id-1]?.id??407,false);
  })().catch(error);
})();
