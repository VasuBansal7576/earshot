/* No interpreter or archive reader. Copy known f32 ranges from the original
 * publisher's checkpoint. This module has no network or storage functions. */
'use strict';
globalThis.EarshotBank=(()=>{
  const source='59545e7cfb1299771ea29088c12160be4bef340b9aca0c05aacafded3691a342';
  const table='48af5894d5887cc72d12fc8d760b02fa9c7144b9f77bf30cb196176659d28bbf';
  const assembled='fee8f93f11cbf5d6d2855fe50b0aad3f515e50d9026eac84ac1ccfb683f8ed13';
  const program='00ea4019ee362ccb08fb5abe45f7ec07c960ecbd22269f7ec4a2e5b2551d2474';
  const groups=[[2,3,13,16,17],[0,1,4,8,9],[5,6,10,11,12],[7,14,15,18,19]];
  const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
    n=>n.toString(16).padStart(2,'0')).join('');
  async function manifest(mapping){
    if(!globalThis.crypto?.subtle)throw Error('Open Studio over HTTPS or localhost to verify the model.');
    if(await digest(mapping)!==table)throw Error('This model map is out of date. Refresh Studio.');
    const meta=JSON.parse(new TextDecoder().decode(mapping));
    if(meta.sha256!==source||meta.blob_sha256!==assembled)throw Error('Unknown model revision.');
    return meta;
  }
  async function assemble(mapping,header,fourier,checkpoint){
    const m=await manifest(mapping);
    if(checkpoint.byteLength!==m.bytes||await digest(checkpoint)!==source)
      throw Error('Wrong model file. Select last.pt for the large five-output model.');
    const payload=new Uint8Array(m.blob_bytes);
    payload.set(header);
    payload.set(fourier,m.constants_at);
    for(const [src,dst,count] of m.direct)payload.set(checkpoint.subarray(src,src+count),dst);
    const words=new Uint32Array(payload.buffer);
    for(const [src,dst,rows,cols] of m.transpose){
      for(let i=0;i<rows;i++)for(let j=0;j<cols;j++)words[dst/4+j*rows+i]=words[src/4+i*cols+j];
    }
    if(await digest(payload)!==assembled)throw Error('The model did not pass its integrity check.');
    return payload;
  }
  async function open(code,payload){
    if(await digest(code)!==program || await digest(payload)!==assembled)throw Error('Invalid model or engine.');
    const mod=await WebAssembly.compile(code);
    if(WebAssembly.Module.imports(mod).length)throw Error('The engine must run in isolation.');
    const {exports:w}=await WebAssembly.instantiate(mod);
    w._initialize?.();
    new Uint8Array(w.memory.buffer,w.weights_ptr(),payload.length).set(payload);
    if(w.load_bank(payload.length)!==0)throw Error('Could not load the model.');
    for(const [i,g] of groups.entries())for(const [j,label] of g.entries()){
      if(w.label_at(i,j)!==label)throw Error('Unknown label order.');
    }
    const input=new Float32Array(w.memory.buffer,w.input_ptr(),192);
    const output=new Float32Array(w.memory.buffer,w.output_ptr(),480);
    return function render(group,room,progress=()=>{}){
      if(!Number.isInteger(group)||group<0||group>=groups.length||
         !(room instanceof Float32Array)||!room.length||room.length%192||
         room.length>2*12*16000||!room.every(v=>Number.isFinite(v)&&Math.abs(v)<=1))
        throw Error('Incomplete or invalid recording.');
      if(w.select_group(group)!==0)throw Error('Invalid model group.');
      const steps=room.length/192,n=steps*96,stems=new Float32Array(n*5);
      try{
        let last=performance.now();
        for(let i=0;i<=steps;++i){
          if(i===steps)input.fill(0);
          else input.set(room.subarray(i*192,i*192+192));
          if(w.step_bank()!==0)throw Error('Invalid channel estimate.');
          // At startup skip 64 samples. The zero block supplies the final 64.
          const begin=i?0:64,end=i===steps?64:96;
          for(let h=0;h<5;++h)
            stems.set(output.subarray(h*96+begin,h*96+end),h*n+i*96+begin-64);
          if((i&7)===0&&performance.now()-last>=120){
            progress(i+1,steps+1);
            last=performance.now();
          }
        }
        progress(steps+1,steps+1);
        return stems;
      }finally{w.reset_bank()}
    };
  }
  function combine(parts,n){
    if(!Number.isSafeInteger(n)||n<96||n%96||n>12*16000||parts.length!==4)throw Error('Incomplete mix.');
    const stems=new Float32Array(20*n);
    for(let i=0;i<4;++i){
      const data=parts[i];
      if(!(data instanceof Float32Array)||data.length!==5*n||!data.every(Number.isFinite))throw Error('Incomplete mix.');
      groups[i].forEach((label,h)=>stems.set(data.subarray(h*n,(h+1)*n),label*n));
    }
    return stems;
  }
  return Object.freeze({manifest,assemble,open,combine,digest});
})();
