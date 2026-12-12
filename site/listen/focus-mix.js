/* Offline speech and stereo residual. Preserve a single time scale through
 * model look-ahead and the optional fitting filter's group delay. */
'use strict';
globalThis.EarshotFocus = (() => {
  const rate=16000;
  function energy(x) {
    let sum=0, peak=0;
    for(const v of x){sum+=v*v;peak=Math.max(peak,Math.abs(v))}
    return {rms:Math.sqrt(sum/x.length),peak};
  }
  function levels(data,match) {
    const stats=data.map(energy);
    // Match source and personalized mix by attenuation only. Keep the
    // residual at the source gain so tiny residuals never get boosted.
    const floor=Math.min(stats[0].rms,stats[1].rms);
    const weights=stats.map((s,i)=>match&&floor>1e-6&&i<2?floor/s.rms:1);
    weights[2]=weights[0];
    const trim=Math.min(1,.5/Math.max(1e-8,...stats.map((s,i)=>s.peak*weights[i])));
    return data.map((x,i)=>{
      const gain=weights[i]*trim;
      return Float32Array.from(x,v=>v*gain);
    });
  }
  function analyze(room, voice) {
    const n=voice.length, bins=260, tracks=[new Float32Array(bins),new Float32Array(bins)];
    const frames=Math.ceil(n/1600), sums=[new Float64Array(frames),new Float64Array(frames)];
    for(let i=0;i<n;i++){
      const v=voice[i], l=room[2*i]-v, r=room[2*i+1]-v;
      const at=Math.floor(i/1600), bar=Math.floor(i*bins/n);
      sums[0][at]+=v*v; sums[1][at]+=(l*l+r*r)*.5;
      tracks[0][bar]=Math.max(tracks[0][bar],Math.abs(v));
      tracks[1][bar]=Math.max(tracks[1][bar],Math.abs(l),Math.abs(r));
    }
    // Find a 2-second stretch with substantial estimated speech AND residual.
    // This is a navigation aid, never an intelligibility prediction.
    const candidates=[];
    for(let i=0;i<=frames-20;i++){
      const [s,r]=sums.map(x=>x.subarray(i,i+20).reduce((a,b)=>a+b,0));
      candidates.push({start:i/10,s,r});
    }
    const loud=Math.max(0,...candidates.map(x=>x.s));
    const choice=candidates.filter(x=>x.s>=Math.max(.2*loud,.032)&&x.r>.032)
      .sort((a,b)=>b.r/b.s-a.r/a.s)[0];
    return {tracks,hard:choice?.start??null};
  }
  function mixEngine(w, source, voice) {
    if (voice.length*2!==source.length || !source.length || source.length%192 ||
        source.length>rate*2*20 || !voice.every(Number.isFinite)) throw Error('Invalid audio shape.');
    const n=source.length, padded=new Float32Array(n+384), estimate=new Float32Array(n/2+192);
    padded.set(source); estimate.set(voice);
    const analysis=analyze(source,voice);
    let originalProfile=-1;
    function render({speechDB,roomDB,profile}) {
      if (!Number.isInteger(profile)||profile<0||profile>3) throw Error('Invalid profile.');
      const delay=(64+(profile?110:0))*2;
      const process=(voiceGain,roomGain)=>EarshotDSP.render(w,padded,
        {estimate,speechDB:voiceGain,roomDB:roomGain,profile});
      const {out,classes,reduction}=process(speechDB,roomDB);
      const mix=out.slice(delay,delay+n);
      // Recompute this render only when the filter changes.
      const rest=profile===originalProfile ? null : process(-60,0).out.slice(delay,delay+n);
      originalProfile=profile;
      return {mix,rest,alarms:classes.slice(0,n/192),reduction:reduction.slice(0,n/192)};
    }
    return {analysis,render};
  }
  return {mixEngine,analyze,levels,energy};
})();
