/* Offline controls for the optional, explicitly requested one-word restart. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createHash,webcrypto}=require('node:crypto');
global.window=global;
if(!global.crypto)global.crypto=webcrypto;
require('../site/listen/restart.js');
require('../site/listen/audio.js');
const trial=window.EarshotRestart;
const {takes,source}=require('../docs/evidence/field/word-choice.json');
const transcript=require('../site/listen/crash/index.json').words;
const audio=fs.readFileSync(path.resolve(__dirname,'../site/listen/crash/word-in.wav'));
assert.equal(createHash('sha256').update(audio).digest('hex'),source);
assert.equal(audio.readUint16LE(20),3);
assert.equal(audio.readUint16LE(22),2);
assert.equal(audio.readUint32LE(24),16000);
const at=audio.indexOf('data')+8;
assert.equal(audio.readUint32LE(at-4),1400*768);
const input=new Float32Array(audio.buffer,audio.byteOffset+at,(audio.length-at)/4);
const state={ai_pid:103,ai_ready_pid:103,small_pid:105,small_ready_pid:105,streaming:0,
  stopped_pid:0,source_sessions:9,action_serial:23};
const playing={...state,streaming:1,source_sessions:10};
const receipt={serial:24,old:103,new:111};
const mismatch=[{stopped_pid:103},{small_pid:0},{small_ready_pid:0},{ai_pid:0},{ai_ready_pid:0},
  {ai_pid:105,ai_ready_pid:105},{source_sessions:-1},{action_serial:NaN}];

async function ring(){
  const history=new EarshotAudio.History(),blank=new Float32Array(192);
  assert.equal(history.capacity,trial.end-trial.prefix);
  for(let j=0;j<trial.end;j++){
    history.add(j<trial.line?input.subarray(j*192,(j+1)*192):blank,blank);
    if(j+1===trial.prefix)await part(history.read()[0],0);
  }
  const [saved]=history.read();
  await part(saved.subarray(0,(trial.line-trial.prefix)*192),1);
  history.clear();
  assert.equal(await trial.matches(history.read()[0],0),false);
}
async function part(pcm,i){
  assert.equal(await trial.matches(pcm,i),true);
  assert.equal(await trial.matches(pcm.subarray(1),i),false);
  for(const j of [0,1,pcm.length-1]){
    pcm[j]=pcm[j]+.01;
    assert.equal(await trial.matches(pcm,i),false);
    pcm[j]=input[j+(i?trial.prefix*192:0)];
  }
  assert.equal(await trial.matches(pcm,i),true);
}

function ticksFor(plan){
  const k=plan.trigger-trial.prefix;
  const ticks=Array.from({length:1333},(_,j)=>{
    const route=j<k||j>k+2?2:j===k+1?0:1;
    return [j,6e6*j,route,j===k?2:0,.23];
  });
  return {first:197,blocks:1333,scene:'talk_with_friend',ticks,event:{kind:'kill',ns:ticks[k][1]-3e6}};
}
async function check(){
  await ring();
  assert.deepEqual(trial.words.map(w=>w[0]),takes.map(t=>t.chosen));
  assert.equal(trial.make('unlisted',state),null);
  assert.equal(trial.make('sail',playing),null);
  assert.equal(trial.make('sail',null),null);
  for(const diff of mismatch)assert.equal(trial.make('sail',{...state,...diff}),null);
  for(const [index,[name,start,end]] of trial.words.entries()){
    const [text,a,b]=transcript[takes[index].expected_index];
    assert.equal(text.toLowerCase().replace(/[^a-z]/g,''),name);
    assert.equal(start,Math.round(a*1000));assert.equal(end,Math.round(b*1000));
    const plan=trial.make(name,state);
    assert(plan.trigger>trial.prefix&&plan.trigger<trial.line);
    assert(Math.abs(plan.trigger*6-(start+end)/2)<=3);
    assert(!trial.authorize(plan,playing));
    plan.checked=true;
    for(const diff of [...mismatch,{streaming:0},{source_sessions:9},{source_sessions:11},{action_serial:24},
      {ai_pid:106,ai_ready_pid:106},{small_pid:109,small_ready_pid:109}]){
      assert(!trial.authorize(plan,{...playing,...diff}),JSON.stringify(diff));
    }
    assert.equal(trial.authorize(plan,playing),true);
    assert.equal(trial.authorize(plan,playing),false);
    const info=ticksFor(plan);
    assert.equal(trial.measure(plan,info,receipt),null);
    plan.confirmed=111;
    for(const r of [null,{...receipt,serial:22},{...receipt,old:94},{...receipt,new:103},{...receipt,new:1}]){
      assert.equal(trial.measure(plan,info,r),null);
    }
    for(const diff of [{blocks:1332},{scene:'cafe'},{first:0},{event:null},{event:{kind:'kill',ns:0}},
      {event:{...info.event,kind:'pause'}},{event:{kind:'kill',ns:2e10}}]){
      assert.equal(trial.measure(plan,{...info,...diff},receipt),null);
    }
    const hit=trial.measure(plan,info,receipt);
    assert.equal(hit.at,6*plan.trigger-3);assert(hit.inside);
    assert.deepEqual([hit.backup,hit.room,hit.override,hit.late,hit.restored],[2,1,1,0,21]);
    assert.match(trial.description(plan,hit).window,/inside/);
    const miss=trial.measure(plan,{...info,event:{kind:'kill',ns:info.event.ns+4e8}},receipt);
    assert.equal(miss.inside,false);assert.equal(miss.restored,null);
    const retained=input.subarray(197*192);
    for(const actual of [hit,miss]){
      const z=trial.zoom(plan,actual,retained);
      assert(z.max>0&&z.max<=1);
      assert(z.low>=1182&&z.high<=9180);
      assert(z.mark>=0&&z.mark<=1&&z.left>=0&&z.right<=1);
      assert.equal(z.mark>=z.left&&z.mark<z.right,actual.inside);
      assert(Math.abs(z.low+z.mark*(z.high-z.low)-actual.at)<1e-8);
    }
    assert.match(trial.description(plan,miss).window,/outside/);
    // The clock kept running during a held tick. That tick has no new audio.
    const pos=plan.trigger-trial.prefix;
    const pause=info.ticks.map((v,i)=>i<pos?v:[v[0],v[1]+16e6,...v.slice(2)]);
    pause.splice(pos,0,[pos-1,info.event.ns+10e6,1,4,.2]);
    const held=trial.measure(plan,{...info,ticks:pause},receipt);
    assert(held.held&&held.late===1&&held.inside);
    assert.deepEqual([held.backup,held.room,held.override,held.at,held.restored],[2,1,1,6*plan.trigger-6,37]);
  }
  console.log('PASS 8 recorded word windows, complete input hashes, stale controls, held ticks, early stops and missed requests.');
}
check().catch(e=>{console.error(e);process.exitCode=1});
