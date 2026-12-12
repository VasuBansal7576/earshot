// Emit the same per-clip structure as probe.c. No browser, audio device or network.
'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const base=path.resolve(__dirname,'../../site/listen');
require(path.join(base,'dsp.js'));
require(path.join(base,'recorded-core.js'));
(async()=>{
  const file=process.argv[2],signal=fs.readFileSync(file);
  const dsp=await EarshotDSP.instantiate(fs.readFileSync(path.join(base,'earshot.wasm')));
  const packed=[Buffer.from('EAR1')];
  let offset=0,last=0;
  while(offset<signal.length){
    const id=signal.readUInt32LE(offset),n=signal.readUInt32LE(offset+4);
    offset+=8;
    assert.ok(id>last&&n>0&&n<=16000*31&&offset+n*2<=signal.length);
    last=id;
    const data=new Int16Array(signal.buffer,signal.byteOffset+offset,n);
    offset+=n*2;
    for(let m=0;m<3;m++){
      const r=EarshotRecording.replay(dsp,data,m);
      const header=Buffer.alloc(48);
      [id,n,r.classes.length,m].forEach((x,j)=>header.writeUInt32LE(x,j*4));
      [r.input,r.opened,r.output,r.peak].forEach((x,j)=>header.writeDoubleLE(x,16+j*8));
      packed.push(header,Buffer.from(r.classes));
    }
  }
  assert.ok(last&&offset===signal.length);
  process.stdout.write(Buffer.concat(packed));
})().catch(e=>{console.error(e);process.exitCode=1});
