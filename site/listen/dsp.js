/* The browser has no live scheduler. Each call renders one complete recording
   with a fresh instance of the guest DSP state. Also exercised by Node. */
'use strict';
globalThis.EarshotDSP = (() => {
  const rate = 16000, frame = 96, samples = 2 * frame;
  const cueAt = 150 * frame;
  const level = db => db <= -60 ? 0 : 10 ** (db / 20);
  const cues = ['wail','yelp','hilo','smoke','low','co','horn','chime','music'];
  const names = ['Muted','Siren','Smoke pattern','CO pattern','Horn','Unclassified tone'];

  // Original sounds. Short fades avoid clicks in the test input.
  function tone(kind, t, phase) {
    const edge = (d, w=.006) => Math.min(1,Math.max(0,d/w));
    const pulse = (t, length) => edge(t) * edge(length-t);
    const tau = 2 * Math.PI;
    if (kind === 'music') return 0;
    if (kind === 'chime') {
      const u = t % 2.3, p = tau * (u < .45 ? 784 : 659.25) * u;
      return pulse(u,1.4) * (Math.sin(p)+.32*Math.sin(2*p)) * Math.exp(-3.6*(u%.45));
    }
    if (kind === 'co' || kind === 'smoke' || kind === 'low') {
      const co = kind === 'co', time = t % (co ? 5.8 : 4);
      const env = co ? (time < .8 ? pulse(time % .2, .1) : 0)
                     : (time < 3 ? pulse(time % 1, .5) : 0);
      const p = tau * (kind === 'low' ? 520 : 3100) * t;
      return env*(Math.sin(p)+.23*Math.sin(2*p)+(kind==='low' ? .24*Math.sin(3*p):0));
    }
    if (kind === 'horn') {
      const p = tau * 438 * t;
      return pulse(t,1.16)*(Math.sin(p)+.91*Math.sin(2*p));
    }
    const yelp = kind === 'yelp';
    const hz = kind==='hilo' ? (Math.floor(t/.38)%2 ? 880 : 660) :
               (yelp ? 1080 : 1050) - 430*Math.cos(tau*t*(yelp ? 2.7 : .24) + 1.18);
    phase[0] += tau * hz / rate;
    const p = phase[0];
    return pulse(t,5.55) * Math.tanh(1.3*(Math.sin(p)+.4*Math.sin(2*p)+.18*Math.sin(3*p)));
  }

  function example(bed, kind, db, ear) {
    if (bed.length !== 1400*samples || !cues.includes(kind) || !Number.isFinite(db) ||
        db < -24 || db > 12 || !['left','right'].includes(ear)) throw Error('Invalid scene.');
    const room = Float32Array.from(bed, x=>x/32767);
    const near = ear === 'left' ? 0 : 1, far = 1 - near;
    const wave = new Float32Array(room.length / 2), phase = [0];
    let energy=0, bedEnergy=0;
    for (let i=cueAt; i<wave.length-9; ++i) {
      wave[i] = tone(kind,(i-cueAt)/rate,phase);
      // SNR over complete 6 ms blocks with audible synthetic cue energy.
      if ((i+1)%frame === 0) {
        let x=0, y=0;
        for(let j=i+1-frame;j<=i;j++) {
          x += wave[j] ** 2;
          y += room[j*2+near] ** 2;
        }
        if(x > .0001*frame) {energy+=x; bedEnergy+=y}
      }
    }
    const scale = energy ? Math.sqrt(bedEnergy/energy)*level(db) : 0;
    for(let i=cueAt; i<wave.length-9; ++i) {
      room[i*2+near] += wave[i]*scale;
      room[(i+9)*2+far] += wave[i]*scale*.55;
    }
    return room;
  }

  function render(w, room, {horn=false, mix=null, profile=0, roomDB=-60, estimate=null, speechDB=0}={}) {
    if (!(room instanceof Float32Array) || !room.length || room.length % samples ||
        room.length > rate*2*30 || !room.every(Number.isFinite)) throw Error('Incomplete audio.');
    const blocks = room.length / samples, out = new Float32Array(room.length);
    const classes = new Uint8Array(blocks), reduction = new Float32Array(blocks);
    if (estimate && (mix || estimate.length!==room.length/2 || !estimate.every(Number.isFinite) ||
        ![roomDB,speechDB].every(db=>Number.isFinite(db) && db>=-60 && db<=12))) throw Error('Invalid speech mix.');
    if (mix && (mix.tracks.length!==20 || mix.levels.length!==21 ||
        !mix.tracks.every(stem=>stem.length===room.length/2 && stem.every(Number.isFinite)) ||
        !mix.levels.every(db=>Number.isFinite(db) && db>=-60 && db<=12))) throw Error('Incomplete tracks.');
    const speech = 17, other = 20;
    w.reset_engine(profile,mix ? mix.levels[speech] : estimate ? speechDB : roomDB,
                   mix ? mix.levels[other] : roomDB,+horn);
    const ptr = (method,n) => new Float32Array(w.memory.buffer, w[method](), n);
    const input=ptr('input_ptr',samples), result=ptr('output_ptr',samples);
    const voice=ptr('speech_ptr',frame), extra=ptr('extra_ptr',frame);
    const diff = mix?.levels.map(db=>level(db)-level(mix.levels[other]));
    const active = mix?.tracks.map((_,i)=>i).filter(i=>i!==speech && diff[i]!==0);
    for(let b=0;b<blocks;b++) {
      const offset = b*samples;
      input.set(room.subarray(offset,offset+samples));
      if (estimate) {
        for(let j=0;j<frame;j++){
          const i = b*frame + j - 64;
          voice[j] = i>=0 ? estimate[i] : 0;
        }
      } else if (mix) {
        // Stored estimates have already been aligned to their input frames.
        // The guest mixer consumes them 64 samples later, alongside delayed stereo.
        for(let j=0;j<frame;j++) {
          const i = b*frame + j - 64;
          voice[j] = i>=0 ? mix.tracks[speech][i] : 0;
          let x = 0;
          if (i>=0) for (const k of active) x+=diff[k]*mix.tracks[k][i];
          extra[j]=x;
        }
      }
      // Always supply a timely candidate. Missing inputs select RAW and
      // would make a mute challenge pass with no detection at all.
      classes[b]=w.process_block(2,mix ? 1:0);
      reduction[b]=w.reduction();
      out.set(result,offset);
    }
    return {room,out,classes,reduction};
  }

  async function instantiate(bytes) {
    const {instance} = await WebAssembly.instantiate(bytes,{});
    instance.exports._initialize?.();
    return instance.exports;
  }
  return {example,render,instantiate,cues,names,rate,frame,samples,cueAt};
})();
