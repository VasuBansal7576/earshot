/* Compare both channels with a direct sample-by-sample reference.
 * Use the real app's transfer, ring wrap, erasure and rapid switching. */
'use strict';
const assert=require('node:assert/strict');
global.window=global;
require('../site/listen/audio.js');
require('../site/listen/ab.js');
const ab=new EarshotAB(),history=new EarshotAudio.History(),size=96*2;
const n=5000,room=new Float32Array(n*size),guest=new Float32Array(n*size);
let position=0,expected=0,exact=0,flips=0;
for(let i=0;i<room.length;i++){
  room[i]=(i%2===0?-1:1)*(1-(i%173)/201);
  guest[i]=.43*Math.sin(i*.023);
}
for(let j=0;j<n;j++){
  const ring=position,packet=new ArrayBuffer(8+size*8);
  const a=new Float32Array(packet,8,size),b=new Float32Array(packet,8+size*4,size);
  a.set(room.subarray(ring,ring+size));b.set(guest.subarray(ring,ring+size));
  history.add(a,b);
  const original=j>=211&&(j<640||(j%17>=6&&j%17<=11)||j%47===5);
  flips+=Number(ab.original!==original);ab.original=original;
  ab.render(a,b);
  assert.deepEqual(a,room.subarray(ring,ring+size));
  if(!ab.blend&&j<211){
    assert.deepEqual(b,guest.subarray(ring,ring+size));exact+=b.length;
  }
  for(let i=0;i<size;i++,position++){
    if(!(i%2))expected=Math.max(0,Math.min(192,expected+(original?1:-1)));
    const raw=position<348?0:room[position-348];
    const y=guest[position]*(1-expected/192)+raw*.5*expected/192;
    assert.ok(Math.abs(b[i]-y)<4e-8);
    assert.ok(Math.abs(b[i])<=.5);
  }
  structuredClone(b,{transfer:[packet]});assert.equal(packet.byteLength,0);
}
const [before,after]=history.read();
assert.deepEqual(before,room.slice(-before.length));
assert.deepEqual(after,guest.slice(-after.length));
ab.clear();history.clear();
assert(!ab.tail.some(Boolean)&&!ab.original&&!ab.blend&&!ab.at&&!history.count);
assert.equal(exact,211*size);
console.log('PASS',n,'blocks,',flips,'switches, 174-frame delay,',exact,'unchanged default samples and',2*before.length,'exact saved values');
