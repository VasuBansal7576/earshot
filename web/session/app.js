/* Everything here, including the codec inputs, stays inside the opened page. */
(() => {
'use strict';
const el=id=>document.getElementById(id);
const {audio,practice,forms,items,modes,version}=JSON.parse(el('material').textContent);
el('material').remove();
const phrases=new Map(items.map(item=>[item.id,item]));
const rooms=['Café','Street','Kitchen','Park','At home','Conversation'];
const labels={room:'Original room',fit:'Fit only',speech:'Speech',combined:'Speech in front'};
const unknown='Couldn’t tell';
const hex=bytes=>Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join('');
const text=(id,value)=>{el(id).textContent=value};
function add(parent,tag,value){
  const node=document.createElement(tag);
  if(value!==undefined)node.textContent=value;
  parent.appendChild(node);
  return node;
}
function show(id){
  for(const key of ['welcome','trial','break','finish'])el(key).hidden=key!==id;
  el('end').hidden=id==='welcome';
  el('sources').open=false;
  window.scrollTo(0,0);
  el(id).querySelector('h1,h2').focus({preventScroll:true});
}

let current=null, run=null, phase='welcome', readId=0;
function stop(){
  if(!current)return;
  const a=current;
  current=null;
  a.onended=a.onpause=a.onerror=a.ontimeupdate=null;
  a.pause();
  a.removeAttribute('src');
  a.load();
}
function cue(data,end,fail,progress){
  stop();
  const a=current=new Audio('data:audio/mpeg;base64,'+data);
  const done=ok=>{
    if(a!==current)return;
    stop();
    if(ok)end();else fail();
  };
  a.onended=()=>done(true);
  a.onerror=()=>done(false);
  a.onpause=()=>{ if(a===current&&!a.ended)done(false) };
  if(progress)a.ontimeupdate=()=>{
    if(a===current&&a.duration>0)progress(a.currentTime/a.duration);
  };
  try{a.play().catch(()=>done(false))}catch{done(false)}
}
function resetPractice(error=false){
  stop();
  text('practice','Play a sample');
  text('practice-help',error?'Playback stopped. Try opening the page in a browser with MP3 support.':
    '“I’ve been ready to go anywhere for six months.”');
}
el('practice').onclick=()=>{
  if(current){resetPractice();return}
  text('practice','Stop sample');
  cue(practice,()=>resetPractice(),()=>resetPractice(true));
};

function trial(){
  phase='ready';
  const n=run.answers.length, q=forms[run.form][n];
  text('round','Round '+(1+Math.floor(n/6))+' of 4');
  text('count','Form '+run.form+' / '+(n+1)+' of 24');
  text('scene',rooms[q.item%6]);
  text('question',phrases.get(q.item).question);
  el('steps').replaceChildren();
  for(let i=0;i<6;i++)add(el('steps'),'i').className=i<n%6?'done':i===n%6?'here':'';
  el('choices').hidden=true;
  el('options').replaceChildren();
  el('player').hidden=false;
  el('bar').style.transform='scaleX(0)';
  text('verb','Play once');
  text('status','Listen for the first voice. Choose an answer when the clip ends.');
  show('trial');
}
function markInterruption(){
  if(phase!=='playing')return;
  stop();
  const n=run.answers.length;
  run.stops=run.stops.slice(0,n)+'1'+run.stops.slice(n+1);
  phase='ready';
  text('status','Playback stopped. You can finish for your own review. This form will be excluded from group results.');
  el('bar').style.transform='scaleX(0)';
  text('verb','Try again');
}
function choose(position){
  if(phase!=='answer')return;
  run.answers+=position;
  el('options').replaceChildren();
  const n=run.answers.length;
  if(n===24){finish();return}
  if(n%6){trial();return}
  phase='break';
  text('round-count',n+' of 24 · Round '+n/6+' complete');
  text('count','Form '+run.form+' / '+n+' of 24');
  text('resume','Start round '+(1+n/6));
  show('break');
}
function answer(q){
  if(phase!=='playing')return;
  phase='answer';
  el('player').hidden=true;
  el('choices').hidden=false;
  const item=phrases.get(q.item);
  [...q.choices.map(k=>item.answers[k]),unknown].forEach((option,i)=>{
    const b=add(el('options'),'button',option);
    b.onclick=()=>choose(i===3?'?':String(i));
  });
  el('options').firstElementChild.focus();
}
el('play').onclick=()=>{
  if(phase==='playing'){markInterruption();return}
  if(phase!=='ready')return;
  const q=forms[run.form][run.answers.length];
  phase='playing';
  text('verb','Stop clip');
  text('status','Listening…');
  cue(audio[q.item][q.mode],()=>answer(q),markInterruption,
    t=>{el('bar').style.transform='scaleX('+Math.min(1,t)+')'});
};
el('resume').onclick=trial;
function clearResults(){
  ++readId;
  el('files').value='';
  el('analysis').replaceChildren();
  el('clear').hidden=true;
}
el('begin').onclick=()=>{
  resetPractice();
  clearResults();
  el('analyze').open=false;
  run={version,form:document.querySelector('input[name=form]:checked').value,
       code:hex(crypto.getRandomValues(new Uint8Array(16))),answers:'',stops:'0'.repeat(24)};
  trial();
};
function details(entry){
  return forms[entry.form].map((q,i)=>{
    const item=phrases.get(q.item);
    const index=q.choices[entry.answers[i]];
    return {item,mode:q.mode,right:index===0,unclear:entry.answers[i]==='?',
      selected:item.answers[index]??unknown,interrupted:entry.stops[i]==='1'};
  });
}
function table(parent,rows){
  const t=add(parent,'table');
  add(t,'caption','Correct and uncertain answers out of '+rows.length/4+' per setting');
  const h=add(add(t,'thead'),'tr');
  for(const title of ['Setting','Correct','Unsure'])add(h,'th',title).scope='col';
  const body=add(t,'tbody');
  for(const mode of modes){
    const group=rows.filter(r=>r.mode===mode),tr=add(body,'tr');
    add(tr,'th',labels[mode]).scope='row';
    add(tr,'td',group.filter(r=>r.right).length);
    add(tr,'td',group.filter(r=>r.unclear).length);
  }
}
function finish(){
  phase='finish';
  const rows=details(run);
  text('count','All four rounds');
  text('complete','Form '+run.form+' / 24 answers');
  text('total',rows.filter(r=>r.right).length+' details caught.');
  table(el('results'),rows);
  el('interrupted').hidden=!run.stops.includes('1');
  text('interrupted','At least one clip was interrupted. These answers are for your own review only.');
  for(const {item,mode,selected,right,interrupted} of rows){
    const li=add(el('lines'),'li');
    add(li,'strong',item.lead);
    add(li,'span',rooms[item.id%6]+' · '+labels[mode]+(interrupted?' · Interrupted':''));
    add(li,'span',item.question+' You chose “'+selected+'”. '+(right?'Correct.':'Answer — '+item.answers[0]+'.'));
  }
  text('receipt','');
  show('finish');
}
async function hash(data){
  return hex(new Uint8Array(await crypto.subtle.digest('SHA-256',
    new TextEncoder().encode(JSON.stringify(data)))));
}
el('save').onclick=async()=>{
  const record=run;
  try{
    const sha256=await hash(record);
    if(run!==record||phase!=='finish')return;
    const file=new Blob([JSON.stringify({record,sha256})+'\n'],{type:'application/json'});
    const a=document.createElement('a');
    a.href=URL.createObjectURL(file);
    a.download='Earshot-'+record.form+'-'+record.code.slice(0,10)+'.json';
    document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
    text('receipt','Download requested. Check your downloads before clearing the page.');
  }catch{
    text('receipt','This browser can’t create a checked file. Open the downloaded page or use a secure browser connection next time.');
  }
};

async function validate(file){
  if(file.size>2048)throw Error('size');
  const obj=JSON.parse(await file.text()),r=obj.record;
  const valid=(s,pattern)=>typeof s==='string'&&pattern.test(s);
  if(Object.keys(obj).sort().join(',')!=='record,sha256'||
     Object.keys(r).sort().join(',')!=='answers,code,form,stops,version'||
     r.version!==version||!valid(r.form,/^[A-D]$/)||!valid(r.code,/^[0-9a-f]{32}$/)||
     !valid(r.answers,/^[012?]{24}$/)||!valid(r.stops,/^[01]{24}$/)||
     obj.sha256!==await hash(r))throw Error('format');
  return r;
}
el('files').onchange=async ev=>{
  const files=Array.from(ev.currentTarget.files);
  clearResults();
  if(!files.length)return;
  el('clear').hidden=false;
  if(files.length>500){text('analysis','Choose at most 500 files at a time.');return}
  if(!crypto.subtle){text('analysis','Open the downloaded page or use a secure connection to verify these files.');return}
  const stamp=readId,seen=new Set(),formsUsed={A:0,B:0,C:0,D:0},all=[];
  let invalid=0,duplicate=0,interrupted=0;
  text('analysis','Checking files locally…');
  for(const file of files){
    let r;
    try{r=await validate(file)}catch{invalid++;continue}
    if(stamp!==readId)return;
    if(seen.has(r.code)){duplicate++;continue}
    seen.add(r.code);
    if(r.stops.includes('1')){interrupted++;continue}
    formsUsed[r.form]++;
    all.push(...details(r));
  }
  if(stamp!==readId)return;
  const box=el('analysis');
  box.replaceChildren();
  add(box,'p',Object.entries(formsUsed).map(([k,n])=>'Form '+k+' × '+n).join(' · '));
  add(box,'p',invalid+' invalid or incompatible · '+duplicate+' repeated · '+interrupted+' interrupted');
  if(all.length&&new Set(Object.values(formsUsed)).size===1){
    table(box,all);
    add(box,'p','Counts from '+all.length/24+' complete sessions. Descriptive only. Different listeners, rooms and choices can change the results.');
  }else add(box,'p','Choose equal numbers of valid forms A, B, C and D to see totals.');
};
el('clear').onclick=()=>{clearResults();el('files').focus()};
function forget(){
  stop();
  phase='welcome';
  run=null;
  clearResults();
  for(const id of ['options','lines','results','question','total','receipt'])el(id).replaceChildren();
  for(const detail of document.querySelectorAll('details'))detail.open=false;
  el('interrupted').hidden=true;
  text('count','First listen / 24 details');
  show('welcome');
}
el('forget').onclick=forget;
el('end').onclick=()=>{markInterruption();el('confirm').showModal()};
el('stay').onclick=()=>el('confirm').close();
el('discard').onclick=()=>{el('confirm').close();forget()};
function suspend(){
  if(phase==='playing')markInterruption();
  else if(phase==='welcome'&&current)resetPractice();
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend()});
window.addEventListener('pagehide',()=>{suspend();forget()});
})();
