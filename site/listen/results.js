'use strict';
const $=id=>document.getElementById(id),data=window.measurements;
const val=n=>(n>=0?'+':'')+n.toFixed(2);
const cell=n=>'<td class="'+(n>=0?'pos':'neg')+'">'+val(n)+'</td>';
const pct=(n,t)=>Math.round(100*n/t)+'%';
if(data.endurance){
 const r=data.endurance;
 $('soak').hidden=false;
 $('soak').textContent='First recording · '+r.blocks.toLocaleString('en-US')+' audio blocks · '+r.zero_pcm+' all-zero blocks · '+r.seq_errors+' sequence errors. '+r.kills.toLocaleString('en-US')+' kills and '+r.hangs.toLocaleString('en-US')+' pauses confirmed, including '+r.retries+' retries. '+r.kill_windows_over_12ms+' kill windows contained intervals over 12 ms. The longest interval between outputs was '+r.finish_interval_ms_p50_p99_max[2].toFixed(1)+' ms. The target cadence is 6 ms.';
}
if(data.repeat){
 const r=data.repeat,box=document.createElement('p');
 box.textContent='QPLMS recording · '+r.blocks.toLocaleString('en-US')+' blocks, '+r.zero_pcm+' all-zero blocks and '+r.seq_errors+' sequence errors. '+r.kill_windows_over_12ms+' of '+r.kills.toLocaleString('en-US')+' kill windows exceeded 12 ms. Longest interval across the run was '+r.finish_interval_ms_p50_p99_max[2].toFixed(1)+' ms.';
 $('soak').append(box);
}
for(const [i,name] of ['Baseline','Load 12','Load 20','Load 22'].entries()){
 const r=data.load[[0,2,3,4][i]],box=document.createElement('div');
 box.className='load';
 const counts=['BIG','SMALL','RAW'].map(k=>r.ladder[k]||0);
 box.innerHTML='<b>'+name+'</b><div class="track">'+counts.map((n,j)=>'<span style="flex:'+n+'" class="'+['big','small','raw'][j]+'"></span>').join('')+'</div><small>'+counts.map((n,j)=>pct(n,r.trace_records)+' '+['main','backup','raw'][j]).join(' · ')+' · '+r.trace_records+' blocks</small>';
 $('load').append(box);
}
const high=data.load[4],low=data.load[5];
$('inversion').textContent='With the same priority-22 load, the longest host round trip was '+high.max_rtt_ms.toFixed(1)+' ms at FIFO 62 and '+low.max_rtt_ms.toFixed(1)+' ms at FIFO 10. Transport and VM scheduling are included. Other runs had occasional late blocks.';
for(const [i,mode] of ['Speech only','Studio','Live controls'].entries()){
 $('modescore').insertAdjacentHTML('beforeend','<tr><td>'+mode+'</td>'+data.speech[i].map(cell).join('')+'</tr>');
}
for(const [key,[a,b]] of Object.entries(data.paired)){
 $('types').insertAdjacentHTML('beforeend','<tr><td>'+key.replaceAll('_',' ')+'</td><td>'+a[0]+'</td>'+cell(a[2])+cell(b[2])+'</tr>');
}
if(data.voice_rooms){
 const {manual:m,absent:a,partner:p}=data.voice_rooms;
 $('voices').hidden=false;
 $('talkers').textContent='With a voice sample, the model accepted '+m.accepted+' of '+m.attempts+' requests. '+m.improved+' improved target SI-SNR. When choosing a partner by turns, it accepted '+p.accepted+' requests and improved '+p.improved+'. When the requested reader was absent, it still accepted '+a.accepted+' of '+a.attempts+'.';
}
$('score').textContent=['PASS','FAIL','OPEN'].map((k,i)=>data.gate.filter(r=>r.result===k).length+' '+['passed','missed','open'][i]).join(' · ');
for(const row of data.gate){
 const d=document.createElement('details');
 d.innerHTML='<summary><b class="'+row.result+'">'+row.result+'</b>'+row.title+'</summary><p></p>';
 d.querySelector('p').textContent=row.detail;$('checks').append(d);
}
