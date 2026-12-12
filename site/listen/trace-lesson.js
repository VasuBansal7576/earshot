'use strict';

// Derive the three answers from the linked recording. Do not assume the word
// and pause takes changed lanes at the same time or had the same timing tail.
async function traceLesson(take, trace, track, seek) {
  const el=id=>document.getElementById(id);
  const records='../docs/evidence/field/'+take.records;
  const resp=await fetch(records);
  if(!resp.ok)throw Error('No source log');
  const [header,...entries]=(await resp.text()).trim().split(/\r?\n/);
  if(!header.startsWith('sequence,sample_offset,arrival_ns,finish_ns,finish_vs_request_ms,lane,'))throw Error('Log schema');
  const rows=entries.map((entry,i)=>{
    const [seq,offset,,finish,time,lane]=entry.split(',');
    if(+seq!==i||+offset!==96*i||!Number.isSafeInteger(+finish)||!Number.isFinite(+time)||
       !['BIG','SMALL','RAW'].includes(lane))throw Error('Invalid sample');
    return {i,finish:+finish,time:+time,lane};
  });
  if(rows.length!==trace.received||!track.every(([us,i,lane])=>
      rows[i].lane===lane&&Math.abs(rows[i].time*1000-us)<.02))throw Error('Trace mismatch');
  const first=rows.find(row=>row.time*1000>trace.death_us);
  const down=rows.find(row=>row.i>=first.i&&row.lane==='SMALL');
  const up=rows.find(row=>row.i>down.i&&row.lane==='BIG');
  if(first.lane!=='BIG'||down.i!==take.first||up.i!==take.last||
     !rows.slice(down.i,up.i).every(row=>row.lane==='SMALL'))throw Error('Different crash pattern');
  const gaps=rows.slice(1).map((r,i)=>(r.finish-rows[i].finish)/1e6);
  if(Math.min(...gaps)<=0)throw Error('Invalid timer');
  const late=gaps.filter(g=>g>12).length;
  const blocks=up.i-down.i, ms=blocks*6;
  const duration=n=>n+' ms';
  const steps=[
    {question:'After the main thread died, which signal did the output finish first?',
     hint:'The kernel logged the death '+trace.death_us.toFixed(2)+' µs after the request. Pick the source of the next completed block.',
     options:['Main','Backup','Direct'],correct:'Main',point:first,
     why:'Block '+first.i+' finished '+first.time.toFixed(3)+' ms after the request. The main model had already published a valid estimate in shared memory. Output could still use it after the worker died.'},
    {question:'How much audio did the backup supply?',
     hint:'The first backup block was '+down.i+'. The main model returned on block '+up.i+'. Each block contains 96 frames at 16,000 Hz.',
     options:[duration(ms+6),duration(ms-6),duration(ms)],correct:duration(ms),point:down,
     why:'Count from '+down.i+' through '+(up.i-1)+'. That’s '+blocks+' blocks × 6 ms, or '+(blocks*96).toLocaleString('en-US')+' frames of backup audio. Block '+up.i+' belongs to the new main worker.'},
    {question:'Did any two consecutive source blocks finish more than 12 ms apart?',
     hint:'Across all '+rows.length.toLocaleString('en-US')+' blocks, '+trace.silent_blocks+' were entirely silent. Inspect the finish_ns column in the recording log.',
     options:['Yes','No'],correct:late?'Yes':'No',log:true,
     why:'The longest interval was '+Math.max(...gaps).toFixed(3)+' ms. '+(late?late+' intervals exceeded 12 ms.':'All intervals stayed within 12 ms.')+' The log measures the spacing of completed source blocks. A nonzero signal alone says nothing about punctuality.'}
  ];
  let step=0,score=0;
  const other=el('other-take'),next=el('next-step'),inspect=el('inspect-record');
  other.href='trace.html?take='+(take.id==='word'?'pause':'word')+'#quiz';
  other.textContent=take.id==='word'?'Try a pause':'Try a spoken word';
  function ask(focus){
    const part=steps[step],last=step===steps.length-1;
    el('feedback').hidden=true;
    el('step').textContent=(take.id==='word'?'During “sail”':'During a pause')+' · Question '+(step+1)+' of '+steps.length;
    el('question').textContent=part.question;
    el('hint').textContent=part.hint;
    if(part.log){
      const a=document.createElement('a');
      a.href=records;a.download=take.records;a.textContent='Download CSV';
      el('hint').append(' ',a);
    }
    el('answers').replaceChildren(...part.options.map(label=>{
      const button=document.createElement('button');
      button.textContent=label;
      button.onclick=()=>{
        const correct=label===part.correct;
        if(correct)score++;
        button.dataset.choice='';
        for(const b of el('answers').children){
          b.disabled=true;
          if(b.textContent===part.correct)b.dataset.correct='';
        }
        el('verdict').textContent=(correct?'Correct. ':'You chose '+label+'. ')+
          'The recording shows '+part.correct+'.'+(last?' You got '+score+' of '+steps.length+' right.':'');
        el('why').textContent=part.why;
        if(part.point)seek(part.point.time);
        inspect.hidden=!part.point;
        other.hidden=!last;
        next.textContent=last?'Start again':'Next question';
        el('feedback').hidden=false;
        el('feedback').focus();
      };
      return button;
    }));
    if(focus)el('question').focus();
  }
  next.onclick=()=>{
    step=(step+1)%steps.length;
    if(step===0)score=0;
    ask(true);
  };
  ask(false);
  el('quiz').hidden=false;
  if(location.hash==='#quiz')el('quiz').scrollIntoView({behavior:'instant'});
}
