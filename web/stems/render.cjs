/* Exercise the shipped WebAssembly and C bindings without a microphone or a server.
 * Use four Node workers for the bulk check. Keep the order and inputs fixed. */
'use strict';
const {Worker,isMainThread,parentPort,workerData}=require('node:worker_threads');
const {once}=require('node:events'),assert=require('node:assert/strict');
const path=require('node:path'),fs=require('node:fs');
global.window=global;
require('../../site/listen/audio.js');
require('../../site/listen/bank-core.js');
const {digest,assemble,open,combine}=EarshotBank;
const read=n=>fs.readFileSync('site/listen/'+n);
const checkFile='models/downloads/big5/checkpoints/last.pt';
async function load(){
  const args=[read('models/big5.json'),read('models/big5.layout'),read('models/fourier.dft'),fs.readFileSync(checkFile)];
  return {code:read('bank.wasm'),model:await assemble(...args),args};
}
async function controls(){
  const {args,model,code}=await load();
  for(const file of args){
    file[200]^=1;
    await assert.rejects(assemble(...args));
    file[200]^=1;
  }
  for(const file of [model,code]){
    file[300]^=1;
    await assert.rejects(open(code,model));
    file[300]^=1;
  }
  const render=await open(code,model);
  const input=Float32Array.from({length:192*6},(_,i)=>.3*Math.sin(i*.14));
  for(const x of [new Float32Array(0),input.slice(0,-1),new Float32Array(384192)].concat(
      [1.01,Infinity,-Infinity,NaN].map(v=>{const b=input.slice();b[12]=v;return b}))){
    assert.throws(()=>render(1,x));
  }
  for(const g of [-1,4,.3,NaN])assert.throws(()=>render(g,input));
  const first=[0,1,2,3].map(g=>render(g,input));
  const only=input.slice(0,192);
  for(let g=0;g<4;g++){
    const tail=render(g,only),flushed=render(g,new Float32Array([...only,...new Float32Array(192)]));
    for(let h=0;h<5;h++){
      assert.deepEqual(tail.slice(h*96,h*96+96),flushed.slice(h*192,h*192+96));
      assert.deepEqual(tail.slice(h*96,h*96+32),first[g].slice(h*576,h*576+32));
    }
  }
  const reverse=[3,2,1,0].map(g=>render(g,input)).reverse();
  assert.deepEqual(first,reverse);
  const mix=combine(first,input.length/2);
  assert.equal(mix.length,20*576);
  assert.throws(()=>combine(first.slice(1),576));
  assert.throws(()=>combine([...first.slice(0,3),first[0].slice(1)],576));
  assert.throws(()=>combine([...first.slice(0,3),first[0].fill(NaN)],576));
  console.log('Six integrity faults, invalid audio and labels, one-block flush, 20 channels and reverse order passed',await digest(mix));
}
async function listen(){
  const {code,model,group}=workerData;
  const render=await open(code,model);
  parentPort.on('message',room=>{
    const r=render(group,room);
    parentPort.postMessage(r,[r.buffer]);
  });
  parentPort.postMessage('ready');
}
async function batch(folder,quick){
  const manifest=JSON.parse(fs.readFileSync('docs/evidence/full/studio.json'));
  const {code,model}=await load();
  const workers=[];
  try{
    for(let group=0;group<4;group++){
      const w=new Worker(__filename,{workerData:{code,model,group}});
      workers.push(w);
      assert.deepEqual(await once(w,'message'),['ready']);
    }
    const job=async (name,id,count)=>{
      assert(/^[a-z0-9_]+$/.test(name)&&/^scene_\d{4}_[a-z_]+$/.test(id));
      const input=fs.readFileSync('world/out/eval/'+id+'/mix_binaural.wav');
      const room=await EarshotAudio.decode(new Blob([input]),6);
      assert.equal(room.length,96000*2);
      const x=room.slice(0,2*count);
      const begin=performance.now();
      const parts=await Promise.all(workers.map(async w=>{
        const answer=once(w,'message');
        w.postMessage(x);
        return (await answer)[0];
      }));
      const out=combine(parts,count);
      const info={scene:id,frames:count,elapsed_ms:performance.now()-begin,
        input:await digest(x),source:await digest(room),wasm:await digest(out)};
      fs.writeFileSync(path.join(folder,name+'.f32'),out,{flag:'wx'});
      fs.writeFileSync(path.join(folder,name+'.json'),JSON.stringify(info)+'\n',{flag:'wx'});
      console.log(name,info.elapsed_ms.toFixed(1),'ms',info.wasm.slice(0,12));
    };
    if(quick)return await job('smoke',manifest.park.input,96*8);
    await job('reference',manifest.park.input,96*500);
    for(const [name,row] of Object.entries(manifest))await job(name,row.input,96000);
  }finally{await Promise.all(workers.map(w=>w.terminate()))}
}
async function main(){
  if(!isMainThread)return listen();
  if(process.argv[2]==='--controls')return controls();
  assert(['--smoke','--batch'].includes(process.argv[2]));
  const folder=path.resolve(process.argv[3]);
  assert(folder.startsWith(path.resolve('core/out/stems')+path.sep));
  await batch(folder,process.argv[2]==='--smoke');
}
main().catch(e=>{console.error(e);process.exitCode=1});
