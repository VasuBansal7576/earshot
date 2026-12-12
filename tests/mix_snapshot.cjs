// Validate bounds, reserved metadata bytes and the sample checksum without opening the GUI.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
require('../site/listen/remix-codec.js');
const {encode,decode,sha}=EarshotRemix;
const join=async b=>await sha(b)+b.toString('base64');
(async()=>{
  const n=96*7,meta={n,offset:454,profile:2,solo:20,kind:2,scene:255,levels:Array.from({length:21},(_,i)=>i-20)};
  const data=Float32Array.from({length:n*22},(_,i)=>Math.fround(.23*Math.sin(i*.21)));
  const code=await encode(meta,data);
  assert.deepEqual(await decode(code),{meta,data});
  assert(!code.includes('<')&&!code.includes('>'));
  const altered=Buffer.from(code.slice(64),'base64');
  altered[altered.length-1]^=1;
  await assert.rejects(decode(code.slice(0,64)+altered.toString('base64')));
  for(const [at,value] of [[0,0],[9,255],[14,1],[16,4],[17,21],[18,4],[19,2],[20,13],[40,128],[41,255],[63,1]]){
    const packet=Buffer.from(code.slice(64),'base64');
    packet[at]=value;
    await assert.rejects(decode(await join(packet)));
  }
  for(const s of [NaN,Infinity,-Infinity,17]){
    const packet=Buffer.from(code.slice(64),'base64');
    packet.writeFloatLE(s,144);
    await assert.rejects(decode(await join(packet)));
  }
  for(const change of [{kind:0,scene:0},{kind:1},{offset:n},{levels:[-12]},{solo:-2},{profile:2.2},{n:0},{n:192096}]){
    await assert.rejects(encode({...meta,...change},data));
  }
  for(const tamper of [code.slice(0,-4),code+'\n</script>',code+'====',code.replace(/^./,'!')])
    await assert.rejects(decode(tamper));
  const snippet=fs.readFileSync('site/listen/remix-template.json');
  const html=JSON.parse(snippet);
  assert.equal(html.split('@@REMIX_DATA@@').length,2);
  assert(!/<script src=|\bfetch\(|\/Users\//.test(html));
  assert(html.includes("connect-src 'none'")&&html.includes('form-action \'none\''));
  const program=html.match(/<script>([\s\S]+)<\/script>/)[1];
  const digest=Buffer.from(await sha(Buffer.from(program)),'hex').toString('base64');
  assert(html.includes("'sha256-"+digest+"'"));
  console.log('PASS numeric mixer round trip, 28 malformed inputs, offline policy and script integrity.');
})().catch(e=>{console.error(e);process.exitCode=1});
