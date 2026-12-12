/* A single question needs just four raw members of the measured archives.
 * Check bytes on both sides of inflation and reconstruction. */
'use strict';
window.ReturnAudio=(()=>{
  const length=96000*2*4;
  async function proof(bytes,expected){
    if(!crypto.subtle)throw Error('Use the secure site or the local room to verify recordings.');
    const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    if(Array.from(hash,n=>n.toString(16).padStart(2,'0')).join('')!==expected)
      throw Error('This recording did not match its study. Reload the page to check again.');
  }
  async function bounded(stream,n){
    const out=new Uint8Array(n), reader=stream.getReader();
    let offset=0;
    try{
      for(;;){
        const {value,done}=await reader.read();
        if(done)break;
        if(!value||value.length>n-offset)throw Error('The archive member is too large.');
        out.set(value,offset);offset+=value.length;
      }
    }finally{await reader.cancel().catch(()=>{})}
    if(offset!==n)throw Error('The recording was interrupted. Please retry.');
    return out;
  }
  async function index(digest){
    const r=await fetch('listen/return.json');
    if(!r.ok)throw Error('The study was unavailable.');
    const bytes=await r.arrayBuffer();
    await proof(bytes,digest);
    const data=JSON.parse(new TextDecoder().decode(bytes));
    if(data.boots.length!==4||data.cases.length!==21||data.pairs.length!==2)throw Error('Incomplete study.');
    for(const [i,b] of data.boots.entries()){
      if(b.path!=='../docs/evidence/field/recovery/boot-'+(i+1)+'.zip'||
          !Number.isSafeInteger(b.bytes)||b.bytes<1||b.bytes>36000000)throw Error('Unexpected archive.');
    }
    return data;
  }
  async function versions(boot,selected,signal,allowWhole){
    let archive=null;
    async function member(m){
      if(!Number.isSafeInteger(m.at)||!Number.isSafeInteger(m.length)||m.length<1||m.at<1||
         m.length>length+10000||m.at+m.length>boot.bytes)throw Error('Invalid study index.');
      const end=m.at+m.length-1;
      let body;
      if(!archive){
        const r=await fetch(boot.path,{headers:{Range:'bytes='+m.at+'-'+end},signal});
        if(r.status===206&&r.headers.get('Content-Range')==='bytes '+m.at+'-'+end+'/'+boot.bytes){
          body=await bounded(r.body,m.length);
        }else if(r.status===200&&allowWhole){
          archive=await bounded(r.body,boot.bytes);
          await proof(archive,boot.digest);
        }else{
          await r.body?.cancel();
          if(r.status===200)throw Object.assign(Error('This host needs both complete archives.'),{whole:true});
          throw Error('The server could not return this recording. Try again.');
        }
      }
      if(archive)body=archive.subarray(m.at,end+1);
      await proof(body,m.digest);
      let inflate;
      try{inflate=new DecompressionStream('deflate-raw')}
      catch{throw Error('This browser cannot read the compressed audio. Use a recent browser.')}
      const stream=new Blob([body]).stream().pipeThrough(inflate);
      return bounded(stream,length);
    }
    const restart=boot.clips[selected.name], steady=boot.clips[restart.reference];
    const first=await member(steady);
    await proof(first,steady.signal);
    const second=await member(restart);
    for(let i=0;i<length;i++)second[i]^=first[i];
    await proof(second,restart.signal);
    return [second,first].map(x=>new Float32Array(x.buffer));
  }
  async function load(boots,selected,signal,whole){
    const data=(await Promise.all(boots.map(b=>versions(b,selected,signal,whole)))).flat();
    const scales=data.map(x=>{
      let energy=0,peak=0;
      for(const v of x){
        if(!(Math.abs(v)<=.501188))throw Error('Audio outside the digital ceiling.');
        energy+=v*v;peak=Math.max(peak,Math.abs(v));
      }
      if(!peak)throw Error('Empty recording.');
      return {rms:Math.sqrt(energy/x.length),peak};
    });
    const target=Math.min(.055,...scales.map(x=>.8*x.rms/x.peak));
    data.forEach((x,i)=>{
      const factor=target/scales[i].rms;
      for(let k=0;k<x.length;k++)x[k]*=factor;
    });
    return data;
  }
  return {index,load};
})();
