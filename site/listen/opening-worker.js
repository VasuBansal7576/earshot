'use strict';
importScripts('dsp.js','subset.js');
let engine,parts,full;
self.onmessage=async({data})=>{
  try{
    if(data.bytes){
      if(engine)throw Error();
      engine=await EarshotDSP.instantiate(data.bytes);
      parts=data.parts;full=data.original;
      for(let i=0;i<full.length;i++)full[i]-=data.removed[i];
      postMessage({ready:true});return;
    }
    const {ticket,mask}=data;
    const {sum,kept}=EarshotSubset.source(full,parts,mask);
    const a=EarshotSubset.detect(engine,sum);
    const b=EarshotSubset.detect(engine,kept);
    postMessage({ticket,mask,room:kept,muted:b.out,sum:a.segments,segments:b.segments},
      [kept.buffer,b.out.buffer]);
  }catch{postMessage({error:true})}
};
