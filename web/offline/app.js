'use strict';
(()=>{
 const $=id=>document.getElementById(id);
 const txt=(id,s)=>{if($(id).textContent!==s)$(id).textContent=s};
 const data=JSON.parse($('recordings').textContent);
 $('recordings').remove();
 const viz=$('wave'),seek=$('seek'),slides=[...document.querySelectorAll('[data-mode]')];
 const order=slides.map(b=>b.dataset.mode), colors=['#fdfcf7','#ff996f','#baffde'];
 const replay=['a','b','play','again','jump','seek'];
 const unpack=s=>{
   const str=atob(s), u=new Uint8Array(str.length);
   for(let i=0;i<str.length;i++)u[i]=str.charCodeAt(i);
   return u.buffer;
 };
 const floats=s=>new Float32Array(unpack(s));
 const score=n=>n.toFixed(3),seconds=n=>n.toFixed(2)+' s';
 const player=new EarshotPlayer(tick,.32);
 let mode='',revision=0,pair=false,alert=null,opening=-1,decode=null,dsp=null,front=null;
 let choice=0,previous='',windowEnd=0;
 const take=data.crash;
 const spot=EarshotSpot(()=>take,()=>player.time());
 let revealed=false;
 const playing=$('play').querySelector('span'), playIcon=$('play').querySelector('path');
 const repeat=EarshotRepeat({
   tracks:()=>player.data?.slice(mode==='listen'&&!$('simulate').checked?2:0).slice(0,2),
   second:'Earshot',position:()=>player.time(),level:()=>player.volume,
   pause:()=>{pair=false;player.pause()}
 });
 player.addEventListener('play',()=>repeat.stop());

 function message(error){
   $('error').hidden=!error;
   txt('error',error||'');
 }
 function reset(){
   repeat.clear();
   spot.clear();revealed=false;$('lane').hidden=true;
   player.clear();
   player.speed=1;
   alert=null;pair=false;windowEnd=0;opening=-1;
   $('marks').replaceChildren();
   for(const k of replay)$(k).disabled=true;
   seek.value='0';$('needle').style.left='0';
   $('answer').open=false;
   txt('state','Preparing audio…');txt('time','');txt('facts','');
   message('');draw();
   playButton(false);
   setChannel(0);
   return ++revision;
 }
 function playButton(active){
   const text=active?'Pause':'Play';
   if(playing.textContent!==text){
     playing.textContent=text;
     playIcon.setAttribute('d',active?'M4 2h4v16H4zM12 2h4v16h-4z':'M4 2L18 10L4 18Z');
   }
 }
 function setChannel(i){
   repeat.stop();
   choice=i;
   spot.enable(mode==='crash'&&i===1);
   for(const [j,id] of ['a','b'].entries())$(id).setAttribute('aria-pressed',String(j===i));
   if(player.data){
     player.select(mode==='listen'&&!$('simulate').checked?i+2:i);
     draw();tick(player.time(),player.playing);
   }
 }
 function tick(t,run){
   if(!player.data)return;
   if(windowEnd&&run&&t>=windowEnd){
     windowEnd=0;
     player.pause();
     player.seek(t,1);
     return;
   }
   const i=spot.blockAt(t);
   const progress=t/player.duration;
   seek.value=String(Math.round(progress*10000));
   $('needle').style.left=100*progress+'%';
   txt('time',seconds(t)+' / '+seconds(player.duration));
   let label=$(choice?'b':'a').textContent;
   if(pair)label+=' · 1 of 2';
   if(mode==='alarm'&&alert&&choice===1){
     const block=Math.min(Math.floor((t+(alert.original ? .004 : 0))/.006),alert.classes.length-1);
     label=EarshotDSP.names[alert.classes[block]];
   }
   if(mode==='crash'&&choice===1&&revealed)label=['Room','Backup','Main'][Number(take.sequence[i])]+' · block '+i;
   if(mode==='crash'&&player.speed!==1)label+=' · ¼×';
   txt('state',label);
   const position=label+' at '+t.toFixed(1)+' seconds';
   if(previous!==position){seek.setAttribute('aria-valuetext',position);previous=position}
   playButton(run);
 }
 function draw(){
   const d=Math.min(2,window.devicePixelRatio||1);
   const w=viz.width=Math.round(viz.clientWidth*d),h=viz.height=Math.round(viz.clientHeight*d);
   const ctx=viz.getContext('2d');
   if(!w||!h||!player.data)return;
   const x=player.data[player.channel], num=Math.floor(w/(4*d)), peaks=new Float32Array(num);
   let high=.01;
   for(let i=0;i<x.length;i++){
     const p=Math.floor(i*num/x.length);
     peaks[p]=Math.max(peaks[p],Math.abs(x[i]));high=Math.max(high,peaks[p]);
   }
   const step=w/num;
   for(let j=0;j<num;j++){
     const y=peaks[j]?Math.max(d,.416*h*Math.sqrt(peaks[j]/high)):d*.5;
     ctx.fillStyle=peaks[j]?(choice?'#baffde':'#dce8ff'):'#668087';
     ctx.fillRect(j*step,.465*h-y,step*.65,y*2);
   }
   if(mode==='crash'&&revealed){
     ctx.fillStyle='#ff996f';
     ctx.fillRect(take.marker_s*w/player.duration,0,2*d,h);
   }
 }
 function band(items,color){
   const marks=$('marks');marks.replaceChildren();
   let start=0;
   for(let i=1;i<=items.length;i++){
     if(i<items.length&&items[i]===items[start])continue;
     const part=document.createElement('i');
     part.style.flex=String(i-start);part.style.background=color(items[start]);marks.append(part);
     start=i;
   }
 }
 function request(){
   player.play().catch(()=>message('Playback did not start. Press Play to retry at a low volume.'));
 }
 function rewind(t=0,speed=1,end=0){
   pair=false;
   player.pause();windowEnd=end;
   player.seek(t,speed);request();
 }
 function jump(){
   if(mode==='listen'||mode==='front'){
     player.pause();windowEnd=0;setChannel(0);player.seek(0,1);pair=true;request();
   }else if(mode==='alarm'){
     setChannel(1);rewind(Math.max(0,opening*.006-.21));
   }else{
     if(!revealed)reveal();
     else replayAt(take.first);
   }
 }
 player.addEventListener('ended',()=>{
   if(pair){pair=false;setChannel(1);request()}
 });
 $('play').onclick=()=>{
   if(player.playing)player.pause();
   else request();
 };
 $('again').onclick=()=>rewind();
 $('jump').onclick=jump;
 function replayAt(block){
   setChannel(1);
   rewind(Math.max(0,block*.006-.35),.25,Math.min(player.duration,(block+take.last-take.first)*.006+.35));
 }
 $('your-spot').onclick=()=>replayAt(spot.block);
 $('a').onclick=()=>{pair=false;setChannel(0)};
 $('b').onclick=()=>{pair=false;setChannel(1)};
 $('simulate').onchange=()=>{setChannel(choice);if(player.data)repeat.set('Earshot')};
 seek.oninput=()=>{windowEnd=0;pair=false;player.seek(player.duration*seek.value/10000,1)};
 seek.onkeydown=e=>{
   if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;
   e.preventDefault();windowEnd=0;pair=false;
   player.seek(player.time()+(['ArrowRight','ArrowUp'].includes(e.key)?.25:-.25),1);
 };
 new ResizeObserver(draw).observe(viz);
 function prepared(a,b,tracks,initial=0){
   txt('a',a);txt('b',b);
   for(const id of replay)$(id).disabled=false;
   player.set(tracks);setChannel(initial);
   if(mode==='listen'||mode==='front')repeat.set(b);
   if(mode==='alarm')$('jump').disabled=opening<0;
 }
 async function music(bytes){
   decode??=new OfflineAudioContext(2,1,16000);
   const a=await decode.decodeAudioData(unpack(bytes));
   if(a.numberOfChannels!==2||a.sampleRate!==16000||a.length<92000||a.length>99000)throw Error('Unexpected audio format.');
   const x=new Float32Array(a.length*2),l=a.getChannelData(0),r=a.getChannelData(1);
   for(let i=0;i<a.length;i++){x[i*2]=l[i];x[i*2+1]=r[i]}
   return x;
 }
 async function listen(stamp){
   const item=data.listen[$('scene').selectedIndex];
   txt('source','Listen for a detail');txt('question',item.question);
   txt('words',item.phrase);txt('jump','Play both');
   const tracks=await Promise.all(item.clips.map(music));
   if(stamp!==revision)return;
   const length=Math.min(...tracks.map(x=>x.length));
   if(tracks.some(x=>x.length-length>2304))throw Error('The audio clips do not align.');
   prepared('Original','Earshot',tracks.map(t=>t.subarray(0,length)));
   txt('facts','Matched loudness · HASPI '+item.score.map(score).join(' → '));
 }
 async function aim(stamp,file){
   txt('jump','Play both');
   $('forget').hidden=!file;
   txt('source',file?'Private file':'Room '+data.front.seed);
   txt('front-tag',file?'In this browser · Stereo only':'QNX 8.0 · Two voices');
   txt('question',file?'Can you pick out what’s ahead?':'One person is in front. The second is '+Math.round(Math.abs(data.front.angle))+'° to the '+(data.front.angle>0?'left.':'right.'));
   if(file){
     front??=WebAssembly.compile(unpack(data.spatial));
     const [module,room]=await Promise.all([front,EarshotAudio.decode(file,30)]);
     if(stamp!==revision)return;
     const {voice}=SpatialFilter.run(module,room),n=voice.length-64;
     const tracks=SpatialFilter.match([room.slice(0,n*2),SpatialFilter.expand(voice,n,64)]);
     prepared('Your room','In front',tracks);
     txt('facts','Matched levels · Local filter only · No fitting or warning monitor');
   }else{
     const tracks=SpatialFilter.match(data.front.clips.map(floats));
     prepared('Both voices','In front',tracks);
     const compare=data.front.stats;
     txt('facts','Forward scored higher in '+compare.forward_minus.speech.higher+' of '+compare.n+' simulated rooms.');
   }
 }
 function recorded(w,record) {
   const pcm=new Int16Array(unpack(record.pcm));
   alert=EarshotRecording.replay(w,pcm,record.mode);
   const guest=record.guest.flatMap(([code,n])=>Array(n).fill(code));
   const same=guest.length===alert.classes.length&&alert.classes.every((c,i)=>guest[i]===c);
   opening=alert.classes.findIndex(x=>x!==0);
   txt('source','FSD50K · '+record.sid);
   txt('question','Play the room. Switch to All muted. Does the sound get through?');
   txt('detector',opening<0?'No opening. The entire output stayed silent.':
     EarshotDSP.names[alert.classes[opening]]+' at '+(opening+1)*6+' ms from the start of the clip.');
   band(alert.classes,c=>c?'#ff996f':'#435a66');
   prepared('Room','All muted',[alert.original,alert.muted],0);
   txt('facts',(record.mode===2?'Horn on':'Default')+' · '+(same?
     'All '+guest.length.toLocaleString('en-US')+' decisions matched QNX.':'Browser decisions differ from QNX.'));
 }
 async function guard(stamp){
   txt('source','Mute test');txt('jump','Find alert');
   txt('question','Do you hear anything with every slider muted?');
   dsp??=EarshotDSP.instantiate(unpack(data.core));
   const w=await dsp;
   if(stamp!==revision)return;
   const sound=$('tone').value;
   const record=data.field[sound];
   $('left').parentElement.hidden=!!record;
   if(record)return recorded(w,record);
   const input=EarshotDSP.example(new Int16Array(unpack(data.bed)),sound,1,$('left').checked?'left':'right');
   alert=EarshotDSP.render(w,input,{horn:true,roomDB:-60});
   opening=alert.classes.findIndex(x=>x!==0);
   const expected={wail:1,low:2,co:3,horn:4,chime:0,music:0}[sound];
   const named=alert.classes.findIndex(x=>x===expected);
   const delay=i=>Math.round((i-150)*6)+' ms';
   let result;
   if(opening<0)result=expected?'Missed warning. The mute held.':'The monitor stayed closed. Compare with the room.';
   else if(!expected)result='False alert. The monitor opened for '+EarshotDSP.names[alert.classes[opening]].toLowerCase()+
       ' after '+delay(opening)+'. The input was '+(sound==='chime'?'a chime.':'music.');
   else result='Sound returned after '+delay(opening)+'. '+(named<0?'The monitor missed the correct label.':
       EarshotDSP.names[expected]+' identified after '+delay(named)+'.');
   txt('detector',result);
   band(alert.classes,c=>c?'#ff996f':'#435a66');
   prepared('Room','All muted',[alert.room,alert.out],1);
   const r=data.warning;
   txt('facts',r.detected+' of '+r.events+' scripted warnings identified. Some onsets were lost.');
 }
 function crash(){
   txt('source','QNX output · 8.4 s');txt('jump','Reveal');
   txt('question','When did the backup take over?');
   txt('crash-note','Play the QNX output. Mark a change as you hear it or drag the playhead back. Choose Reveal to see the recorded switch.');
   prepared('Input','QNX output',take.clips.map(floats),1);
   txt('facts',take.received.toLocaleString('en-US')+' blocks returned · '+take.silent+' silent · '+take.over_12ms+' intervals over 12 ms');
 }
 function reveal(){
   revealed=true;spot.reveal();$('lane').hidden=false;
   txt('source','Word 15 · Process restart');txt('jump','Sail at ¼×');
   $('question').replaceChildren('“…why do we yet leave that ');
   const mark=document.createElement('mark');mark.textContent='sail';
   $('question').append(mark,' loose…”');
   txt('crash-note','The backup carried '+take.small+' blocks, or '+take.small*6+' ms of audio. The orange line marks the stop. Replay at quarter speed to follow the switch.');
   band(take.sequence,k=>colors[Number(k)]);draw();
   tick(player.time(),player.playing);
 }
 async function show(next,file=null){
   if(!order.includes(next))return;
   const stamp=reset();
   mode=next;
   for(const b of slides){
     const active=b.dataset.mode===mode;
     b.setAttribute('aria-pressed',String(active));$(b.dataset.mode).hidden=!active;
   }
   for(const [key,ids] of Object.entries({listen:['simbox','scene-label'],front:['filebox'],alarm:['tone-label','earbox'],crash:['pinbox']})){
     for(const id of ids)$(id).hidden=key!==mode;
   }
   txt('next',mode==='crash'?'Back to the start ↺':'Next · '+slides[order.indexOf(mode)+1].lastChild.textContent.trim()+' →');
   try{
     if(next==='listen')await listen(stamp);
     if(next==='front')await aim(stamp,file);
     if(next==='alarm')await guard(stamp);
     if(next==='crash')crash();
   }catch(e){
     if(stamp!==revision)return;
     txt('state','No audio loaded');
     message(e.message||'Choose a different example or open in a recent browser.');
   }
 }
 function move(next){
   if(mode===next&&player.data)return;
   show(next);
 }
 for(const b of slides)b.onclick=()=>move(b.dataset.mode);
 $('next').onclick=()=>{
   const idx=(order.indexOf(mode)+1)%order.length;
   move(order[idx]);
   slides[idx].focus({preventScroll:true});
   $('chapters').scrollIntoView({block:'start'});
 };
 $('scene').onchange=()=>show('listen');
 $('tone').onchange=$('left').onchange=()=>show('alarm');
 $('usefile').onclick=()=>{repeat.stop();player.pause();$('file').click()};
 $('file').onchange=()=>{
   const f=$('file').files[0];
   $('file').value='';
   if(f&&mode==='front')show('front',f);
 };
 $('forget').onclick=()=>{show('front');$('usefile').focus()};
 document.querySelector('.brand').onclick=e=>{
   e.preventDefault();move('listen');$('chapters').scrollIntoView({block:'start'});
 };
 const sums=data.hearing,m=sums.means;
 txt('outcome','On 30 simulated scenes with the moderate profile, the mean HASPI score rose from '+
   score(m.unaided)+' to '+score(m.earshot)+'. It improved in '+sums.earshot_minus.unaided.improved+
   ' scenes and fell in '+sums.earshot_minus.unaided.worse+'. Try Café 12 for one of those misses.');
 const done=data.audit.filter(k=>k.result==='PASS').length;
 txt('tally',done+' passed · '+(data.audit.length-done)+' missed');
 for(const item of data.audit){
   const li=document.createElement('li'),title=document.createElement('strong'),body=document.createElement('small');
   title.textContent=item.result;
   if(item.result!=='PASS')title.className='miss';
   body.textContent=item.detail;
   li.append(title,item.title,body);$('checks').append(li);
 }
 txt('readers','Readers and source IDs · '+data.listen.map(x=>x.speaker+' ('+x.source+')').join(', ')+
   '. Two-voice example · '+data.front.sources.join(', ')+'. Restart · '+take.speech+'.');
 for(const item of [...data.ambient,...Object.values(data.field)]){
   const li=document.createElement('li'),a=document.createElement('a');
   a.href=item.source_url;a.textContent=item.title+' by '+item.author;
   li.append(a);$('ambient').append(li);
 }
 for(const a of document.querySelectorAll('a[href^="https:"]')){
   a.target='_blank';a.rel='noopener noreferrer';
 }
 // Leave no recording or user-supplied sample active on a history restore.
 addEventListener('pagehide',()=>{++revision;player.clear();$('file').value=''});
 addEventListener('pageshow',e=>{if(e.persisted)show(mode)});
 show(order.includes(location.hash.slice(1))?location.hash.slice(1):'listen');
})();
