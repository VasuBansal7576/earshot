/* Recalculate word boundaries and the repeat timeline in one live browser
 * run. The actual stream comparisons ran in target, inspect and rejoin_live.
 * The published record does not contain the WebSocket traffic. */
'use strict';
const assert=require('node:assert/strict'), crypto=require('node:crypto'), fs=require('node:fs');
const {words}=require('../site/listen/crash/index.json');
const {takes}=require('../docs/evidence/field/word-choice.json');
const r=require('../docs/evidence/field/live-browser.json');
assert.deepEqual([r.muted,r.engine,r.source],[true,'onnxruntime','talk_with_friend']);
for(const name of ['rejoin_live.cjs','target.cjs','inspect.cjs','inspect_helpers.cjs']){
  const bytes=fs.readFileSync(require.resolve('./'+name));
  assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),r.suite_files[name]);
}
const q=r.replay;
assert.equal(q.source,'QNX');
assert.equal(q.frames,192000);
assert.ok(q.during>q.at+170&&q.back>q.at+1700&&q.latest>=q.back);
assert.ok(q.files[0]>=q.latest&&q.files[0]===q.files[1]);
assert.deepEqual(q.events.map(x=>x.state),
  ['ready','repeat',...Array(50).fill('catch'),'current','repeat','current','repeat']);
const origin=q.events[1].at;
for(const [j,point] of q.events.slice(2,52).entries()){
  assert.equal(point.at,origin+32000+3200*j);
  assert.ok(Math.abs(point.delay-(500-j*10)*64)<=112);
}
assert.deepEqual(q.events[52],{state:'current',at:origin+q.frames-1,delay:0});

assert.deepEqual(r.targets.map(t=>t.name),takes.map(t=>t.chosen));
for(const t of r.targets){
  const [,a,b]=words.find(([s])=>s.replace(/[^a-z]/g,'')===t.name);
  assert.equal(t.inside,t.at_ms>=a*1000&&t.at_ms<b*1000);
  assert.equal(t.offset_ms,t.at_ms-(a+b)*500);
}
for(const t of [...r.targets,r.inspection]){
  assert.equal(t.counts.length,3);
  assert.ok(t.counts.concat(t.held).every(n=>Number.isSafeInteger(n)&&n>=0));
  assert.equal(t.counts.reduce((a,b)=>a+b),1333);
}
assert.equal(r.inspection.event.kind,'kill');
assert.equal(r.inspection.blocks,1333);
console.log('Live recording reports:',q.back-q.at,'more packets, 50 control points,',
   r.targets.filter(t=>t.inside).length,'of',r.targets.length,'stop signals inside estimated word bounds.');
