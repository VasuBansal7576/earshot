/* The label and isolated signals are available to the scorer. Only the two-ear
 * sum enters the filter. Use the same arithmetic in the browser and replay. */
'use strict';
globalThis.EarshotTable = (() => {
  const frames = 96000, delay = 64;
  const levels = {'-6':.5011872336272722, '0':1, '6':1.9952623149688795};
  const orders = ['012','021','102','120','201','210'];

  function check(ok, message='Invalid table recording.') {
    if (!ok) throw Error(message);
  }

  function clip(x, n, scale) {
    check(x instanceof Float32Array && x.length >= n);
    const dry = new Float64Array(n);
    let dc = 0;
    for (let i=0; i<n; i++) {
      check(Math.abs(x[i])<=1, 'Choose a clip without overloaded samples.');
      dc += x[i];
    }
    dc /= n;
    let sum = 0;
    for (let i=0; i<n; i++) {
      const y = (x[i]-dc)*Math.min(1,i/160,(n-1-i)/160);
      sum += y*y;
      dry[i] = y;
    }
    const rms = Math.sqrt(sum/n);
    check(rms>.0001, 'Too quiet. Choose a clear spoken line.');
    for (let i=0; i<n; i++) dry[i] *= scale/rms;
    return dry;
  }

  function project(dry, ir) {
    const [l,r] = ir, n = dry.length, pair = new Float64Array(2*n);
    check(l.length===73 && r.length===73);
    for (let i=0; i<n; i++) {
      let a=0, b=0;
      for (let j=0, end=Math.min(i+1,l.length); j<end; j++) {
        const v = dry[i-j];
        a += v*l[j];
        b += v*r[j];
      }
      pair[i*2] = a;
      pair[i*2+1] = b;
    }
    return pair;
  }

  function scene(bank, voices, order, db) {
    check(orders.includes(order) && [-6,0,6].includes(db) && voices.length===3);
    const n = Math.floor(Math.min(frames,voices[0].length)/96)*96;
    check(n>=333*96, 'Choose at least two seconds of speech.');
    const dry = voices.map((v,i)=>clip(v,n,i===0?levels[db]:1));
    const facing = [], references = [], seats = [...order].map(Number);
    let peak=0;
    for (let view=0; view<3; view++) {
      const room = new Float64Array(n*2);
      for (const [chair,speaker] of seats.entries()) {
        const source = project(dry[speaker],bank[chair-view+2]);
        if (!speaker) references.push(source);
        for (let j=0; j<room.length; j++) room[j] += source[j];
      }
      for (const v of room) peak = Math.max(peak,Math.abs(v));
      facing.push(room);
    }
    check(peak>0 && isFinite(peak));
    const gain = .44/peak, count = n-delay;
    function scaled(x) {
      const out = new Float32Array(x.length);
      for (let j=0; j<x.length; j++) out[j] = x[j]*gain;
      return out;
    }
    const rooms = facing.map(scaled);
    rooms.forEach(SpatialFilter.stereo);
    const target = references.map(scaled);
    return {n,count,order,db,rooms,target,alone:scaled(dry[0]),gain};
  }

  function siSnr(ref, output, n, mono) {
    let xx=0, yy=0, xy=0, mx=0, my=0;
    for (let i=0; i<n; i++) {
      const x = (ref[i*2]+ref[i*2+1])*.5;
      const y = mono ? output[i+delay] : (output[i*2]+output[i*2+1])*.5;
      mx+=x; my+=y;
      xx+=x*x; yy+=y*y; xy+=x*y;
    }
    xx-=mx*mx/n; yy-=my*my/n; xy-=mx*my/n;
    if (!(xx>1e-12 && yy>1e-12)) return null;
    const projection = xy*xy/xx;
    if (!(projection>1e-15 && yy-projection>1e-15)) return null;
    return 10*Math.log10(projection/(yy-projection));
  }

  function score(scene, front) {
    const {target,rooms,count} = scene;
    return target.map((x,i)=>{
      const room = siSnr(x,rooms[i],count,false);
      const forward = siSnr(x,front[i],count,true);
      return {room,forward,change:room==null||forward==null ? null : forward-room};
    });
  }

  function compare(voices, checkVoices) {
    check(voices.length===3 && checkVoices.length===3);
    let peak=0,energy=0,error=0;
    for (let i=0; i<3; i++) {
      const a=voices[i],b=checkVoices[i];
      check(a.length===b.length && a.length%96===0);
      for (let j=0; j<a.length; j++) {
        check(Math.abs(b[j])<=1 && (j>=delay || !b[j]));
        const d=b[j]-a[j];
        peak=Math.max(peak,Math.abs(d));
        energy+=b[j]*b[j];
        error+=d*d;
      }
    }
    check(energy>1e-15 && peak<1e-4 && energy>error*1e8,
          'The two filters disagree. This comparison is unavailable.');
    return {peak,energy,error,ratio:error===0?null:10*Math.log10(energy/error)};
  }

  function views(scene, front) {
    const {rooms,alone,count}=scene;
    const mono = x=>SpatialFilter.expand(x,count,delay);
    const tracks = [...rooms.map(x=>x.subarray(0,count*2)),...front.map(mono),SpatialFilter.expand(alone,count)];
    const stats=tracks.map(x=>{
      let sum=0,peak=0;
      for (const v of x) {sum+=v*v;peak=Math.max(peak,Math.abs(v))}
      const rms=Math.sqrt(sum/x.length);
      check(rms>1e-7 && Number.isFinite(rms),'Too little signal. Try a different clip.');
      return {rms,peak};
    });
    const level=Math.min(.065,...stats.map(({rms,peak})=>.489*rms/peak));
    const matched=tracks.map((x,k)=>{
      const gain=level/stats[k].rms;
      const y=new Float32Array(x.length);
      for (let i=0; i<x.length; i++) y[i]=gain*x[i];
      return y;
    });
    return {tracks:matched, scores:score(scene,front), level};
  }
  return {frames,delay,orders,scene,score,compare,views};
})();
