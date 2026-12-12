/* Retain one eighth of each original channel for the UW speech model.
 * Only the speech model sees this signal. The original stereo room, including
 * sounds off to the side, must still reach the detector and output path. */
'use strict';
globalThis.SpeechInFront = (() => {
  const filterDigest='d050362fe9fd9f025be98c7e96de03c22b8ed4be683e17bd400681090a11cf22';
  function prepare(module,room){
    SpatialFilter.stereo(room);
    if(room.length>16000*2*20) throw Error('Choose a recording of up to 20 seconds.');
    // One zero block drains the 64-frame spatial delay. The downstream
    // speech model handles its own, separate 64-frame delay.
    const padded=new Float32Array(room.length+192);
    padded.set(room);
    const {voice}=SpatialFilter.run(module,padded);
    padded.fill(0);
    const input=new Float32Array(room.length);
    for(let i=0;i<room.length;i++){
      const center=Math.fround(.875*voice[(i>>1)+64]);
      input[i]=center+.125*room[i];
    }
    voice.fill(0);
    return input;
  }
  return {prepare,filterDigest};
})();
