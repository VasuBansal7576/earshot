/* Make the cost of late packets audible on the actual recording. Use the
 * entire return clock, including the queue history before this short cut.
 * Queue control is sample independent. Keep only the surrounding PCM public.
 */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {Processor}=require('./playout.cjs');
const clock=require('./return_clock.cjs');
const FIELD='docs/evidence/field', output='site/listen/stalls';
const read=file=>JSON.parse(fs.readFileSync(file));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const SR=16000, HOP=96, FRAMES=6*SR, TOTAL=1000000;
const publish=process.argv[2]==='--publish';
assert(publish||process.argv[2]==='--check');
const reserve=read(path.join(FIELD,'reserve.json'));
assert.equal(sha(fs.readFileSync('site/listen/pcm-worklet.js')),reserve.worklet_sha256);
if(publish)fs.mkdirSync(output,{recursive:true});

function wave(pcm) {
  // Little-endian IEEE float stereo. Preserve the original return bits.
  const body=Buffer.from(pcm.buffer,pcm.byteOffset,pcm.byteLength);
  const h=Buffer.alloc(56);
  h.write('RIFF');h.writeUInt32LE(body.length+48,4);h.write('WAVEfmt ',8);
  h.writeUInt32LE(16,16);h.writeUInt16LE(3,20);h.writeUInt16LE(2,22);
  h.writeUInt32LE(SR,24);h.writeUInt32LE(SR*8,28);h.writeUInt16LE(8,32);h.writeUInt16LE(32,34);
  h.write('fact',36);h.writeUInt32LE(4,40);h.writeUInt32LE(pcm.length/2,44);
  h.write('data',48);h.writeUInt32LE(body.length,52);
  return Buffer.concat([h,body]);
}
function floats(b){
  assert.equal(b.byteLength%8,0);
  return new Float32Array(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
}

function extract(key,first,last,info) {
  const file='bridge/out/endurance-'+key+'/out.wav';
  const h=Buffer.alloc(88),fd=fs.openSync(file,'r');
  const chunk=Buffer.alloc(2**20),digest=createHash('sha256');
  const data=Buffer.alloc((last-first)*HOP*8);
  try{
    assert.equal(fs.readSync(fd,h,0,h.length,0),h.length);
    assert.equal(h.toString('ascii',8,16),'WAVEfmt ');assert.equal(h.readUInt16LE(20),3);
    assert.equal(h.readUInt32LE(24),SR);assert.equal(h.readUInt16LE(22),2);assert.equal(h.readUInt16LE(34),32);
    assert.equal(h.toString('ascii',80,84),'data');assert.equal(h.readUInt32LE(84),TOTAL*HOP*8);
    let n;
    while((n=fs.readSync(fd,chunk)))digest.update(chunk.subarray(0,n));
    assert.equal(digest.digest('hex'),info.wav_sha256);
    assert.equal(fs.readSync(fd,data,0,data.length,h.length+first*HOP*8),data.length);
  }finally{fs.closeSync(fd)}
  return floats(data);
}

function save(key,name,pcm){
  assert(pcm.every(x=>Number.isFinite(x)&&Math.abs(x)<=.501188));
  const file=key+'-'+name+'.wav',target=path.join(output,file);
  const bytes=wave(pcm);
  if(publish)fs.writeFileSync(target,bytes);
  const saved=fs.readFileSync(target);
  if(!bytes.equals(saved)){
    // SIMD and platform math can round the last bits of the sinc table differently.
    assert(['adaptive','reserve'].includes(name));
    assert(bytes.subarray(0,56).equals(saved.subarray(0,56)));
    const samples=floats(saved.subarray(56));
    assert.equal(samples.length,pcm.length);
    assert(samples.every((x,i)=>Math.abs(x-pcm[i])<=1e-6));
  }
  return {file,sha256:sha(saved),frames:pcm.length/2};
}

function replay(name,record,times,start,first,last,source) {
  global.currentFrame=0;
  const p=new Processor({processorOptions:{mic:false,adaptive:true,reserve:name==='reserve'}});
  assert.equal(p.reserve,name==='reserve');
  const empty=new Float32Array(192),pair=[new Float32Array(128),new Float32Array(128)];
  const evt={data:empty},io=[pair],capture=new Float32Array(FRAMES*2);
  let i=0,frame0=null,written=0,offset=0;
  const gaps=[];
  while(i<times.length){
    while(i<times.length&&times[i]<=currentFrame/16) {
      const j=(i-first)*192;
      evt.data=i>=first&&i<last?source.subarray(j,j+192):empty;
      p.port.onmessage(evt);i++;
    }
    pair[0].fill(0);pair[1].fill(0);
    const before=p.tail+p.phase,dry=p.gapFrames;
    assert.equal(p.process([],io),true);
    const emptyFrames=p.gapFrames-dry;
    if(frame0===null&&p.tail+p.phase>=start){
      const shift=Math.max(0,Math.round((start-before)/p.speed));
      assert(shift<=128-emptyFrames);
      frame0=currentFrame+shift;
      offset=before+shift*p.speed-start;
      assert(Math.abs(offset)<=.51);
    }
    if(frame0!==null&&written<FRAMES) {
      const cut=Math.max(0,frame0-currentFrame);
      const end=Math.min(128,frame0+FRAMES-currentFrame);
      assert(before>=first*HOP+10&&p.tail<=last*HOP-10);
      assert.equal(currentFrame+cut-frame0,written);
      for(let k=cut;k<end;k++){
        capture[2*written]=pair[0][k];capture[2*written+1]=pair[1][k];written++;
      }
      const from=Math.max(cut,128-emptyFrames);
      if(from<end){
        const a=currentFrame+from-frame0,b=currentFrame+end-frame0;
        if(gaps.at(-1)?.[1]===a)gaps.at(-1)[1]=b;
        else gaps.push([a,b]);
      }
    }
    global.currentFrame+=128;
  }
  assert.equal(written,FRAMES);
  assert.equal(record.startup_ms,p.startupFrames/16);
  assert.equal(record.interruptions,p.under);
  assert.equal(record.waiting_ms,p.gapFrames/16);
  assert.equal(record.overflow,p.over);
  assert.equal(record.discarded_frames,p.discarded);
  for(const [a,b] of gaps)assert(capture.subarray(2*a,2*b).every(x=>x===0));
  return {capture,meta:{startup_ms:record.startup_ms,callback_frame:frame0,
    alignment_error_samples:Number(offset.toFixed(6)),gaps,
    waiting_ms:gaps.reduce((n,[a,b])=>n+b-a,0)/16}};
}

function trial(key) {
  const run=key==='field'?'soak':key;
  const base=path.join(FIELD,run),info=read(path.join(base,'endurance.json'));
  const clockData=clock.load(path.join(base,'returns.ns.gz'));
  const times=clockData.timestamps;
  assert.equal(info.trial,key);assert.equal(times.length,TOTAL);
  assert.equal(info.host_delivery.timing_sha256,clockData.input_sha256);
  assert.equal(info.pcm.reference,'talk_with_friend');
  let at=1,delay=-1;
  for(let i=1;i<times.length;i++){
    // Use whole nanoseconds for unambiguous ties.
    const ns=Math.round((times[i]-times[i-1])*1e6);
    if(ns>delay){delay=ns;at=i}
  }
  const start=Math.min(TOTAL-1500,Math.max(300,at-420));
  const first=start-300,last=start+1500;
  assert(start<at&&at<start+1000);
  const seed=publish?extract(key,first,last,info):
      floats(fs.readFileSync(path.join(output,key+'-source.wav')).subarray(56));
  assert.equal(seed.length,(last-first)*HOP*2);
  const master=save(key,'source',seed);
  const n=(start-first)*HOP*2;
  const clips={file:{...save(key,'file',seed.subarray(n,n+FRAMES*2)),waiting_ms:0,gaps:[]}};
  for(const name of ['adaptive','reserve']){
    const {capture,meta}=replay(name,reserve[run].full[name],times,start*HOP,first,last,seed);
    clips[name]={...save(key,name,capture),...meta};
  }
  console.log(key,'longest return gap',delay/1e6,'ms before',at,
    'local wait',clips.adaptive.waiting_ms,clips.reserve.waiting_ms,'ms');
  return {after_seq:at-1,before_seq:at,return_gap_ns:delay,source_frame:(at-start)*HOP,
    first_seq:first,end_seq_exclusive:last,start_seq:start,original_sha256:info.wav_sha256,
    clock_sha256:clockData.input_sha256,master,clips};
}

const record={rate:SR,callback:128,frames:FRAMES,worklet_sha256:reserve.worklet_sha256,
  field:trial('field'),quiet:trial('quiet')};
const index=path.join(output,'index.json');
if(publish)fs.writeFileSync(index,JSON.stringify(record,null,2)+'\n');
assert.deepEqual(record,read(index));
console.log('PASS original stereo and both complete adaptive replays, all stops accounted for');
