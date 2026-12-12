'use strict';
(()=>{
 const $=id=>document.getElementById(id);
 const fmt=v=>v.toLocaleString('en-US');
 const text=(id,value)=>{if($(id).textContent!==value)$(id).textContent=value};
 const titles=['Wailing siren','Fast yelp','Passing ambulance','Stairwell siren','Short horn','Doorbell','Microwave beeps','Coins in a bowl'];
 const kinds=['Muted','Siren','Three-beep pattern','Four-beep pattern','Horn','Unclassified tone'];
 const groups=['Sirens','Vehicle horns','Doorbells','Bicycle bells','Microwaves','Dishes and pans','Road traffic'];
 const modes=['default','quiet','horn'];
 const settingTitles=['Default','Quieter','Horn on'];
 const about=$('about-file').textContent;
 let previousHeadline;
 const $buttons=[...document.querySelectorAll('[data-route]')];
 let source,clip,mode,request=0,worker,current,route=0,opening=-1,lastPaint=0;
 const player=new EarshotPlayer((t,playing)=>{
   if(!playing||performance.now()-lastPaint>=36){lastPaint=performance.now();paint(t)}
 },.20);
 const node=(role,label)=>{
   const el=document.createElement('div');
   el.setAttribute('role',role);
   if(label!==undefined)el.textContent=label;
   return el;
 };
 function table(){
   const key=$('view').value;
   const grid=$('groups');
   const top=node('row');
   for(const h of ['Sound',...settingTitles])top.append(node('columnheader',h));
   grid.replaceChildren(top);
   const sets=modes.map(name=>source.conditions[name]);
   for(const [i,group] of Object.keys(sets[0].groups).entries()){
     const row=node('row');
     row.append(node('rowheader',groups[i]));
     for(const [j,s] of sets.entries()){
       const v=s.groups[group],n=v[key],cell=node('cell',n+' / '+v.files);
       const bar=document.createElement('span');
       bar.className='rail';bar.setAttribute('aria-hidden','true');
       const part=document.createElement('i');
       part.style.width=100*n/v.files+'%';bar.append(part);
       if(j===mode)cell.setAttribute('aria-current','true');
       cell.append(bar);row.append(cell);
     }
     grid.append(row);
   }
   const phrase=$('view').selectedOptions[0].textContent;
   text('basis',phrase+' · Files matching the rule / files tested. Blue marks the setting above.');
   text('finding',sets.map((s,i)=>settingTitles[i]+' '+s.all[key]+' of '+source.files).join(' · ')+
     '. The categories have different sizes and can include other sounds.');
 }
 function paint(t){
   if(!current)return;
   const {guest,original}=current;
   const position=Math.min(t/player.duration,1);
   const block=Math.min(guest.length-1,Math.floor(t/.006));
   const mark=$('signal'),g=mark.getContext('2d'),scale=Math.min(2,devicePixelRatio||1);
   const w=Math.round(mark.clientWidth*scale),h=Math.round(mark.clientHeight*scale);
   if(!w||!h)return;
   if(mark.width!==w||mark.height!==h){mark.width=w;mark.height=h}
   else g.clearRect(0,0,w,h);
   const bars=Math.floor(w/(4*scale));
   if(current.bars?.length!==bars){
     const peaks=new Float32Array(bars);
     for(let i=0;i<original.length;i+=2){
       const k=Math.floor(i/original.length*bars);
       peaks[k]=Math.max(peaks[k],Math.abs(original[i]));
     }
     current.bars=peaks;
   }
   for(let i=0;i<bars;i++){
     const y=Math.max(2*scale,current.bars[i]*h*3.45);
     g.fillStyle=i/bars<position?'#baffde':'#d8e9e3';
     g.fillRect(w*i/bars,(h-y)/2,w/bars*.64,y);
   }
   g.fillStyle='#ff9463';
   for(let i=0;i<guest.length;i++)if(guest[i])
     g.fillRect(w*i/guest.length,h-10*scale,Math.max(1,w/guest.length),10*scale);
   g.fillStyle='white';g.fillRect(Math.min(w-3*scale,w*position),0,3*scale,h);
   text('time',t.toFixed(2)+' / '+player.duration.toFixed(2)+' s');
   text('decision',kinds[guest[block]]);
   text('go',player.playing?'Pause':t>0?'Resume':'Play');
   $('point').value=t;
   $('point').setAttribute('aria-valuetext',t.toFixed(2)+' seconds · QNX · '+kinds[guest[block]]);
 }
 function reset(){
   current=null;player.clear();opening=-1;
   window.EarshotSecond?.(null);
   for(const b of [...$buttons,$('go'),$('point'),$('jump')])b.disabled=true;
   const c=$('signal');c.getContext('2d').clearRect(0,0,c.width,c.height);
   text('time','0.00 s');text('decision','');text('go','Play');
   $('point').value=0;$('retry').hidden=true;
 }
 function failed(){
   worker?.terminate();worker=null;reset();
   text('state','The recording could not be verified. Check your connection or try another sound.');
   $('retry').hidden=false;
 }
 function select(i){
   route=i;
   player.select(i);
   $buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
   if(current)text('state',route===1&&current.muted.every(x=>x===0)?
     'The muted version of this file is silent. Choose Original to hear the input.':
     current.differences===0?'Replay checked against QNX. All '+fmt(current.guest.length)+' decisions agree.':
     'Browser and QNX differ on '+fmt(current.differences)+' blocks. The orange strip follows QNX.');
 }
 function ready({data}){
   if(data.request!==request)return;
   if(data.failed){failed();return}
   const trial=clip.trials[mode];
   const guest=new Uint8Array(trial.blocks);
   let at=0;
   for(const [code,len] of trial.guest){guest.fill(code,at,at+len);at+=len}
   const differences=guest.reduce((n,k,j)=>n+(k!==data.classes[j]),0);
   if(data.classes.length!==at||at!==trial.blocks||data.original.length!==2*clip.frames||
       data.muted.length!==data.original.length||differences!==trial.web_differences){
     failed();return;
   }
   current={...data,guest,differences};
   opening=guest.findIndex(n=>n!==0);
   $('point').max=String(clip.frames/16000);
   player.set([data.original,data.muted],route);
   for(const b of [...$buttons,$('go'),$('point')])b.disabled=false;
   $('jump').disabled=opening<0;
   select(route);paint(0);
   window.EarshotSecond?.({id:clip.id,mode,frames:clip.frames,seek(t){
     player.pause();select(0);player.seek(t);
     $('go').focus();
   }});
 }
 function choose(){
   ++request;reset();
   const id=Number($('clip').value);
   clip=source.samples.find(x=>x.id===id);
   mode=Number($('setting').value);
   const reading=!!clip.reader;
   text('collection-name',reading?'QNX 8.0  /  LibriSpeech':'QNX 8.0  /  FSD50K');
   text('headline',reading?'This reading came from '+clip.split+'. Compare the original with what got through the muted room.':previousHeadline);
   text('about-file',reading?'Selection · '+clip.why.join(' and ')+'. '+(clip.from_frame?'This part starts '+(clip.from_frame/16000).toFixed(2)+' seconds into the file. ':'')+
     'A background sound can also cause an opening.':about);
   if(reading&&$('books-mode').value!==modes[mode]){
     $('books-mode').value=modes[mode];$('books-mode').dispatchEvent(new Event('change'));
   }
   const link=new URL(location.href);
   link.searchParams.set('clip',String(clip.id));
   link.searchParams.set('test',modes[mode]);
   if(link.href!==location.href)history.replaceState(null,'',link);
   table();
   const result=clip.trials[mode];
   const on=result.opened;
   text('answer',on?'Open for '+(on*.006).toFixed(2)+' seconds.':'Mute stayed on.');
   const names=[...new Set(result.guest.map(([c])=>c).filter(Boolean))].map(k=>kinds[k]);
   text('detail',on?'The guest opened on '+fmt(on)+' of '+fmt(result.blocks)+' blocks. Responses included '+names.join(', ')+'.':
     'The guest kept every block muted. The original sound is still available for comparison.');
   text('first-response',on?fmt(result.first_end_ms)+' ms':'Never');
   text('fraction',result.open_energy_fraction==null?'—':(100*result.open_energy_fraction).toFixed(1)+'%');
   text('level',result.change_db==null?'Silent':(result.change_db>0?'+':'')+result.change_db.toFixed(2)+' dB');
   $('creator').href=clip.original;
   text('creator',clip.title+' · '+clip.by);
   text('state','Checking this file in WebAssembly…');
   try{
     if(!worker){
       worker=new Worker('listen/recorded-worker.js');
       worker.onmessage=ready;worker.onerror=failed;
     }
     worker.postMessage({request,id,mode,digest:clip.sha256,expect:result.web});
   }catch{failed()}
 }
 async function start(){
   try{
     const r=await fetch('../docs/evidence/field/recordings.json');
     if(!r.ok)throw Error();
     source=await r.json();
     const sets=modes.map(k=>source.conditions[k]);
     const x=sets[0].groups.Siren;
     text('headline','Earshot gave the siren response on '+x.siren+' of '+x.files+' files labelled Siren. On '+
         (x.files-x.open)+' of them, every slider stayed muted and the detector never opened the room.');
     text('agreement','On '+fmt(sets.reduce((n,v)=>n+v.all.blocks,0))+' blocks across all tests, QNX and the WebAssembly module disagreed on '+
          fmt(sets.reduce((n,v)=>n+v.all.web_differences,0))+' decisions.');
     previousHeadline=$('headline').textContent;
     const add=(title,options)=>{
       const group=document.createElement('optgroup');group.label=title;
       group.append(...options);$('clip').append(group);
     };
     const readings=await window.EarshotReaders((id,setting)=>{
       $('clip').value=String(id);
       $('setting').value=String(modes.indexOf(setting));
       const target=new URL(location.href);target.hash='first';
       history.replaceState(null,'',target);
       choose();$('clip').focus({preventScroll:true});
       $('first').scrollIntoView({block:'start'});
     });
     $('clip').replaceChildren();
     add('FSD50K',source.samples.map((s,i)=>new Option(titles[i],s.id)));
     if(readings.length){
       add('LibriSpeech',readings.map(s=>new Option(s.label,s.id)));
       source.samples.push(...readings);
     }
     const query=new URLSearchParams(location.search);
     if(source.samples.some(s=>String(s.id)===query.get('clip')))$('clip').value=query.get('clip');
     $('setting').value=String(Math.max(0,modes.indexOf(query.get('test'))));
     for(const k of ['clip','setting','view'])$(k).disabled=false;
     choose();
   }catch{source=null;failed()}
 }
 $buttons.forEach((b,i)=>b.onclick=()=>select(i));
 $('go').onclick=async()=>{
   if(player.playing)player.pause();
   else try{await player.play()}catch{text('state','Playback did not start. Try pressing Play again.')}
 };
 $('jump').onclick=()=>player.seek(Math.max(0,opening*.006-.35));
 $('point').oninput=()=>player.seek(+$('point').value);
 $('view').onchange=table;
 $('setting').onchange=$('clip').onchange=choose;
 $('retry').onclick=()=>source?choose():start();
 window.addEventListener('resize',()=>paint(player.time()));
 window.addEventListener('pagehide',e=>{
   if(e.persisted)player.pause();
   else{++request;worker?.terminate();player.release()}
 });
 start();
})();
