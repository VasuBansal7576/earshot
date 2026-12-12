/* A mixer snapshot is a fixed 64-byte numeric record and 22 planar Float32
 * channels. No uploaded file names, free text, JSON, models or raw file tags.
 * SHA-256 detects accidental corruption. A file's author is not authenticated. */
'use strict';
globalThis.EarshotRemix=(()=>{
  const magic='EARSMIX1',header=64,max=192000,channels=22;
  const size=n=>header+channels*n*4;
  const integer=(v,a,b)=>Number.isInteger(v)&&v>=a&&v<=b;
  const invalid=()=>Error('This mixer copy is incomplete or damaged.');
  function validate(m,data){
    if(!integer(m.n,96,max)||m.n%96||!integer(m.offset,0,m.n-1)||
      !integer(m.profile,0,3)||!integer(m.solo,-1,20)||!integer(m.kind,0,3)||
      (m.kind<2? !integer(m.scene,0,29)||m.n!==96000 : m.scene!==255)||
      m.levels?.length!==21||!Array.from(m.levels).every(v=>integer(v,-60,12))||
      !(data instanceof Float32Array)||data.length!==m.n*channels||
      !data.every(v=>Number.isFinite(v)&&Math.abs(v)<=16))throw invalid();
  }
  function serial(m,data){
    validate(m,data);
    const out=new Uint8Array(size(m.n)),v=new DataView(out.buffer);
    out.set(new TextEncoder().encode(magic));
    v.setUint32(8,m.n,true);
    v.setUint32(12,m.offset,true);
    out[16]=m.profile;
    v.setInt8(17,m.solo);
    out[18]=m.kind;
    out[19]=m.scene;
    for(let i=0;i<21;i++)v.setInt8(20+i,m.levels[i]);
    new Float32Array(out.buffer,header).set(data);
    return out;
  }
  function parse(bytes){
    if(!(bytes instanceof Uint8Array)||bytes.byteLength<header||
       bytes.byteOffset%4||new TextDecoder().decode(bytes.subarray(0,8))!==magic||
       bytes.subarray(41,header).some(v=>v!==0))throw invalid();
    const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.length);
    const n=v.getUint32(8,true);
    if(n>max||size(n)!==bytes.length)throw invalid();
    const data=new Float32Array(bytes.buffer,bytes.byteOffset+header,channels*n);
    const meta={
      n,offset:v.getUint32(12,true),profile:bytes[16],solo:v.getInt8(17),kind:bytes[18],scene:bytes[19],
      levels:Array.from({length:21},(_,i)=>v.getInt8(20+i))
    };
    validate(meta,data);
    return {meta,data};
  }
  async function sha(bytes){
    if(!globalThis.crypto?.subtle)throw Error('Open this file in a recent desktop browser to verify the audio.');
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
      b=>b.toString(16).padStart(2,'0')).join('');
  }
  function base64(bytes){
    // Each full chunk encodes a whole number of base64 triples.
    const parts=[];
    for(let i=0;i<bytes.length;i+=24576)
      parts.push(btoa(String.fromCharCode(...bytes.subarray(i,i+24576))));
    return parts.join('');
  }
  async function encode(meta,data){
    const bytes=serial(meta,data);
    try{return await sha(bytes)+base64(bytes)}
    finally{bytes.fill(0)}
  }
  async function decode(text){
    if(typeof text!=='string'||text.length<64+Math.ceil(size(96)/3)*4||
       text.length>64+Math.ceil(size(max)/3)*4||!/^([a-f0-9]{64})[A-Za-z0-9+/]+=*$/.test(text))throw invalid();
    const s=atob(text.slice(64)),bytes=new Uint8Array(s.length);
    for(let i=0;i<s.length;i++)bytes[i]=s.charCodeAt(i);
    if(await sha(bytes)!==text.slice(0,64))throw invalid();
    return parse(bytes);
  }
  return Object.freeze({encode,decode,sha});
})();
