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
  for(const [key,label] of [['big','Main AI'],['small','Backup AI']]){
    const r=data.benchmark[key];
    times('model-time',label,[r.p50_ms,r.p99_ms,r.max_ms]);
  }
  const b=data.benchmark;
  $('bench').textContent='In '+n(b.big.blocks)+' separate steps per model, the main model took more than 6 ms '+b.big.over_6ms+
    ' times. The backup model did so '+b.small.over_6ms+' times. These measurements exclude the rest of the system.';
  const {exact,adaptive}=main.playout;
  $('listening').textContent='With a fixed monitor, the queue ran dry '+exact.under+' times. With adaptive playback, it ran dry '+adaptive.under+
    ' times. Total rebuffering time changed from '+exact.rebuffer_ms.toFixed(1)+' to '+adaptive.rebuffer_ms.toFixed(1)+
    ' ms. Playback started at '+adaptive.first_ms+' ms after the first return in the adaptive test.';
  $('playout').href='../'+main.folder+'/playout.json';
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
