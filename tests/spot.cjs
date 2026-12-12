/* Run the shared reveal against every start and last sample of each block. */
'use strict';
const assert=require('node:assert/strict');
const {takes}=require('../site/listen/crash/index.json');
const ui=Object.fromEntries(['pin','mark-spot','heard-none','spot-text','spot-result','spot-controls','your-spot']
  .map(k=>[k,{style:{},setAttribute(name,value){this[name]=value}}]));
global.window=global;
global.document={getElementById:id=>ui[id]};
require('../site/listen/spot.js');
let sample,take,count=0;
const spot=EarshotSpot(()=>take,()=>sample/16000);
for(take of takes){
  const runs=Array.from(take.sequence.matchAll(/1+/g));
  const longest=runs.sort((a,b)=>b[0].length-a[0].length)[0];
  assert.equal(longest.index,take.first);
  assert.equal(longest.index+longest[0].length,take.last);
  for(let i=0;i<take.received;i++){
    assert.equal(spot.blockAt(i*.006),i);
    for(sample of [96*i,96*i+95]){
      spot.clear();
      assert.ok(ui.pin.hidden&&ui['spot-result'].hidden);
      ui['mark-spot'].onclick();
      assert.equal(spot.block,i);
      assert.ok(!ui.pin.hidden);
      spot.reveal();
      assert.ok(!ui['your-spot'].hidden);
      const line=ui['spot-result'].textContent;
      assert.equal(line.includes('inside the handoff'),i>=take.first&&i<take.last);
      assert.equal(line.includes('separate switch'),+take.sequence[i]===1&&(i<take.first||i>=take.last));
      assert.equal(line.includes('direct room audio'),+take.sequence[i]===0);
      assert.equal(line.includes('before the backup'),i<take.first);
      assert.equal(line.includes('first block back'),i===take.last);
      assert.equal(line.includes('after the main model'),i>take.last);
      count++;
    }
  }
  spot.clear();
  spot.reveal();
  assert.ok(ui['spot-result'].hidden&&ui['your-spot'].hidden);
  spot.clear();
  ui['heard-none'].onclick();
  spot.reveal();
  assert.ok(ui.pin.hidden&&ui['your-spot'].hidden);
  assert.match(ui['spot-result'].textContent,/no change/);
  assert.equal(spot.blockAt(take.received*.006),take.received-1);
}
console.log('PASS',count,'restart positions at both sample boundaries match QNX decisions');
