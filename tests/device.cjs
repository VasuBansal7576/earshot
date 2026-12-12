const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright-core'),{createHash}=require('node:crypto');
const dir=path.resolve(__dirname,'../site/listen/device');
const m=require(path.join(dir,'index.json'));
const source=path.resolve(__dirname,'../docs/evidence/field/sound.json');
const field=require(source);
const hash=b=>createHash('sha256').update(b).digest('hex');
assert.equal(hash(fs.readFileSync(source)),m.field_sha256);
assert.deepEqual(Object.keys(m.runs).sort(),Object.keys(field.series).sort());
assert.equal(Object.keys(m.runs).length,7);
for(const [key,value] of Object.entries(m.samples)){
  const file=fs.readFileSync(path.join(dir,key+'.wav'));
  const trial=field.series[key==='room'?'wire1':key==='street'?'warning2':key];
  const digest=trial.sha256[key==='street'?'capture.s16':'output.s16'];
  assert.equal(hash(file),value.sha256);
  assert.equal(hash(file.subarray(44)),digest);
  assert.equal(value.pcm_sha256,digest);
  assert.equal(value.start_frame,2048+trial.input.lag_frames);
  assert.equal(value.frames,134400);
  if(!m.runs[key])continue;
  const {lane,period_peak_s16:peak_s16,reduce_cdb,device_us,arrival_ns}=m.runs[key];
  for(const series of [lane,peak_s16,reduce_cdb,device_us,arrival_ns]){
    assert.equal(series.length,1900);
    assert.ok(series.every(Number.isFinite));
  }
  assert.equal(Math.max(...peak_s16),trial.peak_s16);
  for(let seq=0;seq<1900;seq++){
    const start=44+seq*384;
    let peak=0;
    for(let i=start;i<start+384;i+=2)peak=Math.max(peak,Math.abs(file.readInt16LE(i)));
    assert.equal(peak_s16[seq],peak);
    assert.ok(peak<=16423 && lane[seq]>=0 && lane[seq]<=3 && device_us[seq]>=0);
    if(seq)assert.ok(arrival_ns[seq]>arrival_ns[seq-1]);
  }
}
for(const [key,v] of Object.entries(field.series)){
  assert.ok(v.exact_in&&v.exact_out&&!v.physical&&!v.audio_network);
  assert.equal(v.device.capture,1900);assert.equal(v.device.playback,1900);
  assert.equal(v.device.channels,2);
  assert.equal(v.sha256['playback.s16'],v.sha256['output.s16']);
  for(const [k,item] of Object.entries(m.runs[key]))if(k in v)assert.deepEqual(item,v[k]);
}
const trial=field.series.stall2.interruption;
assert.ok(trial.observed_interval_ms>=30&&trial.zero_peak_periods===0);
const a=trial.recovered_after_periods;
assert.ok(a>0&&a<52);
assert.ok(trial.phase_change_ms.slice(a+3,a+13).every(x=>Math.abs(x)<=3));
assert.ok(Math.abs(trial.end_phase_change_ms)<3);
const alarm=field.series.warning2.muted_siren;
assert.equal(alarm.all_gains_db,-60);
assert.ok(alarm.settled_correlation.every(x=>x>.95));
assert.ok(alarm.settled_rms_delta_db.every(x=>x>=0));
console.log('PASS 7 card transfers, 6 exact WAV payloads, 7,600 peak checks, 30 ms stall and both alarm channels.');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  if(!origin)return;
  assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+\/$/);
  const b=await chromium.launch({channel:'chrome',headless:true,args:['--mute-audio']});
  try{
    const p=await b.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'});
    const errors=[];
    p.setDefaultTimeout(9500);
    p.on('pageerror',e=>errors.push(e.message));p.on('response',r=>{if(r.status()>=400)errors.push(r.url())});
    const shot=name=>p.screenshot({path:path.join(folder,name+'.png'),animations:'disabled'});
    await p.goto(origin+'device.html');await p.waitForSelector('#play:enabled');
    assert.equal(await p.textContent('#in-pass'),'0 changed');
    assert.equal(await p.textContent('#out-pass'),'0 changed');
    assert.equal(await p.locator('#depths tr').count(),4);
    assert.equal(await p.getAttribute('#output','aria-pressed'),'true');
    await shot('device');
    await p.click('#play');await p.waitForFunction(()=>document.querySelector('#play').textContent.includes('Pause'));
    const before=+await p.inputValue('#seek');
    await p.click('#input');
    assert.ok(+await p.inputValue('#seek')>=before);
    assert.ok((await p.getAttribute('#wav','href')).endsWith('/room.wav'));
    await p.click('#output');await p.click('#play');
    for(const [name,key,seq] of [
      ['crash','faults2',m.runs.faults2.disruptions.kill.first_missing_big],
      ['pause','faults2',m.runs.faults2.disruptions.pause.first_missing_big],
      ['burst','faults2',m.runs.faults2.disruptions.loud.first],
      ['siren','warning2',alarm.first_active_period],
      ['stall','stall2',trial.pause_after_publish],
      ['baseline','graph2',200]]){
      await p.click('#'+name);
      assert.equal(await p.getAttribute('#'+name,'aria-pressed'),'true');
      assert.ok((await p.getAttribute('#wav','href')).endsWith('/'+key+'.wav'));
      const at=seq*96+10-m.samples[key].start_frame;
      await p.fill('#seek',String(at));
      assert.equal(await p.textContent('#decision'),['Raw room','Backup model','Main model','Warning'][m.runs[key].lane[seq]]);
      assert.equal(await p.textContent('#elapsed'),(m.runs[key].device_us[seq]/1000).toFixed(2)+' ms');
      await p.click('#next');assert.equal(await p.textContent('#number'),'Period '+(seq+2).toLocaleString('en-US')+' / 1,900');
      await p.click('#prev');assert.equal(await p.textContent('#number'),'Period '+(seq+1).toLocaleString('en-US')+' / 1,900');
    }
    await p.click('#siren');await p.click('#input');assert.match(await p.getAttribute('#wav','href'),/street\.wav$/);
    await p.fill('#volume','5');assert.equal(await p.textContent('#amount'),'5%');
    await p.click('#rewind');await p.click('#output');
    for(const width of [320,360,375,390,454,550,596,680,840,860,960,1001,1160,1280]){
      await p.setViewportSize({width,height:1000});
      const full=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert.ok(full<=width+1,full+' > '+width);
      const geometry=await p.evaluate(()=>{
        const rect=s=>document.querySelector(s).getBoundingClientRect();
        return ['#input','#output'].every(s=>rect(s).height>=rect(s+' canvas').height)&&
          rect('#input').bottom<=rect('#output').top&&rect('#output').bottom<=rect('#lanes').top&&
          rect('#lanes').bottom<=rect('#seek').top;
      });
      assert.ok(geometry,'Overlapping sound card tracks at '+width);
      if(width===390)await shot('device-mobile');
    }
    await p.goto(origin+'device.html#stall');await p.waitForSelector('#stall[aria-pressed="true"]');
    assert.equal(await p.getAttribute('#stall','aria-pressed'),'true');
    const corrupt=Buffer.from(fs.readFileSync(path.join(dir,'stall2.wav')));corrupt[64358]^=1;
    await p.route('**/device/stall2.wav',r=>r.fulfill({body:corrupt}));
    await p.reload();await p.waitForSelector('#error',{state:'visible'});
    assert.match(await p.textContent('#error'),/does not match/);
    assert.ok(await p.isDisabled('#play'));
    assert.deepEqual(errors,[]);
    console.log('PASS 6 moments, range and keyboard controls, synced A/B, SHA mismatch blocked, 14 sizes.');
  }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
