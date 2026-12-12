/* Exact same room constructor and browser filter as the listening page. */
'use strict';
const fs = require('node:fs'), path=require('node:path');
const assert=require('node:assert/strict');
const base=path.resolve(__dirname,'../../site/listen');
require(path.join(base,'front-core.js'));
require(path.join(base,'table-core.js'));
const {orders,scene,views,frames}=EarshotTable;
const here=path.join(base,'table');
const meta=JSON.parse(fs.readFileSync(path.join(here,'inputs.json')));
const cmp=new WebAssembly.Module(fs.readFileSync(path.join(base,'front.wasm')));
const voices=meta.readers.map(({file})=>{
  const bytes=fs.readFileSync(path.join(here,file));
  return Float32Array.from(new Int16Array(bytes.buffer,bytes.byteOffset,bytes.length/2),v=>v/32768);
});
const [out,select]=process.argv.slice(2);
const write=(k,payload)=>fs.writeFileSync(path.join(out,k),payload,{flag:'wx'});
const stacked=tracks=>Buffer.concat(tracks.map(x=>Buffer.from(x.buffer,x.byteOffset,x.byteLength)));
let written=0;
for(const order of orders)for(const db of [-6,0,6]){
  const key=order+'_'+db;
  if(select&&select!==key)continue;
  const room=scene(meta.ir,voices,order,db);
  assert.equal(room.n,frames);
  const front=room.rooms.map(x=>SpatialFilter.run(cmp,x).voice);
  const {tracks,scores,level}=views(room,front);
  assert.equal(tracks.length,7);
  for (const x of tracks){
    assert.equal(x.length,2*(frames-64));
    let sum=0;
    for(const v of x){
      assert.ok(Math.abs(v)<=.49);sum+=v*v;
    }
    assert.ok(Math.abs(Math.sqrt(sum/x.length)-level)<1e-7);
  }
  write(key+'.stereo',stacked(room.rooms));
  write(key+'.ref',stacked(room.target));
  write(key+'.estimate',stacked(front));
  write(key+'.json',JSON.stringify({scores,level}));
  written++;
}
assert.equal(written,select?1:18);
