// Exact host timings only. No clocks from the VM and no microphone samples.
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const {createHash}=require('node:crypto'),z=require('node:zlib');
const HEADER='seq,host_send_ns,host_receive_ns,round_trip_ms\r\n';
const MAX=1000000,MAGIC='ERT1';
const hash=b=>createHash('sha256').update(b).digest('hex');
function checkCount(n){assert.ok(Number.isInteger(n)&&n>0&&n<=MAX,'Invalid number of returns');}

function fromCsv(bytes,n){
  checkCount(n);
  let position=bytes.indexOf(10)+1,last=0;
  assert.equal(bytes.toString('ascii',0,position),HEADER);
  const raw=Buffer.alloc(16+8*n);
  raw.write(MAGIC,0,'ascii');raw.writeUInt32LE(n,4);
  for(let i=0;i<n;i++){
    const end=bytes.indexOf(10,position);
    assert.ok(end>position,'Missing timing row '+i);
    const [seq,s,r]=bytes.toString('ascii',position,end).split(',',3).map(Number);
    assert.equal(seq,i);
    assert.ok(Number.isSafeInteger(s)&&Number.isSafeInteger(r)&&s>=last&&r>=s,'Invalid return '+i);
    if(!i){raw.writeBigUInt64LE(BigInt(s),8);last=s;}
    raw.writeUInt32LE(s-last,16+4*i);
    raw.writeUInt32LE(r-s,16+4*(n+i));
    last=s;position=end+1;
  }
  const info=decode(raw);
  assert.equal(info.input_sha256,hash(bytes.subarray(0,position)),'Reconstructed timing.csv differs');
  return {...info,raw,full_recording:position===bytes.length};
}

function decode(raw){
  assert.equal(raw.toString('ascii',0,4),MAGIC);
  const n=raw.readUInt32LE(4);
  checkCount(n);
  assert.equal(raw.length,16+8*n);
  assert.equal(raw.readUInt32LE(16),0);
  let s=Number(raw.readBigUInt64LE(8)),base,previous=0;
  const timestamps=new Float64Array(n);
  const csv=createHash('sha256').update(HEADER);
  let pending='';
  for(let i=0;i<n;i++){
    s+=raw.readUInt32LE(16+i*4);
    const elapsed=raw.readUInt32LE(16+(n+i)*4),r=s+elapsed;
    assert.ok(s>0&&Number.isSafeInteger(r)&&r>=previous,'Reversed receive clock');
    base??=r;
    timestamps[i]=(r-base)/1e6;
    previous=r;
    pending+=i+','+s+','+r+','+(elapsed/1e6).toFixed(6)+'\r\n';
    if(pending.length>65536){csv.update(pending);pending='';}
  }
  return {timestamps,input_sha256:csv.update(pending).digest('hex')};
}

function load(file){
  const archive=fs.readFileSync(file);
  const raw=z.gunzipSync(archive,{maxOutputLength:16+8*MAX});
  return {...decode(raw),archive_sha256:hash(archive),full_recording:true};
}

function save(file,clock){
  assert.equal(clock.full_recording,true);
  const compressed=z.gzipSync(clock.raw,{level:4});
  fs.writeFileSync(file,compressed,{flag:'wx'});
  return hash(compressed);
}

function check(){
  const rows=['0,14,10000014,10.000000','1,6014,12000014,11.994000','2,6014,12000018,11.994004'];
  const sample=(changes=rows)=>Buffer.from(HEADER+changes.join('\r\n')+'\r\n');
  const x=fromCsv(sample(),3);
  assert.equal(x.full_recording,true);
  assert.equal(fromCsv(sample(),2).full_recording,false);
  assert.deepEqual([...x.timestamps],[0,2,2.000004]);
  assert.throws(()=>fromCsv(sample(),4));
  for(const bad of ['0,6014,12000014,11.994000','1,6014,12000014,11.994001','1,6014,7000,0.000986',
                     '1,6014,6000,-0.000014','1,1,12000014,12.000013']){
    assert.throws(()=>fromCsv(sample([rows[0],bad,rows[2]]),3));
  }
  assert.throws(()=>decode(x.raw.subarray(0,-1)));
  for(const i of [0,4,16]){
    const m=Buffer.from(x.raw);m[i]^=1;assert.throws(()=>decode(m));
  }
  x.raw[8]^=1;
  assert.notEqual(decode(x.raw).input_sha256,x.input_sha256);
}
if(require.main===module){check();console.log('Exact CSV recreation, valid prefixes and 10 corrupt return records checked.');}
module.exports={fromCsv,load,save,check};
