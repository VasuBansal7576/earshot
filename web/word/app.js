/* A single recording with no network access. The shared kernel player handles the lower graph. */
(async()=>{
  const {info:d,words}=JSON.parse($('info').textContent);
  const unpack=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
  const file=(id,data,type)=>{$(id).href=URL.createObjectURL(new Blob([data],{type}))};
  try{
    const packed=unpack($('capture').textContent);
    $('capture').remove();
    const stream=new Blob([packed]).stream().pipeThrough(new DecompressionStream('gzip'));
    const {trace:r,wav,rows,kernel}=await new Response(stream).json();
    const bytes=unpack(wav);
    const hex=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
      c=>c.toString(16).padStart(2,'0')).join('');
    if(hex!==d.waveform||r.received!==1400||rows.length!==1400||r.pids.join()!==d.pids.join())
      throw Error('Different samples or trace.');
    const v=new DataView(bytes.buffer);
    let samples;
    for(let at=12;at+8<=v.byteLength;){
      const n=v.getUint32(at+4,true);
      if(v.getUint32(at,true)===0x61746164&&n===1400*192*4){
        samples=new Float32Array(bytes.buffer.slice(at+8,at+8+n));
        break;
      }
      at+=8+n+n%2;
    }
    if(!samples||!samples.every(Number.isFinite))throw Error('Bad PCM.');
    trace=r;
    track=r.blocks.filter(x=>!x[4]);
    if(!track.every((row,i)=>row[1]===track[0][1]+i))throw Error('Incomplete connection.');
    player.set([samples]);
    draw();
    $('run').disabled=false;
    $('sound-status').textContent='QNX output · '+(track.length*.006).toFixed(3)+' s';
    const actual=words[d.observed_index]?.[0];
    const landed=d.matched?'The request landed inside the chosen word.':
      'It landed '+(actual?'near “'+actual+'”':'between words')+', outside the word we chose.';
    $('position').textContent=landed+' '+Math.abs(d.error_ms).toFixed(1)+' ms '+
      (d.error_ms<0?'before':'after')+' its estimated midpoint. Tap any word to listen there.';
    $('caption').textContent='Worker '+d.pids[0]+' exited. '+(d.lanes.SMALL||0)+' backup blocks and '+
      (d.lanes.RAW||0)+' direct blocks covered the break. The first main result after fallback arrived '+
      d.restored_ms.toFixed(1)+' ms after the request. The replacement was '+d.pids[1]+'.';
    $('clock').textContent='The kernel recorded the main thread death '+d.death_us.toFixed(1)+
      ' µs after the request timestamp. Clock offset changed by '+Math.abs(r.drift_ns).toFixed(1)+' ns over the trace.';
    $('timing').textContent='The longest interval between guest outputs was '+d.longest_tick_ms.toFixed(3)+
      ' ms including '+d.held+' held ticks in the run. Between distinct source completions the longest interval was '+
      d.longest_ms.toFixed(3)+' ms. All times are for this capture.';
    $('digest').textContent='Returned WAV · SHA-256 '+hex;
    for(const [n,caption] of [['1,400','source blocks returned'],[d.fallback_ms+' ms','sound on fallback'],
      [d.zero,'entirely silent blocks'],[d.late_ticks,'output intervals over 12 ms']]){
      const card=document.createElement('div'),big=document.createElement('b');
      big.textContent=n;card.append(big,caption);$('totals').append(card);
    }
    const fields=Object.keys(rows[0]);
    file('rows',[fields.join(','),...rows.map(row=>fields.map(k=>row[k]).join(','))].join('\n')+'\n','text/csv');
    file('wav',bytes,'audio/wav');
    file('kev',JSON.stringify(kernel),'application/json');

    let end=Infinity;
    const buttons=words.map(([w,start],i)=>{
      const button=document.createElement('button');
      button.textContent=w;
      if(i===d.expected_index){button.className='selected';button.setAttribute('aria-label',w+' · Chosen word')}
      button.onclick=()=>playFrom(Math.max(0,start-.09));
      $('line').append(button);
      return button;
    });
    const sentence=new EarshotPlayer((t,playing)=>{
      if(playing&&t>=end){end=Infinity;sentence.pause();sentence.seek(0);return}
      $('sentence').textContent=playing?'Pause':t>.01?'Resume':'Play sentence';
      const block=Math.max(0,Math.min(1399,Math.floor(t*16000/96+1e-9)));
      $('stepper').value=block;
      const lane=rows[block].lane;
      $('source').textContent=t.toFixed(2)+' s · Block '+block+' · '+units[lane];
      for(let i=0;i<buttons.length;i++)
        buttons[i].classList.toggle('speaking',playing&&t>=words[i][1]&&t<words[i][2]);
    },.28);
    sentence.set([samples]);
    sentence.addEventListener('play',()=>player.pause());
    player.addEventListener('play',()=>sentence.pause());
    async function playFrom(at,until=Infinity){
      player.pause();
      sentence.pause();
      end=until;
      sentence.seek(at,1);
      try{await sentence.play()}catch{$('source').textContent='Playback unavailable'}
    }
    $('sentence').onclick=()=>sentence.playing?sentence.pause():playFrom(sentence.time());
    $('solo').onclick=()=>playFrom(Math.max(0,d.requested_s-.7),d.requested_s+1.05);
    $('stepper').oninput=()=>{
      // pause() redraws the scrubber at the old playback position.
      const block=$('stepper').valueAsNumber;
      player.pause();
      sentence.pause();
      sentence.seek(block*96/16000);
    };
    for(const id of ['sentence','solo','stepper'])$(id).disabled=false;
  }catch(e){
    $('position').textContent='Cannot verify this recording. Open an intact copy in a recent browser with local decompression and SHA-256 support.';
    $('range').textContent='Unverified recording';
    $('sound-status').textContent='Playback unavailable';
    console.error(e.message);
  }
})();
