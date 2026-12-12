'use strict';
const fs=require('node:fs');
function microphone(){
  window.recTest={mode:'denied',requests:[],tracks:[],signals:[]};
  Object.defineProperty(navigator.mediaDevices,'getUserMedia',{value:async options=>{
    const state=window.recTest;
    state.requests.push(options);
    if(state.mode==='denied')throw new DOMException('Fixture','NotAllowedError');
    const ctx=new AudioContext(),osc=ctx.createOscillator();
    osc.frequency.value=233;
    const output=ctx.createMediaStreamDestination();
    osc.connect(output);
    osc.start();
    await ctx.resume();
    state.signals.push(ctx);
    const track=output.stream.getAudioTracks()[0];
    state.tracks.push(track);
    if(state.mode==='wait')await new Promise(resolve=>{state.reply=resolve});
    return output.stream;
  }});
}

// A permitted reader from the demo. Exercise the ordinary mono file path.
function wav(seconds,quiet=false){
  const data=fs.readFileSync('site/listen/table/0.pcm');
  const bytes=Math.round(seconds*16000)*2,buffer=Buffer.alloc(44+bytes);
  buffer.write('RIFF');buffer.writeUInt32LE(36+bytes,4);buffer.write('WAVEfmt ',8);
  for(const [i,x] of [[16,16],[24,16000],[28,32000],[40,bytes]])buffer.writeUInt32LE(x,i);
  for(const [i,x] of [[20,1],[22,1],[32,2],[34,16]])buffer.writeUInt16LE(x,i);
  buffer.write('data',36);
  if(!quiet)for(let i=0;i<bytes;i+=data.length)data.copy(buffer,i+44,0,Math.min(data.length,bytes-i));
  return {name:'personal-test.wav',mimeType:'audio/wav',buffer};
}

module.exports={microphone,wav};
