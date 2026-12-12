const {chromium}=require('playwright-core');
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),{createHash}=require('node:crypto');
require('../site/listen/pressure.js');
const {place,blockAt}=global.EarshotPressure;
const stats=require('../docs/evidence/field/load.json');
const root=path.resolve(__dirname,'../site/listen/pressure');
const data=require(path.join(root,'index.json'));
const hash=x=>createHash('sha256').update(x).digest('hex');
assert.equal(data.runs.length,4);
assert.equal(data.repeat_equal,stats[0].output_hash===stats[1].output_hash);
for(const row of data.runs){
  const raw=fs.readFileSync(path.join(root,row.name+'.pcm'));
  const input=new Float32Array(raw.buffer,raw.byteOffset,raw.length/4);
  assert.equal(hash(raw),row.output_hash);
  const summary=stats.find(s=>s.name===row.name);
  for(const [k,v] of Object.entries(summary))assert.deepEqual(row[k],v);
  assert.equal(input.length,1400*192);
  assert.equal(hash(place(input,row.arrivals_ns,null).pcm),row.output_hash);
  const model=place(input,row.arrivals_ns,32);
  assert.equal(model.largest,row.initial_32ms.largest_gap_frames);
  assert.equal(model.delay,row.initial_32ms.delay_frames);
  let last=Infinity;
  for(const reserve of [0,1,8,16,31,32,48,65,120]){
    const replay=place(input,row.arrivals_ns,reserve);
    assert.ok(replay.delay<=last);last=replay.delay;
    for(let i=0;i<1400;i++){
      const frame=replay.starts[i];
      assert.equal(blockAt(replay.starts,frame),i);
      assert.equal(blockAt(replay.starts,frame+95),i);
      assert.ok((frame+reserve*16)*62500>=row.arrivals_ns[i]);
      if(frame>=134400)continue;
      assert.deepEqual(replay.pcm.subarray(frame*2,frame*2+192),input.subarray(i*192,i*192+Math.min(192,(134400-frame)*2)));
    }
    for(const [a,b,i] of replay.gaps){
      assert.equal(blockAt(replay.starts,a),~i);
      assert.ok(replay.pcm.subarray(2*a,2*b).every(v=>!v));
    }
  }
  assert.throws(()=>place(input,[...row.arrivals_ns].reverse(),32));
}
console.log('PASS original sample hashes, all four 1,400-packet schedules at nine reserves, no early samples.');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  if(!origin)return;
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await b.newPage({viewport:{width:1440,height:1040},reducedMotion:'reduce'});
    p.setDefaultTimeout(8000);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400)errors.push(r.url())});
    const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    await p.goto(origin+'priority.html');
    await p.waitForSelector('#board[aria-busy="false"]');
    assert.ok(await p.isEnabled('#play'),await p.textContent('#error'));
    assert.equal(await p.textContent('#blocked'),'834');
    assert.equal(await p.textContent('#lost'),'4.978 s');
    await p.fill('#scrub','32064');assert.match(await p.textContent('#packet'),/Waiting for packet 171/);
    await shot('priority');
    await p.click('#play');await p.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause'));
    await p.click('[data-row="high"] canvas');assert.equal(await p.textContent('#blocked'),'0');
    assert.equal(await p.textContent('#lost'),'0.00 ms');
    assert.ok(parseFloat(await p.textContent('#pos'))>2);
    await p.click('[data-row="inverted"]');
    await p.click('#joined');assert.ok(await p.isDisabled('#buffer'));
    assert.match(await p.textContent('#packet'),/^Packet/);
    await p.click('#play');
    await p.click('#again');
    assert.equal(await p.textContent('#packet'),'Packet 1 / 1,400');
    await p.click('#clock');
    await p.click('[data-row="contended"]');
    assert.equal(await p.textContent('#lost'),'16.69 ms');
    await p.fill('#buffer','120');await p.waitForFunction(()=>document.querySelector('#lost').textContent==='0.00 ms');
    const link=await p.getAttribute('#download','href');
    assert.match(link,/^blob:/);
    const saved=await p.evaluate(async url=>{
      const bytes=await(await fetch(url)).arrayBuffer();
      const hash=await crypto.subtle.digest('SHA-256',bytes.slice(44));
      return Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('');
    },link);
    assert.equal(saved,stats[3].output_hash);
    await p.fill('#buffer','32');await p.click('[data-row="inverted"]');
    await p.waitForFunction(()=>document.querySelector('#lost').textContent==='4.978 s');
    for(const width of [320,360,375,390,454,550,596,680,840,860,960,1001,1160,1280]){
      await p.setViewportSize({width,height:1000});
      const full=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(full<=width+1,full+' > '+width);
      if(width===390)await shot('priority-mobile');
    }
    await p.goto(origin+'priority.html?row=3');await p.waitForSelector('#play:enabled');
    assert.equal(await p.textContent('#name'),'Output first');
    await p.route('**/pressure/high.pcm',r=>r.fulfill({body:'bad'}));
    await p.reload();await p.waitForSelector('#error',{state:'visible'});
    assert.ok(await p.isDisabled('#play'));
    assert.deepEqual(errors,[]);
    console.log('PASS packet vs arrival A/B, exact WAV, reserve, corruption rejection and 14 sizes.');
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
