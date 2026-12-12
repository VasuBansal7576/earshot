/* The answer file stays behind an explicit reveal. Tap a tentative word
 * to compare exactly the same excerpt in the room and the selected mix. */
'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const put=(id,value)=>{$(id).textContent=value};
  function node(tag,text,cls){
    const e=document.createElement(tag);
    if(text!==undefined)e.textContent=text;
    if(cls)e.className=cls;
    return e;
  }
  const labels={room:'Room',fit:'Fit',speech:'Speech',front:'Front',combined:'Both'};
  const help={
    room:'Original room. Tapping a guess plays it twice.',
    fit:'The hearing profile, without a speech filter.',
    speech:'The speech model can keep more than one voice.',
    front:'A forward filter favors sounds straight ahead.',
    combined:'The forward filter feeds the speech model.'
  };
  const places={cafe:'Café',kitchen:'Kitchen',park:'Park',street:'Street',home_alone:'Home',talk_with_friend:'Friends'};
  const keys=Object.keys(labels);
  const flags={hit:'Hit',distractor:'Wrong choice',other:'Other text',none:'No words'};
  const phrases={
    hit:'Found the answer. Other words can still be wrong.',
    distractor:'Included a wrong choice. Check it against the reader.',
    other:'None of the three choices appeared in the guess.',
    none:'The recognizer returned no words we could show.'
  };
  const play=$('play'),seek=$('seek'),menu=$('case');
  const buttons=[...$('choices').querySelectorAll('button')];
  let data,index=0,key='speech',offset=0,decoder,pending=false,version=0,request,active=-1;
  const current=()=>data.clips[index];
  const track=()=>current().tracks[key];
  const channel=()=>keys.indexOf(key);
  const sec=x=>(x/1000).toFixed(2)+' s';
  function highlight(t){
    const j=t<0?-1:track().words.findIndex(w=>w.start<=t*1000&&w.end>t*1000);
    if(j===active)return;
    const list=$('tokens').children;
    if(active>=0)list[active]?.classList.remove('active');
    if(j>=0)list[j].classList.add('active');
    active=j;
  }
  function cursor(t,running){
    offset=t;
    seek.value=1000*t/(data.frames/data.rate);
    seek.setAttribute('aria-valuetext',t.toFixed(2)+' seconds');
    put('time',t.toFixed(1)+' s');
    if(!pending)play.textContent=running?'Ⅱ Pause':t?'▶ Resume':'▶ Play';
    highlight(running||t?t:-1);
  }
  const player=new EarshotPlayer(cursor,.32);
  const repeat=EarshotRepeat({
    tracks:()=>player.data&&[player.data[0],player.data[channel()]],
    first:'Room',second:labels[key],position:()=>player.time(),
    level:()=>player.volume,pause:()=>player.pause(),follow:highlight
  });
  function stop(){
    ++version;request?.abort();pending=false;
    player.pause();repeat.stop();
    $('deck').setAttribute('aria-busy','false');
    put('status','');
    play.textContent=offset?'▶ Resume':'▶ Play';
  }
  async function load(meta,signal){
    const raw=await EarshotAudio.recording(meta,signal);
    decoder??=new OfflineAudioContext(1,1,data.rate);
    const audio=await decoder.decodeAudioData(raw);
    if(audio.length!==data.frames||audio.sampleRate!==data.rate||audio.numberOfChannels!==1)
      throw Error('Wrong mono recording');
    const x=audio.getChannelData(0),out=new Float32Array(2*audio.length);
    for(let i=0;i<x.length;i++){
      const v=x[i]*meta.gain;
      if(!(Math.abs(v)<.451))throw Error('Unexpected level');
      out[2*i]=out[2*i+1]=v;
    }
    return out;
  }
  async function start(word){
    stop();
    const token=++version;
    try{
      pending=true;
      request=new AbortController();
      $('deck').setAttribute('aria-busy','true');
      play.textContent='Cancel';
      put('status',player.data?'':'Checking five recordings…');
      const loadAll=player.data?null:Promise.all(keys.map(k=>load(current().tracks[k],request.signal)));
      const [,tracks]=await Promise.all([player.activate(),loadAll]);
      if(token!==version||document.hidden)return;
      if(tracks){
        const time=offset;
        player.set(tracks,channel());
        player.seek(time);repeat.set(labels[key]);
      }
      pending=false;
      $('deck').setAttribute('aria-busy','false');
      put('status','');
      if(word){
        play.textContent=offset?'▶ Resume':'▶ Play';
        $('repeat').open=true;
        // Opening the phrase controls first moves them to the playhead.
        await Promise.resolve();
        if(token!==version||document.hidden)return;
        repeat.cue(Math.max(0,word.start/1000-.18),word.end/1000+.2);
      }else await player.play();
    }catch{
      if(token!==version)return;
      stop();put('status','Could not verify these recordings. Try Play again or download one FLAC.');
    }
  }
  function choose(mode){
    if(pending)stop();
    repeat.stop();key=mode;
    if(player.data){player.select(channel());repeat.set(labels[key])}
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.route===mode));
    const r=track(),row=current();
    active=-1;
    put('version',help[mode]);
    put('runtime',`${labels[mode]} took ${sec(r.decode_ms)} to decode inside QNX. The model had already loaded.`);
    $('file').href=r.path;
    $('tokens').replaceChildren();
    for(const word of r.words){
      const b=node('button',word.text);
      const wrong=word.matches.some(k=>k!==0);
      const correct=word.matches.includes(0);
      if(wrong||correct)b.dataset.ref=wrong?'wrong':'correct';
      const tag=wrong?'wrong choice':correct?'answer':'guess';
      b.setAttribute('aria-label',`${word.text}, ${tag} at ${sec(word.start)}. Replay this part twice.`);
      b.title=sec(word.start)+' – '+sec(word.end);
      b.onclick=()=>start(word);
      $('tokens').append(b);
    }
    if(!r.words.length)$('tokens').append(node('span','No words to select'));
    const title=node('strong',flags[r.label]+'. ',r.label==='distractor'?'wrong':'');
    $('result').replaceChildren(title,phrases[r.label]);
    put('heading',labels[key]+' · Machine guess');
    put('answer',`Answer · ${row.answers[0]}. Other choices · ${row.answers.slice(1).join(', ')}.`);
    if(player.playing||offset)highlight(offset);
  }
  function change(n,mode=key){
    stop();repeat.clear();player.clear();
    index=n;offset=0;active=-1;
    menu.value=String(index);
    const item=current();
    $('reference').open=false;
    const place=places[item.room.replace(/^scene_\d+_/,'')]||'Simulated room';
    $('reader').replaceChildren(node('span',item.reader),node('span',place+' · '+(index+1)+' / 24'));
    put('full-question',item.question);
    put('line','“'+item.lead+'…”');
    choose(mode);cursor(0,false);
  }
  function link(i,k,label){
    const a=node('a',label);
    a.href='#deck';
    a.onclick=e=>{
      e.preventDefault();
      change(i,k);
      menu.focus({preventScroll:true});
      $('deck').scrollIntoView({block:'start'});
    };
    return a;
  }
  function matches(mode,clips){
    const room=clips.room.label==='hit',speech=clips.speech.label==='hit';
    switch(mode){
      case 'speech':return !room&&speech;
      case 'room':return room&&!speech;
      case 'both':return room&&speech;
      case 'neither':return !room&&!speech;
      case 'wrong':return keys.some(k=>clips[k].label==='distractor');
      case 'none':return keys.some(k=>clips[k].label==='none');
      default:return true;
    }
  }
  function selection(){
    const mode=$('filter').value;
    const target=mode==='wrong'?'distractor':mode==='none'?'none':null;
    const box=$('questions');
    box.replaceChildren();
    data.clips.forEach((item,i)=>{
      if(!matches(mode,item.tracks))return;
      const k=target?keys.find(k=>item.tracks[k].label===target):mode==='room'?'room':'speech';
      box.append(link(i,k,`${i+1}. ${item.question} ↗`));
    });
    box.scrollTop=0;
    put('total',box.children.length?box.children.length+' of 24 questions':'No question fits this selection.');
  }
  function scores(){
    const counts=data.counts,pair=data.room_and_speech;
    const summary=`The model found ${counts.speech.hit} of 24 answers with Speech and ${counts.room.hit} in the room. Only Speech found ${pair.speech_only}. Only the room found ${pair.room_only}.`;
    put('summary',summary);
    $('bars').replaceChildren();
    for(const k of keys){
      const item=counts[k],block=node('div',undefined,'block');
      const row=node('div',undefined,'row');
      row.append(node('b',labels[k]),node('span',item.hit+' of 24'));
      const line=node('div',undefined,'stripe');
      line.setAttribute('aria-hidden','true');
      for(const tag of Object.keys(flags)){
        const portion=node('i');
        portion.style.width=item[tag]*100/24+'%';
        line.append(portion);
      }
      block.append(row,line,node('small',`${item.distractor} wrong · ${item.other} other · ${item.none} with no words`));
      $('bars').append(block);
    }
    const table=node('table');
    table.setAttribute('role','table');
    table.setAttribute('aria-label','Results for each question and processing choice');
    const head=table.createTHead(),body=table.createTBody(),tr=head.insertRow();
    head.setAttribute('role','rowgroup');body.setAttribute('role','rowgroup');
    tr.setAttribute('role','row');
    for(const label of ['Question',...Object.values(labels)]){
      const h=node('th',label);
      h.scope='col';h.setAttribute('role','columnheader');tr.append(h);
    }
    data.clips.forEach((row,i)=>{
      const r=body.insertRow(),h=node('th',(i+1)+'. '+row.question);
      r.setAttribute('role','row');
      h.scope='row';h.setAttribute('role','rowheader');r.append(h);
      for(const k of keys){
        const td=r.insertCell(),result=row.tracks[k].label;
        td.dataset.route=labels[k];td.setAttribute('role','cell');
        const a=link(i,k,flags[result]);
        a.className=result;
        a.setAttribute('aria-label',`${flags[result]} · ${labels[k]}, question ${i+1}`);
        td.append(a);
      }
    });
    $('table').replaceChildren(table);
    selection();
    const outro=data.release?
      'The model met the rule for an optional word lookup after stopping a private replay.':
      'The model missed the rule. Its guesses stay in this experiment.';
    put('decision',`${data.false_outputs} of the eight controls produced words. ${outro}`);
    const t=data.ms_median_max;
    put('timing',`Median decoding time for a six-second clip was ${sec(t.decode[0])} inside QNX. Loading took another ${sec(t.init[0])} per batch at the median. A full eight-clip request took ${sec(t.eight_clip_request[0])} at the median on the Mac.`);
    $('silence').replaceChildren();
    const controls={zero:'Silence',constant:'Quiet constant signal'};
    for(const r of data.controls){
      const label=controls[r.source]||r.source.replace(/tone-(\d+)/,'$1 Hz tone').replace('noise-','Noise sample ');
      const s=node('p');
      s.append(node('b',label+' · '),r.words.length?'“'+r.words.join(' ')+'”':'No words shown.');
      $('silence').append(s);
    }
    for(const id of ['decision','controls','findings'])$(id).hidden=false;
  }
  function validate(d){
    if(d.rate!==16000||d.frames!==95808||d.clips.length!==24||d.controls.length!==8)throw Error();
    for(const item of d.clips){
      for(const k of keys){
        const r=item.tracks[k];
        if(r.path!==`audio/lookup/${String(item.id).padStart(4,'0')}-${k}.flac`||
          !Number.isInteger(item.id)||item.id<30||item.id>199||!/^[0-9a-f]{64}$/.test(r.sha256)||
          !Number.isSafeInteger(r.bytes)||r.bytes<1||r.bytes>400000||!(r.gain>0&&Number.isFinite(r.gain))||
          !Object.hasOwn(flags,r.label)||r.words.length>96)throw Error();
        for(const w of r.words){
          if(!(Number.isSafeInteger(w.start)&&w.start>=0&&w.start<w.end&&
            Number.isSafeInteger(w.end)&&w.end<=5988&&w.text.length<=64&&Array.isArray(w.matches)))throw Error();
        }
      }
    }
  }
  $('show').onclick=async()=>{
    $('show').disabled=true;put('error','Loading the recorded guesses…');
    try{
      const response=await fetch('listen/lookup.json');
      if(!response.ok)throw Error();
      const source=await response.json();
      validate(source);
      data=source;
      menu.replaceChildren(...data.clips.map((item,i)=>new Option((i+1)+'. '+item.question,String(i))));
      $('deck').hidden=false;
      change(0);
      scores();
      $('gate').hidden=true;
      menu.focus({preventScroll:true});
      if(menu.getBoundingClientRect().top<0)menu.scrollIntoView({block:'center'});
    }catch{
      $('deck').hidden=true;$('show').disabled=false;
      put('error','The word records are unavailable. Reopen through the listening room server or try again.');
    }
  };
  for(const b of buttons)b.onclick=()=>choose(b.dataset.route);
  menu.onchange=()=>change(+menu.value);
  $('filter').onchange=selection;
  $('previous').onclick=()=>change((index+23)%24);
  $('next').onclick=()=>change((index+1)%24);
  play.onclick=()=>pending||player.playing?stop():start();
  seek.oninput=()=>{
    repeat.stop();
    const selected=+seek.value/1000*data.frames/data.rate;
    if(player.data)player.seek(selected);
    else cursor(selected,false);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&data)stop()});
  window.addEventListener('pagehide',()=>{
    if(data)stop();
    repeat.clear();player.clear();decoder=null;
  });
})();
