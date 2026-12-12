/* No audio devices. Check cut locations, both channels, pitch, level and
 * duration on exactly the paired samples the phrase control plays. */
'use strict';
const {rate,render}=require('../site/listen/slow.js');
const assert=require('node:assert/strict');
const times=[];
const start=491,count=4*rate;
const room=new Float32Array(2*(start+count+13));
const mix=new Float32Array(room.length);
function tone(f) {
  room.fill(1);mix.fill(1);
  for(let i=0;i<count;i++){
    const j=2*(i+start);
    room[j]=.4*Math.sin(2*Math.PI*i*f/rate);
    room[j+1]=.3*Math.cos(2*Math.PI*i*f/rate);
    mix[j]=room[j]*-.5;
    mix[j+1]=room[j+1]*.5;
  }
}
let worst=0,runs=0;
for(const f of [85,110,177,270,440,620,1000,1900]){
  tone(f);
  for(const speed of [1,.8,.65]){
    const before=performance.now();
    const {data,first,next}=render([room,mix],start,count,speed);
    times.push(performance.now()-before);
    const length=Math.round(count/speed),second=length+rate/4;
    assert.equal(next,second/rate);
    assert.equal(first,length/rate);
    assert.equal(data.length,2*(length+second));
    assert.ok(data.subarray(2*length,2*second).every(x=>x===0));
    assert.equal(Math.abs(data[0])+Math.abs(data.at(-1)),0);
    let changes=0,total=0;
    for(let i=0;i<length;i++) {
      const j=i*2,k=2*second+j;
      assert.ok(Math.abs(data[j])<=.400001&&Math.abs(data[j+1])<=.300001);
      assert.ok(data[k]===-.5*data[j] && data[k+1]===.5*data[j+1]);
      if(speed===1&&i>=80&&i<length-80) {
        assert.equal(data[j],room[2*start+j]);
        assert.equal(data[j+1],room[2*start+j+1]);
      }
      changes+=i&&data[j-2]<0&&data[j]>=0?1:0;
      total+=data[j]*data[j];
    }
    const error=Math.abs(changes/first-f);
    assert.ok(error<1,'Pitch drift '+error+' Hz at '+f+' Hz');
    assert.ok(Math.sqrt(total/length)>.24,'Lost tone at '+f+' Hz');
    worst=Math.max(worst,error);
    runs++;
  }
}
tone(225);
for(const size of [7680,8113,16000,31999,63999]){
  const offset=start+count-size;
  const x=render([room,mix],offset,size,.65,true);
  const end=Math.round(x.first*rate)*2;
  assert.deepEqual(x.data.slice(0,end),x.data.slice(-end));
  const y=render([new Float32Array(room.length),mix],offset,size,.8);
  assert.ok(y.data.slice(0,Math.round(y.first*rate)*2).every(v=>v===0));
  assert.ok(y.data.slice(-2000).some(v=>v>.1));
  const z=render([room,new Float32Array(mix.length)],offset,size,.65);
  assert.ok(z.data.slice(Math.round(z.next*rate)*2).every(v=>v===0));
  // Both boundary regions remain in place, including sub-hop lengths.
  assert.ok(Math.abs(z.data[200]-room[2*offset+200])<1e-7);
  assert.ok(Math.abs(z.data[Math.round(z.first*rate)*2-200]-room[2*(offset+size)-200])<1e-7);
}
for(const args of [[[room],0,9000,.8],[[room,mix],-1,9000,.8],[[room,mix],0,9000,0],
                    [[room,mix],0,9000,.5],[[room,mix],start,count+1,1],
                    [[room,mix],0,400,1],[[room,mix],start+20,count,1]])
  assert.throws(()=>render(...args));
mix[10000]=NaN;
assert.throws(()=>render([room,mix],start,count,.65));
console.log('PASS',runs,'tone checks, largest zero-crossing error',worst.toFixed(3),'Hz,',
  'five stereo cut, mute and repeat controls and invalid inputs. Longest render',
  Math.max(...times).toFixed(1),'ms.');
