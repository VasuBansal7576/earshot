/* One transport, sample-synchronous stems. Route changes don't seek or
 * re-decode. An AudioContext is created only in response to Play. */
'use strict';
window.EarshotPlayer = class extends EventTarget {
  constructor(onTick, volume=.2) {
    super();
    this.onTick = onTick;
    this.volume = volume;
    this.ctx = null;
    this.duration = this.offset = this.channel = this.version = 0;
    this.playing = false;
    this.speed = 1;
    this.active = [];
    this.retired = new Set();
    this.hidden = () => { if (document.hidden) this.pause() };
    document.addEventListener('visibilitychange',this.hidden);
  }
  set(data, channel=0, rate=16000) {
    this.clear();
    if (!data.length || !data[0].length || data.some(x=>x.length !== data[0].length || x.length%2))
      throw Error('Audio lengths do not match.');
    this.data = data;
    this.channel = channel;
    this.rate = rate;
    this.duration = data[0].length/rate/2;
    this.onTick(0,false);
  }
  clear() {
    this.stopSources();
    this.data = this.buffers = null;
    this.duration = this.offset = 0;
  }
  release() {
    this.clear();
    document.removeEventListener('visibilitychange',this.hidden);
    this.ctx?.close();
    this.ctx = null;
  }
  time() {
    if (!this.playing) return this.offset;
    return Math.min(this.duration,this.offset+Math.max(0,this.ctx.currentTime-this.started)*this.speed);
  }
  select(i) {
    this.channel=i;
    for(const [j,{gain}] of this.active.entries())
      gain.gain.setTargetAtTime(i===j ? this.volume : 0,this.ctx.currentTime,.004);
  }
  stopSources() {
    ++this.version;
    this.playing=false;
    cancelAnimationFrame(this.frame);
    for(const {src,gain} of [...this.active,...this.retired]) {
      src.onended=null;
      src.stop(); src.disconnect(); gain.disconnect();
    }
    this.active.length=0;
    this.retired.clear();
  }
  pause() {
    const wasPlaying=this.playing;
    this.offset=this.time();
    this.stopSources();
    if(this.data) this.onTick(this.offset,false);
    if(wasPlaying)this.dispatchEvent(new Event('pause'));
  }
  seek(t, speed=this.speed) {
    const wasPlaying = this.playing;
    this.stopSources();
    this.speed=speed;
    this.offset=Math.min(Math.max(0,t),this.duration);
    this.onTick(this.offset,false);
    if (wasPlaying && this.offset<this.duration) this.startSources();
  }
  activate() {
    const ctx=this.ctx ??= new AudioContext();
    return ctx.resume();
  }
  prepare(data) {
    return data.map(x=>{
      const buffer=this.ctx.createBuffer(2,x.length/2,this.rate);
      const l=buffer.getChannelData(0), r=buffer.getChannelData(1);
      for(let i=0;i<l.length;i++) {l[i]=x[2*i];r[i]=x[2*i+1]}
      return buffer;
    });
  }
  // Switch complete, equally long offline renders on the same sample clock.
  // An in-progress phrase keeps its position when a mix slider changes.
  replace(data) {
    if(!this.data || data.length!==this.data.length || data.some(x=>x.length!==this.data[0].length))
      throw Error('Replacement tracks differ in length.');
    this.data=data;
    if(!this.playing){ this.buffers=null; return }
    const buffers=this.prepare(data), at=Math.max(this.started,this.ctx.currentTime+.016);
    const where=this.offset+(at-this.started)*this.speed;
    this.buffers=buffers;
    if(where+.04>=this.duration)return;
    for(const pair of this.active){
      const {src,gain}=pair;
      this.retired.add(pair);
      gain.gain.cancelScheduledValues(at);
      gain.gain.setTargetAtTime(0,at,.004);
      src.onended=()=>{src.disconnect(); gain.disconnect(); this.retired.delete(pair)};
      src.stop(at+.03);
    }
    cancelAnimationFrame(this.frame);
    ++this.version;
    this.offset=where;
    this.startSources(at,true);
  }
  async play() {
    if(!this.data || this.playing || document.hidden) return;
    const version=++this.version;
    await this.activate();
    if(version!==this.version || !this.data || document.hidden) return;
    this.buffers ??= this.prepare(this.data);
    if (this.offset>=this.duration-.001) this.offset=0;
    this.startSources();
  }
  startSources(at=this.ctx.currentTime+.012, fade=false) {
    const ctx=this.ctx, version=++this.version;
    this.active=this.buffers.map((b,i)=>{
      const gain=ctx.createGain(),src=ctx.createBufferSource();
      src.buffer=b;
      src.playbackRate.value=this.speed;
      gain.gain.value=!fade && i===this.channel ? this.volume : 0;
      if(fade && i===this.channel)gain.gain.setTargetAtTime(this.volume,at,.004);
      src.connect(gain).connect(ctx.destination);
      return {gain,src};
    });
    this.active[0].src.onended=()=>{
      if(version!==this.version) return;
      this.stopSources(); this.offset=0; this.onTick(0,false);
      this.dispatchEvent(new Event('ended'));
    };
    this.started=at;
    for(const {src} of this.active)src.start(this.started,this.offset);
    this.playing=true;
    this.dispatchEvent(new Event('play'));
    const next=()=>{
      if(version!==this.version)return;
      this.onTick(this.time(),true);
      this.frame=requestAnimationFrame(next);
    };
    next();
  }
};
