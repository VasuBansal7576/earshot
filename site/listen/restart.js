/* A one-shot target on the recorded café sentence. All decisions use
 * received packet positions and QNX event data, never browser timers. */
'use strict';
window.EarshotRestart=(()=>{
  const words=[
    ['ceased',1300,1640],['advance',1860,2220],['leave',3340,3620],['sail',3900,4200],
    ['loose',4200,4500],['shock',5600,6020],['tempest',6360,6820],['capsize',7160,7720]
  ];
  const source='talk_with_friend',prefix=197,end=1530,line=1400;
  // Together these cover the full published stereo input (8.4 seconds).
  const hashes=[
    '41f18ca108599039c150088bb6cfdad435dc3e8a287cc6007b070e35c3e1e3d6',
    '1690c3c50952a9ee7d6edea263efa6d5e226e5d66b3823c4620bc37ddb1ac8ce'
  ];
  async function matches(samples,i){
    if(!(samples instanceof Float32Array)||samples.length!==192*(i?line-prefix:prefix))return false;
    const digest=await crypto.subtle.digest('SHA-256',samples);
    return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')===hashes[i];
  }
  function available(state){
    return state && Number.isSafeInteger(state.ai_pid)&&state.ai_pid>1&&state.ai_ready_pid===state.ai_pid&&
      Number.isSafeInteger(state.small_pid)&&state.small_pid>1&&state.small_ready_pid===state.small_pid&&
      state.small_pid!==state.ai_pid&&state.stopped_pid===0&&
      Number.isSafeInteger(state.source_sessions)&&state.source_sessions>=0&&
      Number.isSafeInteger(state.action_serial)&&state.action_serial>=0;
  }
  function make(name,state){
    const word=words.find(row=>row[0]===name);
    if(!word||!available(state)||state.streaming!==0)return null;
    const [label,start,finish]=word;
    const middle=(start+finish)/2;
    return {label,start,finish,middle,trigger:Math.round(middle/6),
      pid:state.ai_pid,backup:state.small_pid,session:state.source_sessions+1,
      serial:state.action_serial+1,checked:false,sent:false};
  }
  function authorize(plan,state){
    if(plan.sent||!plan.checked||!available(state)||state.streaming!==1||state.source_sessions!==plan.session||
      state.action_serial+1!==plan.serial||state.ai_pid!==plan.pid||state.small_pid!==plan.backup)
      return false;
    plan.sent=true;
    return true;
  }
  // Called only after the complete decision log and packet peaks match.
  // At a held tick the input pointer does not move.
  function measure(plan,info,receipt){
    const e=info.event;
    if(!plan.sent||info.scene!==source||info.first!==prefix||info.blocks!==end-prefix||
      e?.kind!=='kill'||receipt?.serial!==plan.serial||receipt.old!==plan.pid||
      !Number.isSafeInteger(receipt.new)||receipt.new<=1||receipt.new===receipt.old||
      plan.confirmed!==receipt.new)return null;
    const index=info.ticks.findIndex(row=>row[1]>=e.ns);
    if(index<1)return null;
    const [a,t0]=info.ticks[index-1],[b,t1]=info.ticks[index];
    if(!(t1>t0&&t0<=e.ns&&e.ns<=t1&&b>=a&&b<=a+1))return null;
    const fractional=a+(b-a)*(e.ns-t0)/(t1-t0);
    const at=6*(info.first+fractional),offset=at-plan.middle;
    const inside=at>=plan.start&&at<plan.finish;
    let backup=0,room=0,override=0,restored=null,late=0,n=0;
    for(let j=index;j<info.ticks.length;j++){
      const [pos,ns,route,warning]=info.ticks[j];
      if(ns-info.ticks[j-1][1]>12000000)late++;
      if(info.ticks[j-1][0]===pos)continue;
      if(route===2&&(backup||room)){restored=(ns-e.ns)/1e6;break}
      // A previously computed main result may be ready at the signal.
      if(route===2 && ++n>2)break;
      if(route===1)backup++;
      else if(route===0)room++;
      if(route!==2&&warning)override++;
    }
    return {word:plan.label,at,offset,inside,backup,room,override,late,restored,
      interval:(t1-t0)/1e6,held:a===b,old:receipt.old,new:receipt.new};
  }
  function description(plan,r){
    const when=ms=>(ms/1000).toFixed(3)+' s';
    const span=(plan.start/1000).toFixed(3)+'–'+when(plan.finish);
    const where=r.inside?'inside':'outside';
    const window=`Signal ${where} “${plan.label}” at about ${when(r.at).replace(' ','\u00a0')}`;
    const delta=Math.abs(r.offset)<.05?'at the estimated midpoint':
      Math.abs(r.offset).toFixed(1)+' ms '+(r.offset<0?'before':'after')+' the estimated midpoint';
    const change=`Worker ${r.old} → ${r.new}. The signal was ${delta}.`;
    const returned=r.restored===null?'The log did not show a complete fallback and return.':
      `QNX selected the main model again after ${r.restored.toFixed(1)} ms.`;
    const wait=r.held?' The input was held.':'';
    const blocks=n=>n+' '+(n===1?'block':'blocks');
    const used=r.backup?`QNX chose the backup for ${blocks(r.backup)} (${6*r.backup} ms of audio).`:'No backup blocks in this transition.';
    const room=r.room?' It chose the original room for '+blocks(r.room)+'.':'';
    const changed=r.override?' The monitor restored stereo on '+blocks(r.override)+'.':'';
    const routes=`${used}${room}${changed} ${returned}`;
    const late=r.late===1?'One interval around the restart exceeded 12 ms.':r.late+' intervals around the restart exceeded 12 ms.';
    const caveat=`We estimated the position from two output ticks ${r.interval.toFixed(2)} ms apart.${wait} ${late} Word boundaries are approximate. The saved replay starts at ${when(prefix*6)} in this sentence.`;
    return {window,span,change,routes,caveat};
  }
  // Use the original L/R peak envelope on a source-time axis. The signal
  // can fall outside the selected word. Keep both visible, including stalls.
  function zoom(plan,result,room){
    const low=Math.max(prefix*6,Math.min(plan.start,result.at)-270);
    const high=Math.min(end*6,Math.max(plan.finish,result.at)+270);
    const at=ms=>(ms-low)/(high-low);
    const peaks=new Float32Array(340);
    let max=0;
    for(let i=0;i<peaks.length;i++){
      const edge=k=>Math.floor((low-prefix*6+(high-low)*k/peaks.length)*16)*2;
      const endSample=Math.min(room.length,edge(i+1));
      let peak=0;
      for(let k=Math.max(0,edge(i));k<endSample;k++)peak=Math.max(peak,Math.abs(room[k]));
      peaks[i]=peak;max=Math.max(max,peak);
    }
    return {low,high,left:at(plan.start),right:at(plan.finish),mark:at(result.at),peaks,max};
  }
  function chart(box,plan,result,room,span){
    const {low,high,left,right,mark,peaks,max}=zoom(plan,result,room);
    const figure=document.createElement('figure'),canvas=document.createElement('canvas');
    canvas.width=peaks.length*4;canvas.height=166;
    canvas.setAttribute('aria-hidden','true');
    const g=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
    g.fillStyle='#cae0d4';g.fillRect(0,0,w,h);
    g.fillStyle='#83c7ac';g.fillRect(left*w,0,(right-left)*w,h);
    g.fillStyle='#153935';
    peaks.forEach((p,i)=>{
      const y=1.6+Math.round(max>0?64*p/max:0);
      g.fillRect(i*4,h/2-y,3,y*2);
    });
    g.fillStyle='#fffdf7';g.fillRect(mark*w-7,0,14,h);
    g.fillStyle='#a93112';g.fillRect(mark*w-4,0,8,h);
    g.beginPath();g.moveTo(mark*w-16,0);g.lineTo(mark*w+16,0);g.lineTo(mark*w,24);g.fill();
    const caption=document.createElement('figcaption');
    for(const [key,txt] of [['begin',(low/1000).toFixed(2)+' s'],['range',span],['end',(high/1000).toFixed(2)+' s']]){
      const el=document.createElement('span');el.className=key;el.textContent=txt;
      caption.append(el);
    }
    const label=document.createElement('div');
    label.className='scale-label';label.textContent='Room audio · shaded word · red signal';
    figure.append(label,canvas,caption);
    box.append(figure);
  }
  return {words,source,prefix,end,line,make,authorize,matches,measure,description,zoom,chart};
})();
