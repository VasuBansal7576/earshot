/* Render measured observations independently of simulated packet replay. */
'use strict';
(()=>{
  const el=id=>document.getElementById(id);
  const players={default:'30 ms',short:'120 ms',reserve:'480 ms',deep:'720 ms'};
  const runLabels={soak:'Mixed use',quiet:'Original',fresh:'Fresh build',arm:'Arm engine'};
  const variants={short:'120 ms',reserve:'480 ms',deep:'720 ms',gradual:'Gradual'};
  const names=Object.keys(players);
  const number=(x,n=3)=>x.toLocaleString('en-US',{maximumFractionDigits:n});
  const ms=x=>number(x)+' ms';
  const count=(n,noun)=>number(n)+' '+noun+(n===1?'':'s');
  const list=arr=>new Intl.ListFormat('en-US').format(arr);
  const node=(tag,text,cls)=>{
    const e=document.createElement(tag);
    if(text!==undefined)e.textContent=text;
    if(cls)e.className=cls;
    return e;
  };
  function table(id,caption,head,rows){
    const wide=head.length>3;
    const t=node('table',undefined,wide?'wide':'compact');
    t.setAttribute('aria-label',caption);
    t.setAttribute('role','table');
    function row(group,values,header){
      const tr=group.insertRow();
      tr.setAttribute('role','row');
      values.forEach((val,i)=>{
        const cell=node(header||!i?'th':'td',typeof val==='boolean'?val?'Pass':'Fail':val);
        if(!header && typeof val==='boolean')cell.className=val?'pass':'fail';
        if(header||!i)cell.scope=header?'col':'row';
        cell.setAttribute('role',header?'columnheader':!i?'rowheader':'cell');
        if(!header && i)cell.dataset.label=head[i];
        tr.append(cell);
      });
    }
    const th=t.createTHead(),body=t.createTBody();
    th.setAttribute('role','rowgroup');body.setAttribute('role','rowgroup');
    row(th,head,true);rows.forEach(r=>row(body,r,false));
    el(id).replaceChildren(t);
  }
  function raster(data){
    const svg=el('raster'),slider=el('window'),rows=data.segments;
    const highest=Math.max(...rows.map(r=>r.maxUs));
    const total=r=>r.players.reduce((n,v)=>n+v[1],0);
    const maxIndex=measure=>rows.reduce((best,r,i)=>measure(r)>measure(rows[best])?i:best,0);
    const gap=maxIndex(r=>r.maxUs),wait=maxIndex(total);
    const waited=rows.flatMap((r,i)=>total(r)?[i]:[]);
    function rect(x,y,width,height,color){
      const r=document.createElementNS('http://www.w3.org/2000/svg','rect');
      for(const [k,v] of Object.entries({x,y,width,height,fill:color}))r.setAttribute(k,v);
      svg.append(r);
      return r;
    }
    for(let i=0;i<4;i++)rect(0,98+34*i,1005,21,'#34515b');
    rows.forEach((r,i)=>{
      const height=82*r.maxUs/highest;
      rect(i*5,85-height,4,height,'#baffde');
      r.players.forEach(([n,frames],j)=>{
        if(n||frames)rect(i*5,98+34*j,5,21,'#ff9463');
      });
    });
    const marker=rect(0,0,3,230,'white');
    const time=x=>Math.floor(x/2)+':'+(x%2?'30':'00');
    function select(i){
      const row=rows[i];
      const range=i===200?'Tail · 1.536 s':time(i)+' – '+time(i+1);
      slider.value=String(i);
      slider.setAttribute('aria-valuetext',range);
      marker.setAttribute('x',i*5+1);
      el('period').textContent=range;
      const active=row.players.flatMap(([stops,frames],j)=>
        stops||frames?[players[names[j]]+' queue · '+ms(frames/16)+' waiting']:[]);
      const s=active.length?active.join(' / ')+'.':'No player reported a wait here.';
      el('selected').textContent=`Longest arrival gap of ${ms(row.maxUs/1000)}. ${count(row.over,'gap')} over 12 ms. ${s}`;
    }
    svg.addEventListener('click',e=>{
      const d=svg.getBoundingClientRect();
      select(Math.max(0,Math.min(200,Math.floor(201*(e.clientX-d.left)/d.width))));
    });
    slider.oninput=()=>select(+slider.value);
    el('largest').onclick=()=>select(gap);
    el('waiting').onclick=()=>select(wait);
    el('next').onclick=()=>select(waited.find(n=>n>+slider.value)??waited[0]);
    el('largest').disabled=slider.disabled=false;
    el('next').disabled=el('waiting').disabled=!waited.length;
    select(waited.length?wait:gap);
  }
  function browser(live){
    const v=live.monitors;
    const reserve=v.reserve;
    const status=live.passed.reserve?'passed':'failed';
    el('verdict').textContent=`The 480 ms queue ${status} the full test. It started after ${ms(reserve.startup_ms)} and reported ${count(reserve.stops,'stop')} during playback.`;
    const f=live.faults;
    el('requests').textContent=`We confirmed ${number(f.kill||0)} model kills, ${number(f.hang||0)} pauses, ${number(f.loud_attack||0)} loud spikes, ${number(f.inject_siren||0)} sirens and ${number(f.cpu_storm||0)} CPU load tests. The longest gap between packets at Chrome was ${ms(live.browser_interval_ms_p50_p99_max[2])}.`;
    table('players','Measured in Chrome',['Target','Startup','Stops','Waiting','Dropped frames','Full test'],
      names.map(k=>[players[k],ms(v[k].startup_ms),number(v[k].stops),ms(v[k].waiting_ms),number(v[k].discarded),live.passed[k]]));
    el('player-note').textContent=`The first row is the adaptive default. The other targets trade more delay for a longer reserve. We saw ${count(live.browser_long_intervals,'arrival gap')} over 12 ms in the first million blocks. Each player could change its speed by up to 0.25%.`;
    table('observers','Output observation and coverage',['Target','Input frames read','Longest zero run','Output peak','Callback breaks','Player only'],
      names.map(k=>[players[k],number(v[k].consumed),count(v[k].longest_zero,'frame'),number(v[k].peak,6),number(v[k].callback_breaks),v[k].continuous]));
    el('coverage').textContent=`The full test also requires all scheduled actions and intact guest counters. We saw ${count(live.zero_returned,'all-zero return')} from QNX including the tail, ${number(live.retries)} ${live.retries===1?'retry':'retries'} and ${count(live.rejected,'unconfirmed attempt')}.`;
  }
  function track(a,b,max){
    const e=node('div',undefined,'track');
    e.setAttribute('aria-hidden','true');
    for(const x of [a,b]){
      const part=node('i');
      part.style.width=(max?100*x/max:0)+'%';
      e.append(part);
    }
    return e;
  }
  function playback(data){
    const clock=el('clock').value,span=el('length').value;
    const values=data.replays[clock][span];
    const max=Math.max(...Object.values(values).map(v=>v.startup_ms+v.waiting_ms));
    el('bars').replaceChildren();
    for(const [key,name] of Object.entries(variants)){
      const v=values[key],bar=node('div',undefined,'bar'),title=node('div',undefined,'row');
      title.append(node('b',name),node('span',ms(v.startup_ms)+' + '+ms(v.waiting_ms)));
      bar.append(title,track(v.startup_ms,v.waiting_ms,max),
        node('small',`${count(v.interruptions,'stop')} · ${count(v.discarded_frames,'discarded frame')}`));
      el('bars').append(bar);
    }
    const g=values.gradual,d=values.deep;
    const delta=d.startup_ms-g.startup_ms;
    const start=delta===0?'at the same time as':ms(Math.abs(delta))+(delta>0?' before':' after');
    el('conclusion').textContent=`Gradual playback began ${start} the 720 ms queue. It waited ${ms(g.waiting_ms)} after starting, compared with ${ms(d.waiting_ms)} for 720 ms.`;
    el('test').textContent=data.offer?
      'Both new host recordings met all five conditions for gradual startup. The earlier dedicated run still had a stop.':
      'Gradual startup missed at least one condition on the two new host recordings. We kept it out of the player.';
    table('queues','Time in the queue and rate adjustment',['Queue','Median depth','Maximum depth','Final depth','At speed limit'],
      Object.entries(variants).map(([k,name])=>{
        const v=values[k],depth=v.queue_p01_p50_p95_p99_max_ms;
        return [name,ms(depth[1]),ms(depth[4]),ms(v.last_queue_ms),number(v.at_rate_bound_s)+' s'];
      }));
  }
  function replays(data){
    const labels={start:'Start within 16 ms of short',complete:'No overflow or discarded frames',
      interruptions:'No more stops than 720 ms',waiting:'No more waiting than 720 ms',
      median:'Median queue within 16 ms above the 720 ms result'};
    table('conditions','Gradual playback over 100 minutes',['Condition','Fresh','Arm'],
      Object.entries(labels).map(([k,label])=>[label,data.replays.fresh.criteria[k],data.replays.arm.criteria[k]]));
    el('clock').onchange=el('length').onchange=()=>playback(data);
    playback(data);
  }
  function runBars(data){
    const prop=el('quantity').value;
    const asTime=['worst','hostWorst'].includes(prop);
    const max=Math.max(...Object.values(data.runs).map(v=>v[prop]));
    el('runs').replaceChildren();
    for(const [key,name] of Object.entries(runLabels)){
      const val=data.runs[key][prop];
      const bar=node('div',undefined,'bar');
      bar.append(node('b',name),track(val,0,max),node('span',asTime?ms(val):number(val)));
      el('runs').append(bar);
    }
  }
  function guest(data){
    el('quantity').onchange=()=>runBars(data);
    runBars(data);
    const r=data.runs.arm;
    el('arm-info').textContent=`The single-core Arm engine completed ${number(r.kills)} kills and ${number(r.pauses)} pauses. The regular build uses ONNX Runtime. The engine trial has its own criteria and leaves the original tests unchanged.`;
    const labels={continuous:'Complete stream and matching input',peak:'Digital ceiling',
      replacements:'At least 1,000 replacements',pauses:'At least 1,000 pauses',
      restart_windows_on_time:'Restart timing and output sequence',all_intervals_on_time:'Every QNX output interval within 12 ms',
      warning_monitor:'Monitor available and active during siren injections',injections:'CPU and loud-signal challenges'};
    table('arm-checks','Arm endurance conditions',['Condition','Arm engine'],
      Object.entries(labels).map(([k,label])=>[label,data.arm[k]]));
  }
  function build(card){
    const labels=['Original','Fresh'];
    const pass=i=>card.rows.filter(r=>r.results[i]==='PASS').length;
    const changed=card.rows.filter(r=>r.results[0]!==r.results[1]);
    el('repeat').textContent=`The original passed ${pass(0)} of 18. The fresh build passed ${pass(1)}. `+
      (changed.length?`The outcomes changed for ${list(changed.map(r=>r.title))}.`:'Every pass and failure repeated.');
    const d=card.downloads;
    el('inputs').textContent=`The build reused ${d.reused} of ${d.eligible} eligible downloads after checking ${number(d.bytes)} bytes against the pinned hashes. Of ${card.files} deployed files, ${card.changes.length} had different hashes.`+
      (card.changes.length?' The changed files were '+list(card.changes)+'.':'');
    table('bench','Boot and isolated model timing',['Measure',...labels],[
      ['Cold boot',...card.boot.map(s=>number(s)+' s')],
      ['Main model p99',...card.bench.map(v=>ms(v[0]))],
      ['Backup model p99',...card.bench.map(v=>ms(v[1]))],
    ]);
    for(const row of card.rows){
      const details=node('details'),head=node('summary'),body=node('div',undefined,'pair');
      const label=node('span',row.title,'label');
      head.append(node('span',String(row.id).padStart(2,'0')),label);
      row.results.forEach((result,i)=>{
        const state=result==='PASS'?'pass':'fail';
        head.append(node('b',labels[i]+' '+state,(i?'fresh ':'old ')+state));
        const p=node('p');
        p.append(node('b',labels[i]),row.details[i]);
        body.append(p);
      });
      details.append(head,body);el('card').append(details);
    }
    function filter(){
      let n=0;
      [...el('card').children].forEach((details,i)=>{
        details.hidden=el('failed').checked&&!card.rows[i].results.includes('FAIL');
        if(!details.hidden)n++;
      });
      el('count').textContent=n+' of 18';
    }
    el('failed').onchange=filter;
    filter();
  }
  async function start(){
    const response=await fetch('listen/endurance.json');
    if(!response.ok)throw Error('missing');
    const data=await response.json();
    if(data.segments.length!==201||data.card.rows.length!==18||data.live.blocks!==1000000)
      throw Error('incomplete');
    browser(data.live);replays(data);guest(data);build(data.card);
    raster(data);
    el('report').hidden=false;
    const anchor=location.hash.slice(1);
    if(['browser','replay','guest','rebuild'].includes(anchor))
      el(anchor).scrollIntoView({behavior:'instant'});
  }
  start().catch(()=>{
    el('error').textContent='Measurements unavailable. Open the listening room through its local server or reload this page.';
    el('period').textContent='Unavailable';
  });
})();
