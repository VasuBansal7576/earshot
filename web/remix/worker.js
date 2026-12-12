const bytes=Uint8Array.from(atob('@@WASM@@'),x=>x.charCodeAt(0));
const engine=EarshotDSP.instantiate(bytes);
let queue=Promise.resolve();
self.onmessage=({data})=>{
  queue=queue.then(async()=>{
    const {id,room,settings}=data;
    try{
      const result=EarshotDSP.render(await engine,room,settings);
      self.postMessage({id,...result},Object.values(result).map(x=>x.buffer));
    }catch(e){self.postMessage({id,error:e.message})}
  });
};
