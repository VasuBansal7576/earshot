/* Reconstruct a subset both by adding sources and by subtracting the others.
   No new amplitude normalization or limiting before the detector. */
'use strict';
globalThis.EarshotSubset=(()=>{
  const width=192000;
  const valid=x=>x instanceof Float32Array&&x.length===width&&x.every(Number.isFinite);
  function source(full,list,mask){
    if(!Array.isArray(list)||list.length<1||list.length>10||!list.every(valid)||!valid(full)||
       !Number.isInteger(mask)||mask<0||mask>=2**list.length)throw Error('Invalid source selection.');
    const sum=new Float32Array(width),kept=full.slice();
    list.forEach((channel,i)=>{
      if(mask>>i&1){for(let j=0;j<width;j++)sum[j]+=channel[j]}
      else{for(let j=0;j<width;j++)kept[j]-=channel[j]}
      if(!Number.isFinite(sum[0]+kept[0]))throw Error('Invalid samples.');
    });
    return {sum,kept};
  }
  function runs(x){
    const out=[];
    for(let j=0;j<x.length;j++){
      if(!j||x[j]!==x[j-1])out.push([j+1,x[j]]);
      else out[out.length-1][0]=j+1;
    }
    return out;
  }
  function detect(engine,pcm){
    const {classes,out}=EarshotDSP.render(engine,pcm,{horn:false,roomDB:-60});
    const peak=pcm.reduce((v,x)=>Math.max(v,Math.abs(x)),0);
    return {segments:runs(classes),peak,classes,out};
  }
  return {source,detect,runs};
})();
