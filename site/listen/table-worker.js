/* Public recordings are exact, losslessly stored QNX estimates. The private
 * path runs in this worker unless the listener explicitly selects Local QNX. */
'use strict';
importScripts('front-core.js','table-core.js');
const {scene,compare,views,orders}=EarshotTable;
const verify = (ok,fail='Cannot verify this recording. Reload the listening room.') => {
  if (!ok) throw Error(fail);
};
async function digest(x) {
  const sum=new Uint8Array(await crypto.subtle.digest('SHA-256',x));
  return Array.from(sum,b=>b.toString(16).padStart(2,'0')).join('');
}
async function asset(name,hash) {
  const response=await fetch(name,{redirect:'error',credentials:'omit'});
  verify(response.ok,'Cannot load the room. Check your connection and try again.');
  const raw=await response.arrayBuffer();
  if (hash) verify(await digest(raw)===hash);
  return raw;
}
const parse=b=>JSON.parse(new TextDecoder().decode(b));
const join=arrays=>{
  const n=arrays[0].length, y=new Float32Array(n*arrays.length);
  arrays.forEach((x,i)=>{verify(x.length===n);y.set(x,i*n)});
  return y;
};
const split=flat=>{
  const n=flat.length/3;
  return [0,1,2].map(i=>flat.subarray(i*n,(i+1)*n));
};

async function expand(data,length) {
  verify(typeof DecompressionStream==='function','Use a browser with gzip support to play the QNX recordings.');
  const source=new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'));
  const reader=source.getReader(),out=new Uint8Array(length);
  let n=0;
  try {
    for (;;) {
      const {done,value}=await reader.read();
      if (done) break;
      verify(n+value.length<=length);
      out.set(value,n);
      n+=value.length;
    }
    verify(n===length);
    return new Uint32Array(out.buffer);
  }finally{await reader.cancel()}
}

async function archive(key,record,encoded,rooms,tab) {
  const raw=await encoded;
  const packed=join(tab);
  verify(raw.byteLength===record.bytes && await digest(packed)===record.browser);
  verify(await digest(join(rooms))===record.stereo);
  const output=new Uint32Array(packed.buffer);
  const mask=await expand(raw,output.byteLength);
  for(let i=0;i<output.length;i++) output[i]^=mask[i];
  verify(await digest(output)===record.raw);
  return split(packed);
}

async function local(rooms) {
  const raw=join(rooms);
  const response=await fetch('/table',{method:'POST',mode:'same-origin',redirect:'error',
    body:raw, headers:{'Content-Type':'application/octet-stream'}});
  const notes={
    400:'Not enough clear stereo information. Try a different phrase.',
    409:'Stop listening and disconnect any paired phone before checking the table.',
    503:'Check the development guest and the direction helper on this Mac.'
  };
  verify(response.ok,notes[response.status]||'Cannot check this room on QNX. Try Live.command.');
  const blocks=Number(response.headers.get('X-Table-Blocks'));
  const p99=Number(response.headers.get('X-Table-P99-Ns'));
  const max=Number(response.headers.get('X-Table-Max-Ns'));
  const pcm=await response.arrayBuffer();
  verify(pcm.byteLength===raw.byteLength/2 && blocks===raw.length/192);
  verify(Number.isInteger(p99)&&Number.isInteger(max)&&p99>0&&max>=p99);
  verify(await digest(pcm)===response.headers.get('X-Table-Output'));
  return {voice:split(new Float32Array(pcm)),timing:{blocks,p99,max}};
}

async function render({order,db,privateClip,guest}) {
  verify(typeof crypto.subtle!=='undefined','Open the secure listening room or use the local launcher.');
  verify(orders.includes(order)&&[-6,0,6].includes(db));
  const key=order+'_'+db;
  const recorded=!privateClip&&!guest;
  const [source,catalog]=await Promise.all([
    asset('table/inputs.json'),recorded?asset('table/catalog.json').then(parse):null
  ]);
  const config=parse(source);
  verify(config.version===1 && config.rate===16000 && config.samples===96000);
  verify(config.readers.length===3 && config.ir.length===5);
  if (recorded) verify(catalog.schema===1&&catalog.inputs===await digest(source));
  const record=catalog?.cases[key];
  const [readers,module,delta]=await Promise.all([
    Promise.all(config.readers.map(async ({file,sha256},i)=>{
      if(i===0&&privateClip) return privateClip;
      verify(file===i+'.pcm');
      const bytes=await asset('table/'+file,sha256);
      verify(bytes.byteLength===192000);
      return Float32Array.from(new Int16Array(bytes),v=>v/32768);
    })),
    asset('front.wasm',config.model).then(raw=>WebAssembly.compile(raw)),
    recorded?asset('table/'+key+'.delta',record.delta):null
  ]);
  const setup=scene(config.ir,readers,order,db);
  const tab=setup.rooms.map(stereo=>SpatialFilter.run(module,stereo).voice);
  let front=tab, timing=null;
  if (recorded) front=await archive(key,record,delta,setup.rooms,tab);
  if (guest) ({voice:front,timing}=await local(setup.rooms));
  const parity=front===tab?null:compare(tab,front);
  const output=views(setup,front);
  if (recorded) {
    verify(record.seat===order.indexOf('0') && record.level_db===db);
    output.scores.forEach((row,i)=>{
      for(const k of ['room','forward','change'])
        verify(row[k]!==null && Math.abs(row[k]-record.scores[i][k])<.00001);
    });
  }
  return {...output,parity,timing,engine:guest?'Local QNX':recorded?'QNX recording':'In this tab'};
}

self.onmessage=async e=>{
  try {
    const result=await render(e.data);
    self.postMessage(result,result.tracks.map(x=>x.buffer));
  } catch (error) {
    self.postMessage({error:error?.constructor===Error?error.message:'Could not assemble the table. Try the latest version of your browser.'});
  }
};
