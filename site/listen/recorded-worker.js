'use strict';
importScripts('dsp.js','recorded-core.js');
let moduleReady;
const audio=new Map();
async function bytes(path){
  const r=await fetch(path);
  if(!r.ok)throw Error('Cannot open '+path);
  return r.arrayBuffer();
}
async function checked(path,expected){
  const data=await bytes(path);
  const hash=await crypto.subtle.digest('SHA-256',data);
  const hex=[...new Uint8Array(hash)].map(n=>n.toString(16).padStart(2,'0')).join('');
  if(hex!==expected)throw Error('The recording failed verification.');
  return new Int16Array(data);
}
self.onmessage=async({data:{id,request,mode,digest,expect}})=>{
  try{
    moduleReady??=bytes('earshot.wasm').then(EarshotDSP.instantiate).catch(e=>{moduleReady=null;throw e});
    if(!audio.has(id)){
      audio.set(id,checked('recordings/'+id+'.pcm',digest).catch(e=>{audio.delete(id);throw e}));
    }
    const [w,x]=await Promise.all([moduleReady,audio.get(id)]);
    const {classes,original,muted}=EarshotRecording.replay(w,x,mode);
    let count=0;
    for(const [code,n] of expect){
      for(let i=0;i<n;i++)if(classes[count++]!==code)throw Error('Decision mismatch');
    }
    if(count!==classes.length)throw Error('Incomplete replay');
    self.postMessage({request,original,muted,classes},[original.buffer,muted.buffer,classes.buffer]);
  }catch(e){
    self.postMessage({request,failed:true});
  }
};
