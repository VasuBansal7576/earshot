'use strict';
// Read-only companion experiment. Only the existing transport can play sound.
window.EarshotSecond=(()=>{
  const $=id=>document.getElementById(id);
  const write=(id,val)=>{$(id).textContent=val};
  const list=(id,items)=>{
    $(id).replaceChildren(...items.map(str=>{
      const li=document.createElement('li');li.textContent=str;return li;
    }));
  };
  const fmt=n=>n.toLocaleString('en-US');
  const ratio=r=>r.named+' / '+r.files;
  const ms=n=>fmt(n)+' ms';
  const pct=v=>new Intl.NumberFormat('en-US',{style:'percent',maximumFractionDigits:1}).format(v);
  const classes=['','siren','horn','siren and horn'];
  const kinds=['siren','horn','other'];
  const names=['Sirens','Horns','Other'];
  const methods=['rules','learned','both'];
  const digest='8176f3012d00c5fbec6e174e93ac9196e4e14b98cf7e8fc23a26852762d390b6';
  let data,selected;
  function refresh(){
    $('model-clip').hidden=true;
    $('model-seek').onclick=null;
    if(!data||!selected)return;
    const {id,mode,frames,seek}=selected;
    const test=data.examples[id]?.[mode===1?1:0];
    if(!test||test.frames!==frames)return;
    const first=test.events.find(x=>x[3]);
    const count=test.events.filter(x=>x[3]).length;
    const dropped=test.events.filter(x=>x[4]).length;
    const {end_ms:time,energy_left:left}=test.result.any;
    const summary=first?'The model flagged a '+classes[first[3]]+' at '+ms(time)+'. At that point '+
      pct(left)+' of this file’s energy remained.':'No siren or horn flag before the recording ended.';
    write('model-result',summary);
    $('model-bits').replaceChildren(...test.events.map(([, , ,flag,reason])=>{
      const tick=document.createElement('i');
      tick.className=reason?'drop':flag?'flag':'';
      return tick;
    }));
    $('model-bits').hidden=!test.events.length;
    const detail=test.events.length
      ? count+' of '+test.events.length+' windows flagged (tall blue bars). '+
         (dropped?dropped+' discarded. ':'')+'These offline results never change playback.'
      : 'The clip ends before the first window closes.';
    write('model-note',detail);
    $('model-seek').hidden=!first;
    if(first)$('model-seek').onclick=()=>seek(time/1000);
    $('model-clip').hidden=false;
  }
  function table(){
    const [phase,level]=$('model-sample').value.split('-');
    const stats=data.summary[phase][level];
    const tbody=$('model-table').tBodies[0];
    tbody.replaceChildren();
    for(const [i,kind] of kinds.entries()){
      const row=tbody.insertRow();
      const name=document.createElement('th');
      name.scope='row';name.textContent=names[i];row.append(name);
      for(const key of methods)row.insertCell().textContent=ratio(stats[key][kind]);
    }
    write('model-basis',(level==='quiet'?'Rules use the default detector at the lower level.':
      'Rules include the optional horn detector.')+' Both combines the default rules with YAMNet, leaving the old horn option off.');
    write('model-changes','On the other files, the combination added responses on '+stats.added_other.length+
      ' and lost responses on '+stats.removed_other.length+'.');
  }
  const limit=v=>v>100?'off':(v/100).toFixed(2);
  function report(){
    const test=data.summary.check.normal;
    const seen=k=>names[kinds.indexOf(k)]+' · '+test.rules[k].named+' → '+test.both[k].named+
      ' of '+test.rules[k].files;
    const items=[
      ['siren',seen('siren')],['horn',seen('horn')],
      ['other',test.added_other.length+' new on '+test.rules.other.files+' other clips'],
      ['hour','Episodes in the hour · '+data.episodes],
      ['compute','Processing p99 · '+(data.timing.p99_ns/1e6).toFixed(2)+' ms']
    ];
    list('model-criteria',items.map(([key,value])=>value+' · '+(data.criteria[key]?'pass':'miss')));
    const passed=items.filter(([key])=>data.criteria[key]).length;
    write('model-verdict',passed+' of 5 conditions met. '+(data.promising?
      'Next question for a live test — can these decisions arrive in time?':
      'This version fell short in the offline test.'));
    const scores=['siren','horn'].map(k=>{
      const t=data.thresholds[k];
      return k+' '+limit(t.single)+' / '+limit(t.consecutive);
    });
    write('model-thresholds','Score thresholds for one window / two in a row were '+scores.join(' and ')+
      '. Of '+fmt(data.timing.windows)+' windows, '+fmt(data.timing.expired)+' took over 60 ms.');
    $('model-panel').hidden=$('model-details').hidden=false;
    table();
    refresh();
  }
  async function start(){
    $('model-retry').hidden=$('model-panel').hidden=$('model-details').hidden=true;
    write('model-verdict','Checking the comparison…');
    try{
      const r=await fetch('listen/recordings/second.json',{cache:'no-cache'});
      if(!r.ok)throw Error();
      const bytes=await r.arrayBuffer();
      const hash=await crypto.subtle.digest('SHA-256',bytes);
      const got=[...new Uint8Array(hash)].map(n=>n.toString(16).padStart(2,'0')).join('');
      if(got!==digest)throw Error();
      data=JSON.parse(new TextDecoder().decode(bytes));
      report();
    }catch{
      data=null;
      $('model-panel').hidden=$('model-details').hidden=$('model-clip').hidden=true;
      write('model-verdict','The comparison could not be verified. Reload it or use the first experiment above.');
      $('model-retry').hidden=false;
    }
  }
  $('model-sample').onchange=table;
  $('model-retry').onclick=start;
  start();
  return update=>{selected=update;refresh()};
})();
