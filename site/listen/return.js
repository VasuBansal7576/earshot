'use strict';
(()=>{
  const $=id=>document.getElementById(id);
  const all=css=>[...document.querySelectorAll(css)];
  const put=(id,s)=>{if($(id).textContent!==s)$(id).textContent=s};
  const node=(name,value)=>{const n=document.createElement(name);n.textContent=value;return n};
  const signed=x=>x==null?'—':(x>0?'+':'')+x.toFixed(2);
  const player=new EarshotPlayer(tick,.2);
  const buttons=all('#attempt button'), play=$('play'), line=$('line'), pair=$('pair');
  const skip=$('jump'),seek=$('seek');
  let study,group,selected,order,heard,visible=false,boot=0,kind=0,pending=null,whole=false;
  let timeline=0,sequence=0;
  const idx=()=>order[boot]*2+kind;
  const mb=()=>Math.ceil(group.reduce((n,b)=>n+b.bytes,0)/1e6);
  const label=i=>i===0?'A':'B';
  function question(){
    const ready=!!(heard[0]&&heard[1]);
    for(const b of buttons)b.disabled=!ready;
    if(!visible&&!pending){
      put('status',ready?'Switch once more or choose below.':
        heard.some(Boolean)?'Now play the restart in version '+label(heard[0]?1:0)+'.':
        'Play both restarts before revealing the methods.');
    }
  }
  function tick(t,playing){
    timeline=t;
    seek.value=Math.round(t*1000);
    const clock=t.toFixed(2)+' s';
    put('position',clock);
    seek.setAttribute('aria-valuetext',clock);
    $('cursor').style.left=t*100/6+'%';
    if(!pending)play.textContent=playing?'Pause':t?'▶ Resume':'▶ Play';
    if(playing&&!visible&&kind===0&&!heard[boot]){
      heard[boot]=true;question();
    }
  }
  function wave(data){
    const c=$('wave'),g=c.getContext('2d');
    g.clearRect(0,0,c.width,c.height);
    if(!data)return;
    g.fillStyle='#8bb1b8';
    // A shared envelope keeps the time reference steady while the audio changes.
    for(let i=0;i<450;i++){
      let y=0;
      for(const track of data)for(let j=Math.floor(i*track.length/450);j<(i+1)*track.length/450;j++)
        y=Math.max(y,Math.abs(track[j]));
      const h=Math.max(1,Math.sqrt(y)*70);
      g.fillRect(2*i,c.height/2-h,1.6,2*h);
    }
  }
  function choose(){
    for(const [id,which] of [['versions',boot],['conditions',kind]]){
      all('#'+id+' button').forEach((n,i)=>n.setAttribute('aria-pressed',String(which===i)));
    }
    if(player.data)player.select(idx());
    $('mark').classList.toggle('faint',kind===1);
    put('aim',(kind===1?'Reference for ':'Restart near ')+(selected.tick*.006).toFixed(1)+' s');
  }
  function stop(){
    ++sequence;
    pending?.abort();pending=null;
    player.pause();
    $('deck').setAttribute('aria-busy','false');
    play.disabled=false;
  }
  function shuffle(){
    stop();
    const bit=crypto.getRandomValues(new Uint8Array(1))[0]&1;
    order=[bit,bit^1];heard=[false,false];visible=false;
    boot=kind=0;
    $('reveal').hidden=true;$('attempt').hidden=false;
    $('facts').replaceChildren();put('choice','');
    choose();question();
    if(player.data)player.seek(0,$('slow').checked ? .5 : 1);
    tick(0,false);
  }
  function change(event=true){
    stop();player.clear();wave();
    selected=study.cases.find(x=>x.name===line.value);
    group=Number(pair.value)===0?[study.boots[0],study.boots[1]]:[study.boots[3],study.boots[2]];
    $('mark').style.left=selected.tick/10+'%';
    if(event){
      const url=new URL(location.href);
      url.searchParams.set('take',selected.name);url.searchParams.set('test',String(+pair.value+1));
      url.hash='listen';
      try{history.replaceState(null,'',url)}catch{}
    }
    whole=false;shuffle();
    play.disabled=seek.disabled=skip.disabled=false;
  }
  async function listen(from){
    if(pending)return;
    if(player.playing&&from===null){player.pause();return}
    const id=++sequence;
    const job=pending=new AbortController();
    const at=from??timeline;
    const acquiring=!player.data;
    const confirmed=whole;
    if(acquiring){
      put('status','Checking the recordings against the two QNX archives…');
      $('deck').setAttribute('aria-busy','true');play.disabled=skip.disabled=seek.disabled=true;
      play.textContent='Loading…';
    }
    try{
      const [,data]=await Promise.all([player.activate(),
        acquiring?ReturnAudio.load(group,selected,job.signal,confirmed):null]);
      if(sequence!==id||document.hidden)return;
      if(data){player.set(data,idx());wave(data)}
      player.seek(at,$('slow').checked ? .5 : 1);
      await player.play();
      if(sequence!==id)return;
      whole=false;pending=null;question();
    }catch(error){
      if(id!==sequence)return;
      job.abort();player.clear();wave();
      whole=!!error.whole;
      put('status',whole?'This host needs two full downloads. Choose Load '+mb()+' MB to continue.':
        'No audio played. Check your connection and try again. '+error.message);
    }finally{
      if(sequence===id){
        pending=null;
        $('deck').setAttribute('aria-busy','false');
        play.disabled=seek.disabled=skip.disabled=false;
        if(whole){play.textContent='Load '+mb()+' MB';skip.disabled=true}
        else play.textContent=player.playing?'Pause':timeline?'▶ Resume':'▶ Play';
      }
    }
  }
  function answer(i){
    if(!heard.every(Boolean))return;
    visible=true;$('attempt').hidden=true;$('reveal').hidden=false;
    const lines=order.map((v,j)=>{
      const b=group[v],r=b.clips[selected.name],s=b.clips[r.reference];
      const labelMethod=v===0?'Fresh start':r.replay?.ok?'Recovered state':'Recovery attempted';
      const block=node('div','');
      block.append(node('b',label(j)+' · '+labelMethod));
      const delay=r.delay==null?'No main return verified':Math.round(r.delay)+' ms to main';
      block.append(node('span',delay+(r.replay?.ok?' · '+r.replay.steps+' blocks replayed internally':'')));
      const diff=s.db==null||r.db==null?null:r.db-s.db;
      block.append(node('span',signed(diff)+' dB vs its own uninterrupted take'));
      const w=r.window;
      if(w?.largest!=null){
        const where=w.largest<w.start?'before the handoff':w.largest<=w.main?'during handoff':'after the return';
        const sec=w.largest*.006;
        block.append(node('span',w.different_after===0?
          'All samples matched after the first block back.':
          w.different_after+' of '+(999-w.main)+' later blocks differed from the uninterrupted take.'));
        const replay=node('button','Largest difference · '+sec.toFixed(2)+' s ↗');
        replay.className='underlined';
        replay.setAttribute('aria-label','Play version '+label(j)+' near its largest difference at '+sec.toFixed(3)+' seconds');
        replay.onclick=()=>{
          if(pending)return;
          boot=j;kind=0;choose();
          put('status','Version '+label(j)+' · Largest difference '+where+', at '+sec.toFixed(3)+
            ' s. Switch to No restart to compare.');
          listen(Math.max(0,sec-.42));
          play.focus({preventScroll:true});
          $('deck').scrollIntoView({block:'nearest'});
        };
        block.append(replay);
      }
      $('facts').append(block);
      return 'Version '+label(j)+(v===0?' started fresh.':r.replay?.ok?' restored its context.':' attempted recovery.');
    });
    put('choice',(i<2?'You picked '+label(i)+'. ':'Hard to tell. ')+lines.join(' '));
    put('status','Positive dB means a closer match to the supplied voice. Your judgment can differ.');
    $('again').focus({preventScroll:true});
  }
  function describe(){
    const rows=study.cases.filter(c=>!c.example);
    const scores=study.pairs.map(p=>p.differences);
    const common=study.pairs.map(p=>p.positive+' of 12');
    const avg=study.pairs.map(p=>signed(p.stats.median)+' dB');
    put('result','Recovery improved the paired score for '+common[0]+' readers in the first test and '+common[1]+
      ' in the second. The median changes were '+avg[0]+' and '+avg[1]+'.');
    const bound=Math.max(1,...scores.flatMap(d=>Object.values(d).map(Math.abs)));
    for(const c of rows){
      const box=node('div','');box.className='datum';
      const ruler=node('span','');ruler.className='axis';ruler.setAttribute('aria-hidden','true');
      box.append(node('span',c.reader),ruler);
      for(const [j,d] of scores.entries()){
        const x=d[c.name];
        if(Number.isFinite(x)){
          const dot=node('i','');
          dot.style.left=(50+45*x/bound)+'%';
          ruler.append(dot);
        }
        const b=node('button',signed(x));
        b.setAttribute('aria-label','Hear reader '+c.reader+', test '+(j+1)+', change '+signed(x)+' decibels');
        b.onclick=()=>{pair.value=j;line.value=c.name;change();play.focus({preventScroll:true});$('listen').scrollIntoView()};
        box.append(b);
      }
      $('dots').append(box);
    }
    for(const b of study.boots){
      const r=b.metrics,box=node('div','');
      box.append(node('h3','Boot '+b.id+' · '+(b.enabled?'Recovery':'Fresh start')));
      const info=node('dl','');
      const median=r.backup.n?r.backup.median+' blocks':'—';
      for(const [name,value] of [['Median on backup',median],
        ['Median return',r.time_to_main.n?r.time_to_main.median.toFixed(1)+' ms':'—'],
        ['Longest return',r.time_to_main.n?r.time_to_main.hi.toFixed(1)+' ms':'—'],
        ['Gaps over 12 ms',r.late],['Held ticks',r.held],['Silent blocks',r.zero]]){
        const row=node('div','');row.append(node('dt',name),node('dd',value));info.append(row);
      }
      box.append(info);$('ledger').append(box);
      const link=node('a','Boot '+b.id+' · '+(b.bytes/1e6).toFixed(1)+' MB ↓');
      link.href=b.path;link.download='';$('archives').append(link);
    }
    const sum=field=>study.boots.reduce((n,b)=>n+b.metrics[field],0);
    put('limits',sum('verified')+' of 84 replacements confirmed. '+sum('restored')+' of 42 recovery attempts restored the saved state. '+
      (study.listening?'Both comparisons met our threshold for further listening.':'The comparison missed at least one target for further listening.')+
      ' The regular worker still starts fresh.');
  }
  all('#versions button').forEach((b,i)=>b.onclick=()=>{if(study){boot=i;choose()}});
  all('#conditions button').forEach((b,i)=>b.onclick=()=>{if(study){kind=i;choose()}});
  buttons.forEach((b,i)=>b.onclick=()=>answer(i));
  $('again').onclick=()=>{shuffle();play.focus({preventScroll:true})};
  play.onclick=()=>listen(null);
  skip.onclick=()=>listen(Math.max(0,selected.tick*.006-.45));
  $('slow').onchange=()=>{if(player.data)player.seek(player.time(),$('slow').checked ? .5 : 1)};
  seek.oninput=()=>{
    const at=Number(seek.value)/1000;
    if(player.data)player.seek(at);else tick(at,false);
  };
  line.onchange=pair.onchange=change;
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&pending){stop();question();tick(timeline,false);skip.disabled=seek.disabled=false}});
  window.addEventListener('pagehide',()=>{pending?.abort();player.clear()});
  ReturnAudio.index(document.querySelector('main').dataset.proof).then(r=>{
    study=r;line.replaceChildren();
    for(const x of study.cases){
      const volume=x.db===0?'Equal':x.db<0?'Quieter':'Louder';
      line.add(new Option(x.reader+' · '+volume+' · '+(x.tick*.006).toFixed(1)+' s',x.name));
    }
    line.disabled=pair.disabled=false;
    const params=new URL(location.href).searchParams;
    const item=study.cases.find(c=>c.name===params.get('take'));
    if(item){
      line.value=item.name;
      if(params.get('test')==='2')pair.value='1';
    }
    describe();change(false);
  }).catch(e=>{
    $('deck').setAttribute('aria-busy','false');
    put('status','The study could not be verified. '+e.message);
  });
})();
