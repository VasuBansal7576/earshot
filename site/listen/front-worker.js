'use strict';
importScripts('front-core.js');
self.onmessage=({data})=>{
  try {
    const {voice,strength}=SpatialFilter.run(data.module,data.room);
    self.postMessage({voice,strength},[voice.buffer,strength.buffer]);
  } catch(e) {
    self.postMessage({error:e.message});
  } finally {
    data.room.fill(0);
    self.close();
  }
};
