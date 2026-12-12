/* Input is stereo only. The clean reference never enters this module. */
'use strict';
globalThis.SpatialFilter=(()=>{
  function stereo(x){
    if(!(x instanceof Float32Array)||x.length%192||x.length<192||x.length>960000)
      throw Error('Use a complete stereo recording up to 30 seconds.');
    let a=0,b=0,ll=0,rr=0,lr=0;
    for(let i=0;i<x.length;i+=2){
      const l=x[i],r=x[i+1];
      if(!Number.isFinite(l+r)||Math.abs(l)>1||Math.abs(r)>1)throw Error('Invalid stereo audio.');
      a+=l;b+=r;ll+=l*l;rr+=r*r;lr+=l*r;
    }
    const n=x.length/2;
    ll=ll/n-(a/n)**2;rr=rr/n-(b/n)**2;lr=lr/n-(a/n)*(b/n);
    if(Math.min(ll,rr)<Math.max(1e-10,.0005*Math.max(ll,rr))||lr*lr>.9998*ll*rr)
      throw Error('Face forward needs two different stereo channels. Try a recording made with a microphone at each ear.');
  }

  function run(module,room){
    stereo(room);
    if(!(module instanceof WebAssembly.Module)||WebAssembly.Module.imports(module).length)
      throw Error('Expected an independent audio processor.');
    const w=new WebAssembly.Instance(module).exports;
    w._initialize?.();w.clear_front();
    const inBlock=new Float32Array(w.memory.buffer,w.room_ptr(),192);
    const outBlock=new Float32Array(w.memory.buffer,w.estimate_ptr(),96);
    const voice=new Float32Array(room.length/2);
    const strength=new Float32Array(room.length/192);
    for(let i=0;i<room.length;i+=192){
      inBlock.set(room.subarray(i,i+192));
      if(w.run_front())throw Error('The filter could not process this block.');
      voice.set(outBlock,i/2);
      strength[i/192]=w.strength();
    }
    if(voice.subarray(0,64).some(Boolean)||!voice.every(v=>Number.isFinite(v)&&Math.abs(v)<=1)||
        !strength.every(v=>v>=0&&v<=1))throw Error('Invalid spatial output.');
    return {voice,strength};
  }

  function expand(voice,n,offset=0){
    if(offset<0||n<=0||n+offset>voice.length)throw Error('The reference and room have different lengths.');
    const y=new Float32Array(n*2);
    for(let i=0;i<n;i++)y[i*2]=y[i*2+1]=voice[i+offset];
    return y;
  }

  function match(tracks){
    const n=tracks[0].length;
    const power=tracks.map(x=>{
      if(x.length!==n||n===0)throw Error('Check the length of each track.');
      let sum=0,peak=0;
      for(const v of x){sum+=v*v;peak=Math.max(peak,Math.abs(v))}
      const rms=Math.sqrt(sum/n);
      if(!(peak<=1&&rms>1e-7))throw Error('Too little usable signal. Choose another clip.');
      return {rms,peak};
    });
    // A single attainable RMS, no relative boost or clipping.
    const level=Math.min(...power.map(p=>p.rms*Math.min(1,.49/p.peak)));
    return tracks.map((x,i)=>{
      const gain=level/power[i].rms, y=new Float32Array(n);
      for(let j=0;j<n;j++)y[j]=gain*x[j];
      return y;
    });
  }

  function mix(room,front,background){
    if(!(background>=0&&background<=1)||room.length!==front.length)throw Error('Invalid background mix.');
    const y=new Float32Array(room.length);
    for(let i=0;i<room.length;i++)y[i]=front[i]+(room[i]-front[i])*background;
    return y;
  }
  return {stereo,run,expand,match,mix};
})();
