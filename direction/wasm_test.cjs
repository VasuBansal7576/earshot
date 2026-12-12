'use strict';
// One invocation of the actual browser module on a sequence of separate rooms.
const path=require('node:path'),fs=require('node:fs');
const mod=new WebAssembly.Module(fs.readFileSync(path.join(__dirname,'../site/listen/front.wasm')));
if(WebAssembly.Module.imports(mod).length)throw Error('Unexpected imports');
const w=new WebAssembly.Instance(mod).exports;
w._initialize?.();
const src=new Float32Array(w.memory.buffer,w.room_ptr(),192);
const dst=new Float32Array(w.memory.buffer,w.estimate_ptr(),96);
for(const invalid of [NaN,Infinity,-Infinity,1.01,-1.1]){
  src.fill(.05);src[191]=invalid;
  if(w.run_front()!==-1||dst.some(x=>x!==0))throw Error('Invalid input accepted');
}
const periodCount=Number(process.argv[2]);
const file=fs.readFileSync(0), input=new Float32Array(file.buffer,file.byteOffset,file.length/4);
if(!Number.isInteger(periodCount)||periodCount<1||!file.length||file.length%(768*periodCount))throw Error('Expected complete streams');
const output=new Float32Array(input.length/2);
for(let i=0;i<input.length;i+=192){
  if(!(i%(periodCount*192)))w.clear_front();
  src.set(input.subarray(i,i+192));
  if(w.run_front() || !(w.strength()>=0&&w.strength()<=1))throw Error('Spatial inference failed');
  output.set(dst,i/2);
}
process.stdout.write(Buffer.from(output.buffer));
