/* One AudioContext clock for the two rooms and all five treatments.
   Only the prepared, level-matched recordings enter the player. */
'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const el=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n};
  const labels={room:'Room',fit:'Fit',speech:'Speech',front:'Front',combined:'Both'};
  const help={
    room:'The two original channels, before fitting or speech processing.',
    fit:'The hearing profile and limiter, with both speech models paused.',
    speech:'Voices from any direction. Listen for the other two speakers.',
    front:'Sounds from straight ahead, including noise from that direction.',
    combined:'First the forward filter, then the speech model. Check which voice comes through.'
  };
  const alert=['Selected mix','Siren','Three beeps','Four beeps','Horn','Tone','No monitor result'];
  const scenes=['with','without'],modes=Object.keys(labels);
  const group=(id,key)=>[...$(id).querySelectorAll('button[data-'+key+']')];
  const versions=group('versions','mode'),streets=group('streets','scene');
  const pretty=r=>(r.recipe==='cafe'?'Café ':'Friends ')+String(r.id).padStart(3,'0');
  const why={first:'first example',highest:'biggest gain',lowest:'biggest drop'};
  const fmt=(x,n=3)=>(x<0?'−':x>0?'+':'')+Math.abs(x).toFixed(n);
  const file=(data,tag,key)=>data.tracks[tag][key];
  const play=$('play'),seek=$('seek'),scene=$('scene');
  const text=(id,v)=>{if($(id).textContent!==v)$(id).textContent=v};
  const deck=$('deck'),plot=$('plot');
  let study,row,clip,method='speech',side='with',loading=false,offset=0;
  let decoder,controller,version=0;
  const selection=()=>scenes.indexOf(side)*modes.length+modes.indexOf(method);
  const player=new EarshotPlayer((t,running)=>{
    if(!loading)play.textContent=running?'Ⅱ Pause':t>0?'▶ Resume':'▶ Play';
    offset=t;
    if(study)cursor(t);
  },.3);
  function cursor(t){
    const frame=Math.min(study.frames-1,Math.round(16000*t));
    $('routes').style.setProperty('--at',100*frame/study.frames+'%');
    seek.value=1000*frame/study.frames;
    seek.setAttribute('aria-valuetext',t.toFixed(2)+' seconds');
    text('time',t.toFixed(1)+' s');
    if(method==='room'){
      text('position','Original audio · no guest decisions');
      return;
    }
    const spans=study.timing[row.id][side][method],code=spans.find(([end])=>end>frame)[1];
    text('position',code?alert[code]+' · room restored':'Selected mix · no override here');
  }
  function route(tag){
    const strip=$(tag+'-strip');
    strip.replaceChildren();
    strip.parentElement.classList.toggle('selected',tag===side);
    if(method==='room'){text(tag+'-span','—');return}
    let start=0,total=0;
    for(const [end,state] of study.timing[row.id][tag][method]){
      if(state){
        const marker=el('i','');
        marker.style.left=100*start/study.frames+'%';
        marker.style.width=100*(end-start)/study.frames+'%';
        strip.append(marker);
        total+=end-start;
      }
      start=end;
    }
    text(tag+'-span',(total/16000).toFixed(2)+' s');
  }
  function select(){
    if(!row)return;
    for(const b of streets)b.setAttribute('aria-pressed',String(side===b.dataset.scene));
    for(const b of versions)b.setAttribute('aria-pressed',String(method===b.dataset.mode));
    player.select(selection());
    text('guide',help[method]);
    const download=$('download');
    download.href=file(clip,side,method).path;
    download.setAttribute('aria-label','Download '+labels[method]+' '+side+' siren as FLAC');
    scenes.forEach(route);
    cursor(player.time()||offset);
  }
  function table(head){
    const grid=document.createElement('table'),header=grid.createTHead().insertRow();
    for(const col of head){
      const th=el('th',col);th.scope='col';header.append(th);
    }
    grid.createTBody();
    return grid;
  }
  function entry(tab,name){
    const line=tab.tBodies[0].insertRow(),head=el('th','');
    head.scope='row';head.append(name);line.append(head);
    return line;
  }
  function stop(){
    version++;
    controller?.abort();
    controller=null;loading=false;
    player.pause();
    deck.setAttribute('aria-busy','false');
    text('error','');
    play.textContent=offset?'▶ Resume':'▶ Play';
  }
  function change(){
    stop();player.clear();
    offset=0;row=study.rooms.find(r=>r.id===Number(scene.value));clip=study.clips[row.id];
    select();text('play','▶ Play');
    const scores=table(['Version','With siren','Without siren']);
    for(const key of modes){
      const line=entry(scores,labels[key]);
      for(const tag of scenes){
        const gain=file(clip,tag,key).gain;
        line.insertCell().append(row[tag].scores[key].toFixed(3),el('small',fmt(20*Math.log10(gain),1)+' dB'));
      }
    }
    $('values').replaceChildren(scores);
  }
  async function decode(entry,rms,signal){
    const bytes=await EarshotAudio.recording(entry,signal);
    decoder??=new OfflineAudioContext(2,1,16000);
    const x=await decoder.decodeAudioData(bytes);
    if(x.length!==study.frames||x.sampleRate!==16000||x.numberOfChannels!==2)throw Error('Shape');
    const a=x.getChannelData(0),b=x.getChannelData(1),out=new Float32Array(2*x.length);
    let sum=0;
    for(let j=0;j<x.length;j++){
      if(!(Math.max(Math.abs(a[j]),Math.abs(b[j]))<.491))throw Error('Peak');
      out[2*j]=a[j];out[2*j+1]=b[j];
      sum+=a[j]**2+b[j]**2;
    }
    if(Math.abs(Math.sqrt(sum/out.length)-rms)>1e-6)throw Error('Gain');
    return out;
  }
  document.addEventListener('play-subset',stop);
  async function start(){
    document.dispatchEvent(new Event('play-main'));
    const token=++version;
    try{
      loading=true;deck.setAttribute('aria-busy','true');text('play','Cancel');
      text('error',player.data?'':'Checking ten recordings…');
      controller=new AbortController();
      const files=scenes.flatMap(s=>modes.map(k=>file(clip,s,k)));
      const load=player.data?null:Promise.all(files.map(f=>decode(f,clip.rms,controller.signal)));
      const [,tracks]=await Promise.all([player.activate(),load]);
      if(token!==version||document.hidden)return;
      if(tracks){
        const wanted=offset;
        player.set(tracks,selection());
        player.seek(wanted);
      }
      loading=false;deck.setAttribute('aria-busy','false');text('error','');
      await player.play();
    }catch{
      if(token!==version)return;
      stop();text('error','Could not check all ten tracks. Try Play again or download one FLAC.');
    }
  }
  player.addEventListener('ended',()=>{
    if($('compare').checked&&!document.hidden){
      side=side==='with'?'without':'with';
      select();start();
    }
  });
  play.onclick=()=>loading||player.playing?stop():start();
  seek.oninput=()=>{
    offset=Number(seek.value)*study.frames/16000000;
    if(player.data)player.seek(offset);
    else cursor(offset);
  };
  for(const b of versions)b.onclick=()=>{method=b.dataset.mode;select()};
  for(const b of streets)b.onclick=()=>{side=b.dataset.scene;select()};
  scene.onchange=change;
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
  window.addEventListener('pagehide',e=>{
    stop();player.clear();decoder=null;
    if(!e.persisted)player.release();
  });
  window.addEventListener('pageshow',e=>{if(e.persisted&&study)change()});

  // Same scale on both axes. A point above the diagonal shifted in
  // favour of the chosen filter when the siren was removed.
  const point=$('point');
  function svg(type,props,txt=''){
    const n=document.createElementNS('http://www.w3.org/2000/svg',type);
    for(const [k,v] of Object.entries(props))n.setAttribute(k,String(v));
    n.textContent=txt;plot.append(n);return n;
  }
  function chart(){
    const key=$('method').value,subset=$('group').value,group=study.groups[subset];
    const rows=study.rooms.filter(r=>subset==='all'||r.recipe===subset);
    const label=key==='combined'?'Both filters':'Front alone';
    const diff=(r,t)=>r[t].scores[key]-r[t].scores.speech;
    const scale=Math.ceil(20*Math.max(.05,...rows.flatMap(r=>scenes.map(t=>Math.abs(diff(r,t))))))/20;
    const x=v=>216+149*v/scale,y=v=>172-149*v/scale;
    plot.replaceChildren();
    const line=(a,b,c,d,cls)=>svg('line',{x1:a,y1:b,x2:c,y2:d,class:cls});
    for(const v of [-scale,0,scale]){
      line(x(v),y(-scale),x(v),y(scale),v?'gridline':'axis');
      line(x(-scale),y(v),x(scale),y(v),v?'gridline':'axis');
      svg('text',{x:x(v),y:342,'text-anchor':'middle'},v?fmt(v,2):'0');
      svg('text',{x:54,y:y(v)+4,'text-anchor':'end'},v?fmt(v,2):'0');
    }
    line(x(-scale),y(-scale),x(scale),y(scale),'balanced');
    const points=new Map(),prev=point.value;
    const grid=table(['Room','With siren','Without siren']);
    point.replaceChildren();
    for(const r of rows){
      const a=diff(r,'with'),b=diff(r,'without');
      const mark=svg('circle',{cx:x(a),cy:y(b),r:4.7,fill:b>a?'#006150':'#a43f12',
                               'fill-opacity':.82,stroke:'#f7f5ee','stroke-width':.8});
      const button=el('button',pretty(r)),tr=entry(grid,button);
      tr.insertCell().textContent=fmt(a);tr.insertCell().textContent=fmt(b);
      point.add(new Option(pretty(r),r.id));
      points.set(String(r.id),{r,a,b,mark,button});
      button.onclick=()=>{
        point.value=String(r.id);pick();
        point.focus({preventScroll:true});plot.scrollIntoView({block:'center'});
      };
    }
    $('table').replaceChildren(grid);
    const ring=svg('circle',{r:10,class:'highlight','pointer-events':'none'});
    function pick(){
      const {r,a,b}=points.get(point.value);
      for(const p of points.values())p.button.setAttribute('aria-current',String(p.r===r));
      ring.setAttribute('cx',x(a));ring.setAttribute('cy',y(b));
      text('readout',pretty(r)+' · '+fmt(a)+' with, '+fmt(b)+' without.');
      $('hear').hidden=!r.why.length;
      $('hear').onclick=()=>{
        scene.value=String(r.id);method=key;change();
        play.focus({preventScroll:true});
      };
    }
    if(points.has(prev))point.value=prev;
    point.onchange=pick;point.disabled=false;pick();
    plot.onclick=e=>{
      const local=new DOMPoint(e.clientX,e.clientY).matrixTransform(plot.getScreenCTM().inverse());
      let best=Infinity;
      for(const [id,p] of points){
        const d=Math.hypot(x(p.a)-local.x,y(p.b)-local.y);
        if(d<best){best=d;point.value=id}
      }
      pick();
    };
    const a=group.with[key],b=group.without[key],d=group.changes[key],count=rows.length;
    function show(title,v,w){
      const line=el('div',''),type=typeof v==='number'?'b':'span';
      line.append(el('span',title),el(type,v),el(type,w));$('counts').append(line);
    }
    text('result',label+' scored higher than speech alone in '+a.higher+' of '+count+
      ' rooms with the siren and '+b.higher+' without it.');
    $('counts').replaceChildren();
    show('Versus speech','With','Without');
    show('Higher',a.higher,b.higher);show('Tied',a.tied,b.tied);show('Lower',a.lower,b.lower);
    text('delta','The mean difference went from '+fmt(a.mean,4)+' to '+fmt(b.mean,4)+
      ' HASPI. The paired change was '+fmt(d.mean,4)+', with a 95% bootstrap interval from '+
      fmt(d.ci95[0],4)+' to '+fmt(d.ci95[1],4)+'.');
    const pct=tag=>(rows.reduce((s,r)=>s+r[tag].restored.speech+r[tag].restored[key],0)/(20*count)).toFixed(1)+'%';
    text('share','Across these two versions, the monitor restored the room for '+pct('with')+
      ' of the blocks with the siren and '+pct('without')+' without it. The diagonal marks equal differences. '+
      'Above it the selected filter gained ground. Select a point or choose a room to see both values.');
    plot.setAttribute('aria-label',label+' compared with speech alone in '+count+' rooms. '+
      d.higher+' shifted toward the selected filter without the siren, '+d.lower+' shifted away, '+d.tied+' tied. Values in the table.');
  }

  async function init(){
    streets.concat(versions).forEach(b=>b.disabled=true);
    const reply=await fetch('listen/passing.json');
    if(!reply.ok)throw Error();
    study=await reply.json();
    if(study.frames!==95826||study.rooms.length!==57||Object.keys(study.clips).length<2)throw Error();
    scene.replaceChildren();
    for(const r of study.rooms.filter(r=>r.why.length)){
      scene.add(new Option(pretty(r)+' · '+r.why.map(v=>why[v]).join(' / '),r.id));
    }
    change();chart();
    $('group').onchange=$('method').onchange=chart;
    streets.concat(versions,scene,play,seek).forEach(b=>b.disabled=false);
  }
  init().catch(()=>{deck.setAttribute('aria-busy','false');text('error','The comparison did not load. Open the listening room from the included launcher or reload this page.')});
})();
