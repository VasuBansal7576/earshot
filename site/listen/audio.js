/* Shared local PCM formats. No uploading, permissions or audio context at load. */
'use strict';
window.EarshotAudio = (() => {
  const rate = 16000, frames = 96, channels = 2, samples = frames * channels;
  const clamp = x => Number.isFinite(x) ? Math.min(1, Math.max(-1, x)) : 0;

  async function decode(file, seconds, stereo=true, minimum=.5) {
    if (!file || !file.size || file.size > 25000000) throw Error('Choose an audio file under 25 MB.');
    const ctx = new OfflineAudioContext(2, 1, rate);
    let source;
    try { source = await ctx.decodeAudioData(await file.arrayBuffer()) }
    catch { throw Error('Cannot decode that recording. Try a WAV file.') }
    const multiple = stereo ? frames : 1;
    const n = Math.floor(Math.min(source.length, rate * seconds) / multiple) * multiple;
    if (n < Math.floor(rate * minimum / multiple) * multiple) {
      throw Error('Choose at least ' + minimum + ' seconds of audio.');
    }
    const x = new Float32Array(n * (stereo ? 2 : 1));
    const a = source.getChannelData(0), b = source.getChannelData(1 % source.numberOfChannels);
    for (let i = 0; i < n; i++) {
      if (stereo) { x[i * 2] = clamp(a[i]); x[i * 2 + 1] = clamp(b[i]) }
      else x[i] = clamp((a[i] + b[i]) * .5);
    }
    return x;
  }

  function wav(x, floating=false) {
    const bytes = floating ? 4 : 2;
    const buf = new ArrayBuffer(44 + x.length * bytes), v = new DataView(buf);
    for (const [offset, text] of [[0,'RIFF'],[8,'WAVEfmt '],[36,'data']]) {
      [...text].forEach((c, i) => v.setUint8(offset + i, c.charCodeAt(0)));
    }
    for (const [pos, n] of [[4,buf.byteLength-8],[16,16],[24,rate],[28,rate*2*bytes],[40,buf.byteLength-44]]) {
      v.setUint32(pos, n, true);
    }
    for (const [pos, n] of [[20,floating ? 3 : 1],[22,2],[32,bytes*2],[34,8*bytes]]) v.setUint16(pos,n,true);
    for (let i = 0; i < x.length; i++) {
      if (floating) v.setFloat32(44 + 4*i, x[i], true);
      else v.setInt16(44 + i*2, Math.round(clamp(x[i])*32767), true);
    }
    return URL.createObjectURL(new Blob([buf], {type:'audio/wav'}));
  }

  // Only create a history when requested. Both channels of the room and
  // returned recording keep the same block indices, including zeros.
  class History {
    constructor(seconds=8) {
      this.capacity = Math.floor(rate * seconds / frames);
      this.pairs = Array.from({length:2}, () => new Float32Array(this.capacity * samples));
      this.count = 0;
    }
    add(room, output) {
      const at = this.count % this.capacity * samples;
      this.pairs[0].set(room, at);
      this.pairs[1].set(output, at);
      this.count++;
    }
    read() {
      const length = Math.min(this.count, this.capacity) * samples;
      const start = this.count > this.capacity ? this.count % this.capacity * samples : 0;
      return this.pairs.map(pair => {
        const result = new Float32Array(length);
        result.set(pair.subarray(start, start + length));
        if (start) result.set(pair.subarray(0, start), length - start);
        return result;
      });
    }
    clear() {
      this.pairs.forEach(a => a.fill(0));
      this.count = 0;
    }
  }
  async function recording(file, signal) {
    const response=await fetch(file.path,{signal});
    if(!response.ok)throw Error('Missing recording.');
    const bytes=await response.arrayBuffer();
    if(file.bytes!==undefined&&bytes.byteLength!==file.bytes)throw Error('Incomplete recording.');
    if(globalThis.crypto?.subtle){
      const digest=await crypto.subtle.digest('SHA-256',bytes);
      const hex=Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
      if(hex!==file.sha256)throw Error('The audio and its trace do not match.');
    }
    return bytes;
  }

  async function evidence(file, blocks=1400) {
    const bytes=await recording(file);
    const dv=new DataView(bytes);
    const uint=i=>dv.getUint32(i,true);
    let format=0;
    for(let pos=12;pos+8<=dv.byteLength;){
      const len=uint(pos+4);
      if(pos+8+len>dv.byteLength)break;
      if(uint(pos)===0x20746d66&&len>=16)
        format=dv.getUint16(pos+8,true)===3&&dv.getUint16(pos+10,true)===2&&uint(pos+12)===16000&&dv.getUint16(pos+22,true)===32;
      if(uint(pos)===0x61746164&&format&&len===blocks*192*4){
        const x=new Float32Array(bytes.slice(pos+8,pos+8+len));
        if(x.every(Number.isFinite))return x;
      }
      pos+=8+len+(len%2);
    }
    throw Error('Unrecognized stereo recording.');
  }
  return {rate, frames, samples, decode, wav, History, evidence, recording};
})();
