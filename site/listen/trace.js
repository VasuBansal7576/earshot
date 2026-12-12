'use strict';
(async()=>{
  try{
    const manifest=await fetch('listen/crash/index.json').then(r=>r.json());
    const key=new URLSearchParams(location.search).get('take');
    const take=manifest.takes.find(t=>t.id===key)||manifest.takes[0];
    $('back').href='index.html?take='+take.id+'#fault';
    $('plotted').href='listen/'+take.dispatch;
    $('chrome').href='../docs/evidence/field/'+take.kernel;
    const r=await fetch($('plotted').href).then(r=>r.json());
    if(r.pids.join()!==take.pids.join())throw Error('Wrong session');
    track=r.blocks.filter(row=>!row[4]);
    if(!track.every((row,i)=>row[1]===track[0][1]+i))throw Error('Nonconsecutive packets');
    trace=r;
    $('caption').textContent='Worker '+r.pids[0]+' exited. The supervisor started '+r.pids[1]+'. Across the full capture, '+r.received.toLocaleString('en-US')+' blocks returned and '+r.silent_blocks+' were entirely zero.';
    $('clock').textContent='The kernel logged the worker’s main thread death '+r.death_us.toFixed(1)+' µs after the request timestamp. Clock offset changed by '+Math.abs(r.drift_ns).toFixed(1)+' ns across the trace.';
    draw();
    traceLesson(take,trace,track,seek).catch(()=>{
      $('quiz').hidden=true;
    });
    player.set([await EarshotAudio.evidence(take.files.out)]);
    $('run').disabled=false;
    $('sound-status').textContent='QNX output · '+(track.length*.006).toFixed(3)+' s';
  }catch{
    if(!trace)$('range').textContent='Open through Listen.command or the hosted site.';
    $('sound-status').textContent='Recording unavailable.';
  }
})();
