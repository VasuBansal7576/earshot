/* Offline replay of one FSD50K test input. This is the same code used for
 * the eight browser examples and the complete verification in Node. */
'use strict';
globalThis.EarshotRecording = (()=>{
  function replay(module, pcm, mode) {
    const dsp=globalThis.EarshotDSP;
    if(!(pcm instanceof Int16Array)||pcm.length<1||pcm.length>16000*31||
       !Number.isInteger(mode)||mode<0||mode>2)throw Error('Unknown recording or mix.');
    const n=pcm.length,k=Math.ceil(n/dsp.frame);
    const room=new Float32Array((k+1)*dsp.samples);
    const scale=mode===1?1/262144:1/32768;
    for(let i=0;i<n;i++){
      if(Math.abs(pcm[i])>8192)throw Error('Recording level differs from the test.');
      room[2*i]=room[2*i+1]=pcm[i]*scale;
    }
    // The last flush block can take a complete 30 s clip over the general
    // mixer's duration limit. Feed the same instance one step at a time.
    module.reset_engine(0,-60,-60,+(mode===2));
    const src=new Float32Array(module.memory.buffer,module.input_ptr(),dsp.samples);
    const result=new Float32Array(module.memory.buffer,module.output_ptr(),dsp.samples);
    const out=new Float32Array(room.length),classes=new Uint8Array(k+1);
    for(let b=0;b<=k;b++){
      const offset=b*dsp.samples;
      src.set(room.subarray(offset,offset+dsp.samples));
      classes[b]=module.process_block(2,0);
      out.set(result,offset);
    }
    let input=0,output=0,opened=0,peak=0;
    for(let i=0;i<out.length;i+=2){
      const l=out[i],r=out[i+1],t=i/2-64;
      peak=Math.max(peak,Math.abs(l),Math.abs(r));
      if(t>=0&&t<n){
        const power=room[2*t]**2;
        input+=power;
        output+=(l*l+r*r)/2;
        if(classes[Math.floor(i/dsp.samples)])opened+=power;
      }
    }
    if(!Number.isFinite(peak)||peak>.501190||!classes.every(x=>x<=5))throw Error('Invalid replay.');
    return {input,opened,output,peak,classes:classes.slice(0,k),
      original:room.subarray(0,2*n),muted:out.subarray(128,128+2*n)};
  }
  return {replay};
})();
