/* The phone simulated entirely with muted streams or recorded fixtures. */
'use strict';
const {setup}=require('./loop_helpers.cjs');
const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
(async()=>{
  const [origin,folder]=process.argv.slice(2);
  const {p,browser,sized,errors,ended,text,has}=await setup(origin);
  p.on('websocket',s=>errors.push('Unexpected '+s.url()));
  try{
    await p.goto(origin+'loop.html');
    assert.ok(await p.isDisabled('#control-record')&&await p.isDisabled('#speaker-file'));
    await p.click('#example');
    assert.equal(await text('difference'),'+152.0 ms');
    await sized([320,360,375,390,430,520,680,798,820,850,930,1024,1280]);
    await p.screenshot({path:path.join(folder,'loop-example.png'),animations:'disabled'});
    const download=async(id,name)=>{
      const [file]=await Promise.all([p.waitForEvent('download'),p.click('#'+id)]);
      assert.equal(file.suggestedFilename(),'earshot-'+name);
      return fs.readFileSync(await file.path());
    };
    assert.equal(JSON.parse(await download('save','delay-example.json')).example,true);
    await p.click('details summary');
    const wave=await download('download','marker-pairs.wav');
    assert.equal(wave.length,384044);
    assert.equal(wave.readUint32LE(24),16000);
    assert.equal(wave.readUint32LE(40),384000);
    await p.click('#clear');
    const use=async(key,name)=>{
      const [picker]=await Promise.all([p.waitForEvent('filechooser'),p.click('#'+key+'-file')]);
      await picker.setFiles(path.join(folder,name+'.wav'));
    };
    await use('control','speaker');
    await has('status','already present');
    assert.ok(await p.isDisabled('#speaker-file'));
    await use('control','control');await has('control-take','6 direct');
    await use('speaker','speaker');await has('speaker-value','32.0 ms');
    await use('earbud','earbud');await has('earbud-value','223.0 ms');
    assert.equal(await text('difference'),'+191.0 ms');
    const record=JSON.parse(await download('save','delay.json'));
    assert.ok(!record.example);
    assert.equal(record.earbud_minus_speaker_ms,191);
    assert.equal(record.records.control.markers,6);
    assert.equal(record.records.speaker.pairs,6);
    assert.equal(record.records.earbud.source,'import');
    await p.click('#example');
    assert.match(await text('status'),/Clear your/);
    await use('speaker','control');await has('status','four clear pairs');
    assert.equal(await text('difference'),'—');
    assert.ok(await p.isDisabled('#save'));
    await p.click('#clear');
    await p.check('#consent');
    await p.evaluate(()=>permission='denied');await p.click('#control-record');await has('status','declined');
    await p.evaluate(()=>permission='slow');await p.click('#control-record');
    await p.waitForFunction(()=>typeof window.grant==='function');
    await p.click('#cancel');await p.evaluate(()=>grant());await ended();
    await p.evaluate(()=>permission='granted');
    await p.click('#control-record');await has('status','Keep the phone still');
    await p.evaluate(()=>window.dispatchEvent(new Event('pagehide')));
    await ended();
    // A genuine interruption during capture cancels the take. An intentional
    // audio clock close before worker analysis of a completed take must not.
    await p.evaluate(()=>{
      const Native=AudioContext;
      window.AudioContext=class extends Native{
        constructor(options){
          super(options);
          if(options.latencyHint==='interactive')window.recordingClock=this;
        }
      };
    });
    await p.click('#control-record');await has('status','Keep the phone still');
    await p.evaluate(()=>recordingClock.suspend());
    await has('status','audio clock was interrupted');await ended();
    await p.click('#control-record');await has('control-take','6 direct',24000);await ended();
    assert.equal(await p.evaluate(()=>takes.length),4);
    assert.equal(await p.evaluate(()=>recordingClock.state),'closed');
    assert.ok(await p.isEnabled('#speaker-record'));
    await sized([390]);
    await p.screenshot({path:path.join(folder,'loop-control.png'),animations:'disabled'});
    assert.deepEqual(errors,[]);
    console.log('PASS example, JSON and coded WAV, uploads, baseline and lost pairs, denied, late and stopped mic, full synthetic recording, no audio request');
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
