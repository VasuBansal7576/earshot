'use strict';
(()=>{
  const $=id=>document.getElementById(id),data=window.measurements;
  const n=x=>x.toLocaleString('en-US');
  const val=x=>(x>=0?'+':'')+x.toFixed(2);
  const cell=x=>'<td class="'+(x>=0?'pos':'neg')+'">'+val(x)+'</td>';
  const pct=(x,t)=>Math.round(100*x/t)+'%';
  const paragraph=(parent,text)=>{
    const p=document.createElement('p');
    p.textContent=text;
    parent.append(p);
  };
  const main=data.runs[data.primary],interval=main.finish_interval_ms_p50_p99_max;
  const top=$('soak');
  const metric=(x,label,late=false)=>'<div><b'+(late?' class="late"':'')+'>'+n(x)+'</b><span>'+label+'</span></div>';
  top.innerHTML='<span class="eyebrow">100 minutes · '+main.label+'</span><div class="overview">'+
    metric(main.blocks,'blocks returned')+metric(main.zero_pcm,'silent blocks',main.zero_pcm>0)+
    metric(main.intervals_over_12ms,'intervals over 12 ms',main.intervals_over_12ms>0)+'</div>';
  paragraph(top,'We stopped and replaced the main model '+n(main.kills)+' times and paused it '+n(main.hangs)+
    ' times. The bridge counted '+main.seq_errors+' sequence errors.');
  paragraph(top,'The target was 6 ms between outputs. The median was '+interval[0].toFixed(3)+' ms. The longest was '+
    interval[2].toFixed(3)+' ms. '+n(main.kill_windows_over_12ms)+' of the half-second restart windows exceeded 12 ms.');
  for(const [key,r] of Object.entries(data.runs)){
    const tr=document.createElement('tr');
    if(key===data.primary)tr.setAttribute('aria-current','true');
    tr.innerHTML='<td><a href="faults.html?run='+key+'">'+r.label+'</a></td>'+
      '<td>'+n(r.host_repeats)+'</td><td>'+n(r.intervals_over_12ms)+'</td><td>'+r.finish_interval_ms_p50_p99_max[2].toFixed(1)+' ms</td>';
    $('runs').append(tr);
  }

  for(const [i,name] of ['Baseline','Load 12','Load 20','Load 22'].entries()){
    const r=data.load[[0,2,3,4][i]],box=document.createElement('div');
    box.className='load';
    const counts=['BIG','SMALL','RAW'].map(k=>r.ladder[k]||0);
    box.innerHTML='<b>'+name+'</b><div class="track">'+counts.map((count,j)=>'<span style="flex:'+count+'" class="'+['big','small','raw'][j]+'"></span>').join('')+'</div><small>'+
      counts.map((count,j)=>pct(count,r.trace_records)+' '+['main','backup','room'][j]).join(' · ')+' · Speech '+r.target_si_snr_db.toFixed(2)+' dB</small>';
    $('load').append(box);
  }
  const high=data.load[4],low=data.load[5];
  $('inversion').textContent='With the same priority-22 load, the longest interval between fresh outputs was '+
    high.max_finish_interval_ms.toFixed(3)+' ms at FIFO 62. At FIFO 10, output was blocked for '+n(low.blocked_ticks)+' ticks. Its worst gap was '+
    (low.max_finish_interval_ms/1000).toFixed(3)+' seconds.';
  const [before,after]=data.mixer,topCost=Math.max(before.p99,after.p99);
  for(const [i,r] of data.mixer.entries()){
    const bars='<b class="big" style="width:'+r.median/topCost*100+'%"></b><b class="after" style="width:'+(r.p99-r.median)/topCost*100+'%"></b>';
    $('costs').insertAdjacentHTML('beforeend','<b>'+['Before','After'][i]+'</b><i>'+bars+'</i><span>'+r.median.toFixed(1)+' / '+r.p99.toFixed(1)+' μs</span>');
  }
  $('speed').textContent='Median output work fell '+Math.round(100*(1-after.median/before.median))+'% after we changed how the filter reads samples. '+
    'The 99th percentile went from '+before.p99.toFixed(1)+' to '+after.p99.toFixed(1)+' microseconds.';
  function times(target,label,values){
    $(target).insertAdjacentHTML('beforeend','<tr><td>'+label+'</td>'+values.map(x=>'<td>'+x.toFixed(3)+'</td>').join('')+'</tr>');
  }
  const output=main.timing.arrival_to_output_finish;
  for(const [key,label] of [['BIG','Main AI'],['SMALL','Backup AI'],['RAW','Room']]){
    const r=output[key];
    times('delay',label,[r.median_ms,r.p99_ms,r.max_ms]);
  }
  $('times').textContent='Excludes '+n(main.host_repeats)+' held ticks. The guest also stamps the monitor and model workers. In the same recording, the Mac measured a median round trip of '+
    main.host_delivery.round_trip_p50_p99_max_ms[0].toFixed(2)+' ms with up to four packets in flight.';
  $('clocks').href='../'+main.folder+'/timing.json';
  const {benchmark:b,stream:s}=data;
  const live99=s.model_compute.BIG.p99_ms;
  $('model-budget').textContent='The main model targets 3 ms at the 99th percentile. On its own it took '+
    b.big.p99_ms.toFixed(3)+' ms. With both models processing a paced recording, that rose to '+
    live99.toFixed(3)+' ms across the first 100,000 completed steps, '+(live99>4.5?'over':'within')+
    ' the 4.5 ms limit. Target 4 scores the isolated test.';
  function renderSteps(){
    const mode=$('stream-window').value,solo=mode==='isolated';
    const details=[];
    $('model-time').replaceChildren();
    for(const [key,label] of [['BIG','Main AI'],['SMALL','Backup AI']]){
      const r=solo?b[key.toLowerCase()]:s[mode][key];
      times('model-time',label,[solo?r.p50_ms:r.median_ms,r.p99_ms,r.max_ms]);
      details.push(label+' took longer than 6 ms on '+n(r.over_6ms)+' of '+n(solo?r.blocks:r.n)+' steps.');
    }
    details.push(solo?'One model at a time, without the paced audio stream.':
      'The counts exclude warm-up and skipped inputs. Of '+n(s.stream.received)+' blocks, '+
      n(s.without_worker_result.BIG)+' had no main result and '+n(s.without_worker_result.SMALL)+' had no backup result.');
    $('bench').textContent=details.join(' ');
  }
  $('stream-window').onchange=renderSteps;
  renderSteps();
  const gaps=[...s.late].sort((a,b)=>b.interval_ms-a.interval_ms);
  const lateTicks=gaps.filter(r=>r.trigger_interval_ms>12).length;
  $('gap-intro').textContent='Across '+n(s.finish_interval.n)+' intervals in the same stream, '+gaps.length+
    ' were longer than 12 ms. In '+lateTicks+' cases the clock ticks were already more than 12 ms apart. The Mac recorded '+
    s.host_delivery.over_12ms+' long gaps between returns. The two clocks are measured separately.';
  $('gap-picker').hidden=!gaps.length;
  for(const [i,r] of gaps.entries()){
    $('gap-index').add(new Option('Tick '+n(r.tick)+' · '+r.interval_ms.toFixed(3)+' ms',i));
  }
  const gapScale=Math.max(12,...gaps.flatMap(r=>[r.interval_ms,r.trigger_interval_ms||0]));
  function inspectGap(){
    const r=gaps[$('gap-index').selectedIndex];
    if(!r)return;
    const known=r.trigger_interval_ms!=null;
    $('gap-pair').replaceChildren();
    for(const [label,value] of [['Clock ticks',r.trigger_interval_ms],['Outputs',r.interval_ms]]){
      const bar=document.createElement('i'),amount=document.createElement('span');
      bar.style.width=(value||0)/gapScale*100+'%';
      bar.classList.toggle('miss',value>12);
      amount.textContent=value==null?'Unknown':value.toFixed(3)+' ms';
      $('gap-pair').append(document.createTextNode(label),bar,amount);
    }
    const who=r.held?'a held block':{RAW:'the room feed',BIG:'the main model',SMALL:'the backup'}[r.lane];
    $('gap-story').textContent='The mixer used '+who+' for input '+n(r.seq)+'. '+
      (known?'The output finished '+r.trigger_to_finish_us.toFixed(1)+' µs after its release tick. ':
      'There is no complete pair of release timestamps for this gap. ')+
      'Output work took '+r.work_us.toFixed(1)+' µs.';
  }
  $('gap-index').onchange=inspectGap;
  inspectGap();
  for(const [i,mode] of ['Speech only','Studio','Live controls'].entries()){
    $('modescore').insertAdjacentHTML('beforeend','<tr><td>'+mode+'</td>'+data.speech[i].map(cell).join('')+'</tr>');
  }
  const comparison=data.speech_pairs;
  $('speech-pairs').textContent='Adding the speech model to the fast mixer raised speech SNR in '+
    comparison.better+' scenes and lowered it in '+comparison.worse+'. The mean change was '+
    val(comparison.mean)+' dB. Changes ranged from '+val(comparison.minimum)+' to '+val(comparison.maximum)+' dB.';
  for(const [i,mode] of ['Fast mixer alone','20 outputs at once','Mixer + speech'].entries()){
    $('controls').insertAdjacentHTML('beforeend','<tr><td>'+mode+'</td>'+data.speech[[3,4,2][i]].map(cell).join('')+'</tr>');
  }
  for(const [key,[a,b]] of Object.entries(data.paired)){
    $('types').insertAdjacentHTML('beforeend','<tr><td>'+key.replaceAll('_',' ')+'</td><td>'+a[0]+'</td>'+cell(a[2])+cell(b[2])+'</tr>');
  }
  const {labels,rule,methods,earlier,margin_db}=data.meters;
  const percent=x=>(100*x).toFixed(1)+'%';
  const rows=(target,values,selected=false)=>{
    const tr=document.createElement('tr');
    if(selected)tr.className='selected';
    for(const [i,value] of values.entries()){
      const td=document.createElement(i?'td':'th');
      if(!i)td.scope='row';
      td.textContent=value;
      tr.append(td);
    }
    $(target).append(tr);
  };
  function scheduling(){
    const [change,base]=$('schedule-pair').value;
    const {profiles,differences}=data.scheduling;
    const opts=[profiles[base],profiles[change]];
    const labels={A:'250 µs',B:'1,000 µs',C:'Normal',D:'Requested'};
    $('host-intro').textContent=change==='D'?
      'Same emulator build and 160 µs wait setting. In the second case, the Mac was asked to reserve time for the virtual CPU that runs the output.':
      'Same stock emulator. The virtual CPU can keep running longer while it waits for the next interrupt. This can cost more processor time.';
    const header=document.createElement('tr');
    for(const label of ['Measure',labels[base],labels[change]]){
      const th=document.createElement('th');
      th.scope='col';th.textContent=label;header.append(th);
    }
    $('schedule-head').replaceChildren(header);
    $('schedule-data').replaceChildren();
    const row=(label,fn,marked=false)=>rows('schedule-data',[label,...opts.map(fn)],marked);
    row('Gaps over 12 ms',r=>r.late,true);
    row('By round',r=>r.late_by_round.join(' / '));
    row('Restart windows with a gap',r=>r.windows_over_12ms);
    row('Worst gap, ms',r=>r.p50_p99_max_ms[2].toFixed(2));
    row('Main model share',r=>(100*r.big/r.source_blocks).toFixed(1)+'%');
    row('CPU cores used',r=>r.cpu_cores.toFixed(2));
    const diff=differences[change+'-'+base];
    const better=diff.filter(d=>d<0).length,tied=diff.filter(d=>d===0).length;
    $('host-comparison').textContent='The change produced fewer gaps in '+better+' of 4 rounds. '+
      (tied?'There were '+tied+' ties. ':'')+'The total changed from '+opts[0].late+' to '+opts[1].late+
      ' across '+n(opts[0].source_blocks)+' blocks per setting.';
  }
  $('schedule-pair').onchange=scheduling;
  scheduling();
  for(const [k,r] of Object.entries(data.runs)){
    if(r.playout)$('player-run').add(new Option(r.label,k));
  }
  function playback(){
    const r=data.runs[$('player-run').value];
    const {earlier,adaptive}=r.playout;
    $('player-rows').replaceChildren();
    for(const [key,label] of [['exact','Fixed'],['earlier','Earlier'],['adaptive','Current']]){
      const v=r.playout[key];
      rows('player-rows',[label,n(v.under),v.rebuffer_ms.toFixed(1),v.queue_p01_p50_p95_p99_max_ms[1].toFixed(1)],key==='adaptive');
    }
    $('listening').textContent='The adaptive player builds a reserve when the queue runs low. The table shows total waiting time and median queue length after playback starts. The 95th percentile queue changed from '+
      earlier.queue_p01_p50_p95_p99_max_ms[2].toFixed(1)+' to '+adaptive.queue_p01_p50_p95_p99_max_ms[2].toFixed(1)+
      ' ms. Playback began '+adaptive.first_ms+' ms after the first return. The current player discarded '+
      n(adaptive.discarded_frames)+' frames.';
    $('playout').href='../'+r.folder+'/playout.json';
    $('return-clock').href='../'+r.folder+'/returns.ns.gz';
  }
  $('player-run').value=data.primary;
  $('player-run').onchange=playback;
  playback();
  function compareReserve(){
    const [set,part]=$('buffer-case').value.split('/');
    const actual=set==='browser', source=data.reserve;
    const sample=actual?source.browser.trials[Number(part)]:source.recorded[set][part];
    const a=sample.adaptive,b=sample.reserve;
    const rows=[['Default',a],['120 ms',sample.short],['480 ms',b],['720 ms',sample.deep]];
    const total=v=>v.startup_plus_waiting_ms;
    const ms=x=>x.toLocaleString('en-US',{minimumFractionDigits:1,maximumFractionDigits:1})+' ms';
    const scale=100/Math.max(1,...rows.map(([,policy])=>total(policy)));
    const chart=$('queue-bars');
    chart.replaceChildren();
    for (const [name,v] of rows){
      const caption=document.createElement('div'),number=document.createElement('b');
      caption.className='total-label';
      caption.textContent=name;
      number.textContent=ms(total(v))+' total';
      caption.append(number);
      const bar=document.createElement('div'),initial=document.createElement('i'),waiting=document.createElement('em');
      bar.className='track';
      bar.setAttribute('aria-hidden','true');
      initial.style.width=v.startup_ms*scale+'%';
      waiting.style.width=v.waiting_ms*scale+'%';
      bar.append(initial,waiting);
      const detail=document.createElement('small');
      detail.textContent=ms(v.startup_ms)+' startup · '+ms(v.waiting_ms)+' waiting · '+
        n(v.interruptions)+(v.interruptions===1?' stop':' stops')+' · '+n(v.discarded_frames)+' frames discarded';
      chart.append(caption,bar,detail);
    }
    const delta=total(b)-total(a);
    $('buffer-result').textContent='With the 480 ms buffer, waiting after startup changed from '+ms(a.waiting_ms)+
      ' to '+ms(b.waiting_ms)+'. Including startup, the total '+
      (delta===0?'stayed the same.':(delta<0?'fell by ':'rose by ')+ms(Math.abs(delta))+'.');
    $('buffer-scope').textContent=actual?
      'Four audio processors on one muted Chrome clock received the same '+n(sample.blocks)+' QNX returns. '+
      (sample.delayed?'We deliberately held packets for 250 ms every five seconds and released them in sequence. This delay was added in the browser.':
        'The browser sent each packet to all four players as it arrived.') :
      'An offline replay of '+n(a.blocks)+' actual return times with a simulated callback every 8 ms. '+
      (set==='soak'?'This recording informed the choice of buffer lengths.':
        'We chose 480 ms before this recording, then tested 120 ms and 720 ms after examining both recordings.');
  }
  $('buffer-case').onchange=compareReserve;
  compareReserve();
  const selected=methods[rule];
  const ruleName=key=>$('rank-rule').querySelector('[value="'+key+'"]').textContent;
  for(const key of ['original','margin','learned']){
    const r=methods[key];
    rows('suggestions',[ruleName(key),n(r.matched)+' / '+n(r.displayed),percent(r.precision),percent(r.recall)],rule===key);
  }
  $('meter-summary').textContent='On '+selected.scenes+' new mixtures, '+ruleName(rule).toLowerCase()+
    ' matched '+percent(selected.precision)+' of the time. The phone uses this rule. It made '+
    n(selected.displayed-selected.matched)+' incorrect suggestions and showed no names on '+n(selected.empty)+
    ' of '+n(selected.updates)+' updates.';
  $('banks').textContent='All three rules saw the same '+n(selected.updates)+' updates. QNX could not supply the full set of levels for '+
    selected.missing_banks+' of them. We showed no shortcuts for those updates.';
  $('calibration').textContent='On the first 100 development mixtures we chose a '+margin_db+' dB margin below the loudest estimate. On the next 100, it raised precision from '+
    percent(earlier[0].precision)+' to '+percent(earlier[1].precision)+'. We then used those 200 mixtures to train the short history rule. It compares up to five sets of levels. The table above uses 100 additional mixtures.';
  function renderMeterCounts(){
    $('meter-values').replaceChildren();
    const classes=methods[$('rank-rule').value].scene.classes;
    for(const [k,score] of classes.entries()){
      rows('meter-values',[labels[k].replaceAll('_',' '),score.tp,score.proposed-score.tp,score.present-score.tp]);
    }
  }
  $('rank-rule').value=rule;
  $('rank-rule').onchange=renderMeterCounts;
  renderMeterCounts();
  function renderChanges(){
    const key=$('move').value,{all,classes,totals}=data.faders;
    const current=all[key],db=v=>v.toFixed(2).replace('-','−');
    $('move-result').textContent='The named sound changed by '+db(current.median_db)+
      ' dB at the median. It moved in the requested direction in '+current.right_direction+
      ' of '+all.pairs+' rooms. '+current.within_2db+' were within 2 dB of the request. The other sounds moved by a median of '+
      db(current.median_abs_rest_db)+' dB in either direction.';
    $('move-counts').textContent='Across '+n(totals.source_blocks)+' source blocks, '+
      n(totals.big)+' used the main model, '+n(totals.small)+' the backup and '+n(totals.raw)+
      ' the room. '+n(totals.override)+' opened the stereo bypass. There were '+n(totals.held)+
      ' additional held ticks. '+all.negative_target+' target coefficients were negative. The table uses their magnitudes.';
    $('move-values').replaceChildren();
    for(const trial of classes){
      const score=trial[key];
      rows('move-values',[trial.label.replaceAll('_',' '),db(score.median_db),db(score.median_abs_rest_db),
        score.within_2db+' / '+trial.pairs]);
    }
  }
  if(data.faders){
    $('move').onchange=renderChanges;
    renderChanges();
  }else $('faders').hidden=true;
  const {manual:m,absent:a,partner:p}=data.voice_rooms;
  $('voices').hidden=false;
  $('talkers').textContent='With a voice sample, the model accepted '+m.accepted+' of '+m.attempts+' requests. '+m.improved+' improved target SI-SNR. '+
    'When choosing a partner by turns, it accepted '+p.accepted+' requests and improved '+p.improved+
    '. When the requested reader was absent, it still accepted '+a.accepted+' of '+a.attempts+'.';
  $('score').textContent=['PASS','FAIL','OPEN'].map((k,i)=>data.gate.filter(r=>r.result===k).length+' '+['passed','missed','open'][i]).join(' · ');
  for(const row of data.gate){
    const d=document.createElement('details'),summary=document.createElement('summary'),status=document.createElement('b');
    d.id='target-'+row.id;
    status.className=row.result;status.textContent=row.result;
    summary.append(status,document.createTextNode(row.id+'. '+row.title));
    d.append(summary);paragraph(d,row.detail);
    if(row.result!=='PASS'||location.hash==='#'+d.id)d.open=true;
    $('checks').append(d);
  }
})();
