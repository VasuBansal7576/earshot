/* Add recordings only after the separate study and its examples are verified. */
'use strict';
window.EarshotReaders=async play=>{
  const $=id=>document.getElementById('books'+(id?'-'+id:''));
  const fmt=n=>n.toLocaleString('en-US');
  try{
    const response=await fetch('../docs/evidence/field/readers/summary.json',{signal:AbortSignal.timeout(10000)});
    if(!response.ok)throw Error();
    const raw=await response.arrayBuffer();
    const code=await crypto.subtle.digest('SHA-256',raw);
    if(Array.from(new Uint8Array(code),x=>x.toString(16).padStart(2,'0')).join('')!==$().dataset.proof)throw Error();
    const {results,samples}=JSON.parse(new TextDecoder().decode(raw));
    const splits=['dev-clean','test-clean'];
    const set=key=>key==='dev-clean'?'Dev':'Test';
    const label=s=>set(s.split)+' · Reader '+s.reader;
    const buttons=[];
    for(const s of samples){
      const b=document.createElement('button'),reason=document.createElement('small');
      const horn=s.why.includes('first horn label')&&s.why.length===1;
      b.textContent=label(s)+' ↑';
      reason.textContent=s.why.join(' · ');
      b.append(reason);
      b.onclick=()=>{
        if(horn)$('mode').value='horn';
        show();
        play(s.id,$('mode').value);
      };
      buttons.push(b);
    }
    function show(){
      const mode=$('mode').value;
      const rows=splits.map(name=>results[name][mode]);
      $('state').textContent='The detector opened for '+fmt(rows[0].open+rows[1].open)+
        ' files by '+(rows[0].readers_open+rows[1].readers_open)+' of 80 readers. Choose a reading to hear it in the player.';
      const body=$('table').tBodies[0];body.replaceChildren();
      rows.forEach((a,i)=>{
        const row=body.insertRow(),head=document.createElement('th');
        head.scope='row';head.textContent=set(splits[i]);row.append(head);
        row.insertCell().textContent=fmt(a.open)+' / '+fmt(a.files);
        row.insertCell().textContent=a.readers_open+' / '+a.readers;
      });
      $('info').textContent=rows.map((a,i)=>set(splits[i])+' · '+fmt(a.episodes)+' episodes in '+
        a.hours.toFixed(2)+' hours ('+a.episodes_per_hour.toFixed(2)+' per hour).').join(' ');
    }
    $('list').replaceChildren(...buttons);$('mode').onchange=show;
    show();$('panel').hidden=false;
    return samples.map(s=>({...s,label:label(s)}));
  }catch{
    $('state').textContent='The readings could not be verified. The separate field recordings are still available.';
    return [];
  }
};
