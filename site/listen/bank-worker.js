// One verified instance handles a group at a time. No network requests after import.
'use strict';
importScripts('bank-core.js');
let run;
self.onmessage=async({data})=>{
  try{
    if(data.type==='load'){
      if(run)throw Error('Model already loaded.');
      run=await EarshotBank.open(data.code,data.model);
      data.model.fill(0);
      self.postMessage({type:'ready'});
      return;
    }
    if(!run||data.type!=='render')throw Error('Choose a recording after loading the model.');
    const {group,room}=data;
    try{
      const audio=run(group,room,(done,total)=>self.postMessage({type:'progress',group,done,total}));
      self.postMessage({type:'audio',group,audio},[audio.buffer]);
    }finally{room.fill(0)}
  }catch(e){self.postMessage({type:'error',message:e.message})}
};
