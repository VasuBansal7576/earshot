/* Read self-contained QNX replays without executing anything inside the file.
 * Regenerate the whole HTML using the reviewed player and compare bytes. */
'use strict';
const fs=require('node:fs'),path=require('node:path');
const crypto=require('node:crypto');
const assert=require('node:assert/strict');
const {saved}=require('./inspect_helpers.cjs');
const root=path.resolve(__dirname,'..');
const site=path.join(root,'site/listen/takes');
globalThis.window={};
globalThis.crypto??=crypto.webcrypto;
require('../site/listen/transport.js');
require('../site/listen/take.js');

const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
const report=path.join(root,'docs/evidence/field/takes.json');
const engines=['onnxruntime','neon-speech'];
const length=1333;

function scene(){
  const wav=fs.readFileSync(path.join(root,'world/out/talk_with_friend/mix_binaural.wav'));
  assert.equal(wav.readUInt16LE(20),1);
  assert.equal(wav.readUInt16LE(22),2);
  assert.equal(wav.readUInt32LE(24),16000);
  assert.equal(wav.readUInt16LE(34),16);
  assert.equal(wav.toString('ascii',36,40),'data');
  assert.equal(wav.length,44+30*16000*4);
  const out=Buffer.alloc(30*16000*8);
  for(let i=0;i<out.length/4;i++)out.writeFloatLE(wav.readInt16LE(44+i*2)/32768,i*4);
  const rows=read('docs/evidence/field/scenes.csv').split('\n');
  const line=rows.find(x=>x.startsWith('talk_with_friend,'));
  assert(line&&line.includes(sha(out)));
  return out;
}
async function verify(file){
  const {src,info,counts,held,room,out}=saved(file);
  const data=[room,out].map(buf=>new Float32Array(buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength)));
  const model=window.EarshotTake;
  const blocks=model.verify(info,data);
  const html=await model.standalone(info,data);
  // Do not print the audio to the console when a player revision mismatches.
  assert.equal(sha(src),sha(html),'Saved HTML differs from the current exporter');
  return {src,info,blocks,room,summary:{
    sha256:sha(src),room_sha256:sha(room),output_sha256:sha(out),engine:info.engine,
    first:info.first,blocks:info.blocks,held,counts,
    override:blocks.filter(b=>b.open).length,
    signal:info.event,
    late:info.ticks.filter((r,i,a)=>i&&r[1]-a[i-1][1]>12e6).length,
    worst_interval_ns:Math.max(...blocks.map(b=>b.gap))
  }};
}
async function main(){
  const [mode,...input]=process.argv.slice(2);
  if(mode==='--verify'&&input.length===1){
    console.log((await verify(input[0])).summary);
    return;
  }
  const publish=mode==='--publish'&&input.length===2;
  assert(publish||mode==='--check'&&!input.length,'Use --check, --verify FILE or --publish FOLDER ARM_FOLDER');
  const source=publish?scene():null;
  const clips=[];
  for(const [i,engine] of engines.entries()){
    const name=engine+'.html';
    const file=publish?path.join(input[i],'take-'+name):path.join(site,name);
    const clip=await verify(file);
    const {info,summary}=clip;
    assert.deepEqual(Object.keys(info).sort(),['blocks','engine','event','first','notices','scene','schema','ticks']);
    assert.equal(info.engine,engine);
    assert.equal(info.scene,'talk_with_friend');
    assert.equal(info.blocks,length);
    assert.equal(info.event.kind,'kill');
    assert.deepEqual(Object.keys(info.event).sort(),['kind','ns']);
    assert(summary.counts[1]>0&&summary.counts[2]>0);
    const terms=read('world/ASSETS.md').split('## 5. Removed')[0];
    assert.equal(info.notices,read('LICENSE')+'\n\n'+terms.slice(terms.indexOf('## 1. Speech')).trim());
    if(publish){
      const test=JSON.parse(fs.readFileSync(path.join(input[i],i?'check.json':'inspect.json')));
      const stamped=i?test.take:test;
      assert.equal(stamped.blocks,length);
      assert.deepEqual(stamped.event,summary.signal);
      assert.deepEqual(stamped.counts,summary.counts);
      assert.deepEqual(stamped.held,summary.held);
      const at=(info.first*768)%source.length;
      assert(Buffer.concat([source,source]).subarray(at,at+clip.room.length).equals(clip.room));
    }
    clips.push(clip);
  }
  const summary=JSON.stringify(clips.map(c=>c.summary),null,2)+'\n';
  if(publish){
    assert(!fs.existsSync(site)&&!fs.existsSync(report),'Keep the recorded examples');
    fs.mkdirSync(site);
    for(const {info,src} of clips)fs.writeFileSync(path.join(site,info.engine+'.html'),src,{flag:'wx'});
    fs.writeFileSync(report,summary,{flag:'wx'});
  }
  assert.equal(fs.readFileSync(report,'utf8'),summary);
  console.log('Verified two 1,333-block replays, all output peaks, guest intervals, holds, credits and standalone HTML.');
}
main().catch(e=>{console.error(e);process.exitCode=1});
