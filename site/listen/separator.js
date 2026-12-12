/* Load only known numeric byte ranges from a pinned public checkpoint.
 * No Python or archive interpreter. User audio never enters the loader. */
'use strict';
globalThis.EarshotSeparator = (() => {
  const digests = {
    small:'38e9c07a39d9a0f4aa93367c5742c5bc22cf1dc8f5d37a3c45acf8a5a93c455f',
    big:'f31c74014305e5e862c03ba92ed46e9f9fb606b6d1acab7b6cbfb7928e9a1e87'
  };
  const sha = async data => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),
    x=>x.toString(16).padStart(2,'0')).join('');
  async function load(name, manifest, bytes, checkpoint, header, fourier) {
    if (!globalThis.crypto?.subtle) throw Error('Use HTTPS or localhost so model files can be verified.');
    const meta = manifest[name];
    if (!['small','big'].includes(name) || meta.sha256!==digests[name] ||
        checkpoint.byteLength !== meta.bytes || await sha(checkpoint) !== digests[name]) {
      throw Error('This file does not match the original UW checkpoint. Select its last.pt and try again.');
    }
    const {instance} = await WebAssembly.instantiate(bytes,{});
    const w=instance.exports;
    w._initialize?.();
    const payload=new Uint8Array(w.memory.buffer,w.weights_ptr(),meta.blob_bytes);
    payload.set(header);
    payload.set(fourier,meta.constants_at);
    for (const [src,dst,count] of meta.direct) payload.set(checkpoint.subarray(src,src+count),dst);
    // Copy raw bit patterns. Transposes preserve every float, including negative zero.
    const view = new Uint32Array(payload.buffer,payload.byteOffset,payload.length/4);
    for (const [src,dst,rows,cols] of meta.transpose) {
      for (let i=0; i<rows; ++i) for (let j=0; j<cols; ++j)
        view[dst/4 + j*rows+i] = view[src/4 + i*cols+j];
    }
    if (await sha(payload) !== meta.blob_sha256 || w.load_voice(payload.byteLength)!==0)
      throw Error('Model assembly failed its integrity check.');
    const input = new Float32Array(w.memory.buffer,w.input_ptr(),192);
    const output = new Float32Array(w.memory.buffer,w.output_ptr(),96);
    function step(x,reference=false) {
      if (x.length !== 192) throw Error('Incomplete audio block.');
      input.set(x);
      if(w.estimate(+reference)!==0) throw Error('Invalid speech estimate.');
      return output;
    }
    function separate(room, progress=()=>{}) {
      if (!(room instanceof Float32Array) || !room.length || room.length%192 ||
          room.length>16000*2*30 || !room.every(Number.isFinite)) throw Error('Invalid recording.');
      const blocks=room.length/192, result=new Float32Array((blocks+1)*96);
      w.reset_voice();
      try {
        let last=performance.now();
        for(let i=0;i<blocks;i++){
          result.set(step(room.subarray(i*192,(i+1)*192)),i*96);
          if((i&7)===0&&performance.now()-last>80){
            progress(i,blocks);
            last=performance.now();
          }
        }
        result.set(step(new Float32Array(192)),blocks*96);
        progress(blocks,blocks);
        return result.slice(64,64+room.length/2);
      } finally {
        w.reset_voice();
        result.fill(0);
      }
    }
    return {name, step, reset:w.reset_voice, separate, sha256:meta.sha256};
  }
  return {load,sha};
})();
