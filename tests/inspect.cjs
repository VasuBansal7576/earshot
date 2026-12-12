/* Live QNX replay from one built-in scene. No mic, monitor or audio device. */
const assert=require('node:assert/strict');
const {chromium}=require('playwright-core');
const fs=require('node:fs'),path=require('node:path');
const {inspect,saved}=require('./inspect_helpers.cjs');

(async()=>{
  const [base,folder]=process.argv.slice(2);
  const browser=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  const errors=[];
  try{
    const context=await browser.newContext({viewport:{width:1270,height:920},reducedMotion:'reduce'});
    const p=await context.newPage();
    const audio=[],meta=[];
    await p.addInitScript(()=>{
      const original=MessagePort.prototype.postMessage;
      let unchanged=0,selected=0,compared=0,wrong=0,was=0;
      const input=[];
      window.abCounts=()=>({unchanged,selected,compared,wrong});
      MessagePort.prototype.postMessage=function(data,...args){
        if(data instanceof Float32Array&&data.length===192&&data.byteOffset===776&&data.buffer.byteLength===1544){
          const room=new Float32Array(data.buffer,8,192),requested=document.getElementById('ab-room').getAttribute('aria-pressed')==='true';
          const valid=input.length===2;
          if(was===(requested?1:0)&&valid&&requested){
            for(let i=0;i<192;i++){
              const offset=36+i;
              if(data[i]!==input[Math.floor(offset/192)][offset%192]*.5)wrong++;
            }
            compared++;
          }
          if(valid&&requested&&was>=0){
            selected++;
            was=was===0?2:1;
          }else if(!requested){
            if(was===0)unchanged++;
            was=0;
          }
          input.push(room.slice());if(input.length>2)input.shift();
        }
        return original.call(this,data,...args);
      };
    });
    p.on('websocket',socket=>{
      if(!socket.url().includes('/listen?source=talk_with_friend'))return;
      assert(socket.url().endsWith('&take=1'));
      socket.on('framereceived',({payload})=>{
        if(Buffer.isBuffer(payload))audio.push(payload);
        else meta.push(JSON.parse(payload));
      });
    });
    p.on('pageerror',e=>errors.push(e.message));
    p.on('request',req=>{if(req.url().startsWith('http')&&!req.url().startsWith(base))errors.push(req.url())});
    p.setDefaultTimeout(14000);
    const count=n=>p.waitForFunction(n=>+document.getElementById('count').textContent.replaceAll(',','')>=n,n);
    const wait=()=>p.waitForFunction(()=>document.getElementById('connection').textContent==='QNX ready');
    await p.goto(base+'live.html');
    await wait();
    await p.click('#reset');
    await p.waitForFunction(()=>document.getElementById('fit').value==='normal'&&!document.getElementById('multi').checked);
    await p.click('#start');
    await count(150);
    assert.equal(await p.getAttribute('#ab-qnx','aria-pressed'),'true');
    await p.click('#ab-room');
    await count(240);
    await p.click('#ab-qnx');
    await p.click('[data-test="hang_ai"]');
    await p.waitForFunction(()=>document.getElementById('event').textContent.includes('resumed'));
    const ab=await p.evaluate(()=>abCounts());
    assert.ok(ab.unchanged>=150&&ab.selected>15&&ab.compared>10,JSON.stringify(ab));
    assert.equal(ab.wrong,0);
    console.log('PASS original room samples to the worklet,',JSON.stringify(ab));
    await count(870);
    await p.click('[data-test="kill_ai"]');
    await p.waitForFunction(()=>document.getElementById('event').textContent.includes('Confirmed restart'));
    await count(1400);
    const record=await inspect(p,folder,'onnxruntime');
    assert.equal(await p.isVisible('#ab'),false);
    assert.equal(meta.length,2);
    assert.equal(meta[0].can_inspect,true);
    const {info,room,out}=saved(path.join(folder,record.name+'.html'));
    assert.deepEqual(meta[1].take,info);
    for(let j=0;j<info.blocks;j++){
      const seq=info.first+j, packet=audio[seq];
      assert.equal(packet.readUInt32LE(0),seq);
      assert.equal(packet.length,1544);
      assert(packet.subarray(8,776).equals(room.subarray(j*768,(j+1)*768)));
      assert(packet.subarray(776).equals(out.subarray(j*768,(j+1)*768)));
    }
    assert.equal(errors.length,0);
    await wait();
    fs.writeFileSync(path.join(folder,'inspect.json'),JSON.stringify(record,null,2)+'\n');
    console.log('PASS all',info.blocks*192*2,'saved samples equal the live stream, both directions.');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
