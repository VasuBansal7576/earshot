/* Mono reference, stereo interference. The reference never goes to a separator. */
'use strict';
globalThis.EarshotKitchen = (() => {
  const frames=96000, count=1000, length=frames*2, kept=frames-64;
  const gains={'-6':0.5011872336272722,0:1,6:1.9952623149688795};
  const typed=x=>x instanceof Float32Array&&x.every(v=>Math.abs(v)<=1);
  function requireThat(ok,why='The guest recording and its decision log do not match.'){
    if(!ok)throw Error(why);
  }
  function stats(x){
    let sum=0,sq=0,peak=0;
    for(const v of x){
      sum+=v;sq+=v*v;
      peak=Math.max(peak,Math.abs(v));
    }
    return {peak,rms:Math.sqrt(sq/x.length),variance:sq/x.length-(sum/x.length)**2};
  }
  function prepare(line,bed,level){
    requireThat(typed(line)&&line.length>=32000&&line.length<=frames&&stats(line).variance>=1e-7,
      'Choose two to six seconds of clear speech. This sample was too short or too quiet.');
    requireThat(typed(bed)&&bed.length===length&&[-6,0,6].includes(level),'Check the kitchen and voice level.');
    const voice=new Float32Array(frames),room=new Float32Array(length);
    voice.set(line,Math.floor((frames-line.length)/2));
    const relative=stats(bed).rms/stats(voice).rms*gains[level];
    let peak=0;
    for(let i=0;i<length;i++)peak=Math.max(peak,Math.abs(bed[i]+voice[i>>1]*relative));
    requireThat(peak>0&&Number.isFinite(peak),'Empty room.');
    const gain=Math.min(1,.5/peak);
    for(let i=0;i<length;i++)room[i]=gain*(bed[i]+voice[i>>1]*relative);
    // Keep the unscaled reference in the caller, not in a worker request.
    return {voice,room,relative,gain};
  }
  function score(voice,audio){
    let x=0,y=0,xx=0,xy=0,yy=0;
    for(let i=0;i<kept;i++){
      const s=voice[i],m=(audio[i*2]+audio[i*2+1])*.5;
      x+=s;y+=m;xx+=s*s;xy+=s*m;yy+=m*m;
    }
    const p=xx-x*x/kept,q=yy-y*y/kept,c=xy-x*y/kept;
    const a=c*c,b=p*q-a;
    return a>0&&b>0&&p>0&&q>0?10*Math.log10(a/b):null;
  }
  function sound({room,voice},output,aligned=false){
    const tracks=[room.slice(0,kept*2)];
    if(output){
      requireThat(typed(output)&&output.length===length&&output.every(v=>Math.abs(v)<=.501188),
        'Incomplete or invalid speech output.');
      tracks.push(output.slice(aligned?0:128,aligned?kept*2:length));
    }
    const before=score(voice,tracks[0]),after=output?score(voice,tracks[1]):null;
    const reference=new Float32Array(kept*2);
    for(let i=0;i<reference.length;i++)reference[i]=voice[i>>1];
    tracks.push(reference);
    const levels=tracks.map(stats);
    // Attenuate every version to the same RMS. An unusually quiet track
    // lowers the others instead of calling for additional amplification.
    const match=Math.min(.055,...levels.filter(x=>x.rms).map(x=>Math.min(x.rms,.45*x.rms/x.peak)));
    const scale=levels.map(x=>x.rms?match/x.rms:1);
    tracks.forEach((x,j)=>{for(let i=0;i<x.length;i++)x[i]*=scale[j]});
    return {tracks,scale,before,after,delta:after===null||before===null?null:after-before};
  }
  function inspect(info,audio){
    const {ticks,event}=info;
    requireThat(info.schema===1&&info.scene==='kitchen_mix'&&info.engine==='onnxruntime'&&
      info.first===0&&info.blocks===count&&typed(audio)&&audio.length===length&&
      Array.isArray(ticks)&&ticks.length>=count&&ticks.length<=3800);
    const blocks=[],late=[],lanes=[0,0,0];
    let prev=-1,holds=0,overrides=0,max=0,silent=0;
    for(const row of ticks){
      requireThat(Array.isArray(row)&&row.length===5);
      const [pos,t,lane,open,peak]=row;
      requireThat([pos,t,lane,open].every(Number.isSafeInteger)&&pos>=0&&pos<count&&
        lane>=0&&lane<=2&&open>=0&&open<=6&&t>prev&&(prev!==-1||t===0)&&
        Number.isFinite(peak)&&peak>=0&&peak<=.501188);
      if(prev>=0){
        max=Math.max(max,t-prev);
        if(t-prev>12000000)late.push({pos,ns:t-prev});
      }
      prev=t;
      if(pos===blocks.length-1){holds++;continue}
      requireThat(pos===blocks.length);
      let measured=0;
      for(let j=pos*192;j<(pos+1)*192;j++)measured=Math.max(measured,Math.abs(audio[j]));
      requireThat(measured===peak);
      blocks.push({pos,t,lane,open,peak});
      lanes[lane]++;if(open)overrides++;if(!peak)silent++;
    }
    requireThat(blocks.length===count);
    let at=null,start=null,back=null,small=0,raw=0;
    if(event){
      requireThat(event.kind==='kill'&&Number.isSafeInteger(event.ns)&&event.ns>0&&event.ns<=prev);
      const end=ticks.findIndex(row=>row[1]>=event.ns);
      requireThat(end>=1);
      const [a,t0]=ticks[end-1],[b,t1]=ticks[end];
      at=(a+(b-a)*(event.ns-t0)/(t1-t0))*6;
      for(const {t,pos,lane} of blocks){
        if(t<event.ns)continue;
        if(start===null){
          if(t>event.ns+42000000)break;
          if(lane===2)continue;
          start=pos;
        }
        if(lane===2){back=pos;break}
        if(lane===1)small++;else raw++;
      }
    }
    return {blocks,lanes,late,holds,overrides,max,silent,at,start,back,small,raw};
  }
  return {prepare,stats,score,sound,inspect,frames,count};
})();
