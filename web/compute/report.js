'use strict';
(()=>{
 const data=JSON.parse(document.getElementById('records').textContent);
 const $=id=>document.getElementById(id);
 const format=n=>n.toLocaleString('en-US');
 const ms=n=>n.toFixed(3)+' ms';
 const engine=r=>r.variant==='neon'?'Arm C':'ONNX';
 const label=(r,i)=>{
   const name=node('strong',null,'plot-label');
   name.append(node('span','0'+(i+1),'trial'),engine(r));
   return name;
 };
 function node(tag,text,cls){
   const el=document.createElement(tag);
   if(text!=null)el.textContent=text;
   if(cls)el.className=cls;
   return el;
 }
 function drawMeter(r,index){
   const row=node('div',null,'plot '+r.variant);
   const meter=node('div',null,'meter');
   const extent=node('span',null,'extent');
   const typical=node('span',null,'typical');
   const tag=node('b');
   meter.append(extent,typical,tag);
   const excess=node('div',null,'excess');
   row.append(label(r,index),meter,excess);
   $('plots').append(row);
   const line=node('div',null,'tail-row');
   const population=node('span'),missing=node('span'),worst=node('span');
   line.append(label(r,index),population,missing,worst);
   $('tails').append(line);
   return {meter,extent,typical,tag,excess,population,missing,worst};
 }
 const elements=data.recordings.map(drawMeter);
 const descriptions={
  first:'This view measures just the model call. It includes the first 100,000 calls that finished with a timing record, in source order. This was the planned speed comparison.',
  all:'This view includes every measured model call, even if the output process had already moved on. It excludes the wait to start and the time to make the estimate available.',
  ready:'This view starts when a block arrives in QNX and ends when the worker publishes its estimate. It includes dispatch, the model call and the time to post the result. It covers every traceable completion.'
 };
 function update(){
   const k=Number($('budget').value);
   const limit=(k*data.step_ms).toFixed(2)+' ms';
   const role=$('role').value,scope=$('window').value;
   const width=elements[0].meter.clientWidth;
   const line=k/120*width;
   $('playground').style.setProperty('--waiting',(k/120)*100+'%');
   $('budget-value').value=limit;
   $('budget').setAttribute('aria-valuetext',limit);
   for(const b of document.querySelectorAll('[data-stop]'))b.setAttribute('aria-pressed',String(Number(b.dataset.stop)===k));
   $('definition').textContent=descriptions[scope];
   const stats=data.recordings.map((r,i)=>{
     const t=r.times[role][scope],ui=elements[i],x=Math.min(100,t.p99_ms/6*100);
     ui.extent.style.width=x+'%';
     ui.typical.style.width=Math.min(100,t.median_ms/6*100)+'%';
     ui.tag.textContent=ms(t.p99_ms)+(t.p99_ms>6?' →':'');
     // Keep the deadline visible even as it passes a percentile label.
     // All four meters have equal width. Read the grid once before painting.
     const room=t.p99_ms>6?110:94;
     const end=width*x/100;
     let left=Math.min(width-room,end+4);
     if(left-4<line&&line<left+room+4){
       left=line>=room+6?Math.max(0,Math.min(line-6,end)-room):line+6;
     }
     ui.tag.style.left='clamp(0px, '+left+'px, 100% - '+room+'px)';
     ui.excess.textContent=format(t.over[k]);
     ui.meter.setAttribute('role','img');
     ui.meter.setAttribute('aria-label','Median '+ms(t.median_ms)+'. 99th percentile '+ms(t.p99_ms)+'.');
     ui.population.textContent=format(t.n)+' calls';
     ui.missing.textContent=format(r[role==='BIG'?'main_missing':'backup_missing'])+' missing';
     ui.worst.textContent='Worst '+ms(t.max_ms);
     return t;
   });
   const total=(a,b)=>format(stats[a].over[k]+stats[b].over[k])+' of '+format(stats[a].n+stats[b].n);
   const metric=scope==='ready'?'arrival-to-ready intervals':'model calls';
   $('announce').textContent='Across both boots per engine, '+total(0,3)+' ONNX '+metric+' exceeded '+limit+'. Arm C exceeded it on '+total(1,2)+'.';
 }
 $('budget').oninput=update;
 window.addEventListener('resize',update);
 $('role').onchange=$('window').onchange=update;
 for(const b of document.querySelectorAll('[data-stop]'))b.onclick=()=>{$('budget').value=b.dataset.stop;update()};
 for(const [i,r] of data.recordings.entries()){
   const row=node('div',null,'source-line');
   const bar=node('div',null,'stripe');
   bar.setAttribute('aria-hidden','true');
   const counts=[r.main_selected,r.backup_selected,r.raw_selected];
   for(const n of counts){
      const segment=node('span');
      segment.style.width=n/105000*100+'%';
      bar.append(segment);
   }
   row.append(label(r,i),bar);
   const notes=node('div',null,'ledger');
   for(const [n,value] of [
    ['Main',format(counts[0])],['Backup',format(counts[1])],['Room',format(counts[2])],
    ['Long intervals',format(r.guest_gaps)],['Worst gap',r.max_interval_ms.toFixed(2)+' ms'],['CPU',r.cores.toFixed(2)]
   ]){
     const stat=node('div',null,'stat');
     stat.append(node('strong',value),node('span',n));
     notes.append(stat);
   }
   $('decisions').append(row,notes);
 }
 const [a,b,c,d]=data.recordings;
 const loss=r=>r.main_ms;
 const pct=(x,y)=>((loss(y)/loss(x)-1)*100);
 const change=(x,y)=>{
   const n=pct(x,y);
   return Math.abs(n).toFixed(1)+'% '+(n<0?'lower':n>0?'higher':'change');
 };
 $('verdict').textContent='Main-model p99 was '+change(a,b)+' in boot 02 versus 01 and '+change(d,c)+' in 03 versus 04. '+
  (data.favorable?'The candidate met the six planned comparison criteria. That warrants a longer test.':'The candidate missed at least one of the six planned comparison criteria.');
 const criteria={
  faster_both:'The main model runs faster at the 99th percentile in both comparisons.',
  both_below_limit:'Both Arm main-model percentiles are at or below 4.5 ms.',
  complete_steps:'Each role finishes at least 100,000 measured calls in each boot.',
  complete_source:'Every boot returns the entire input, with no entirely silent blocks.',
  no_more_missing:'The two Arm runs have no more missing main-model results in total.',
  at_least_as_many_main:'The main model supplies at least as many blocks across both Arm runs.'
 };
 for(const [k,description] of Object.entries(criteria)){
   const pass=data.criteria[k];
   const li=node('li');
   li.append(node('b',pass?'Met':'Missed',pass?'met':'miss'),node('span',description));
   $('criteria').append(li);
 }
 const p=Object.values(data.parity);
 const sizes=p.map(x=>x.model_bytes_excluding_weights);
 $('memory').textContent='The packed C model structures take '+format(Math.max(...sizes))+' bytes apiece, excluding the weight file, recurrent state and scratch space. This is only part of the memory cost.';
 $('error').textContent='Across 10,000 steps per model in isolation, the largest absolute output difference from PyTorch was '+
   Math.max(...p.map(x=>x.peak_audio_error)).toExponential(2)+'. The lowest signal-to-error ratio was '+Math.min(...p.map(x=>x.snr_db)).toFixed(1)+' dB.';
 update();
})();
