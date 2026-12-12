'use strict';
(() => {
  if (document.body.dataset.local !== '1') return;
  const $ = id => document.getElementById(id);
  const $$ = selector => [...document.querySelectorAll(selector)];
  const arm = document.body.dataset.arm === '1';
  const engine = arm ? 'neon-speech' : 'onnxruntime';
  const {rate, frames, samples, decode, wav, History} = window.EarshotAudio;
  const set = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value };
  const number = n => n.toLocaleString('en-US');
  const msg = text => set('hint', text);
  const addr = path => 'ws://' + location.host + path;
  const names = ['Alarm clock','Baby cry','Birds','Car horn','Cat','Rooster','Typing','Crickets','Dog','Door knock','Breaking glass','Gunshot','Hammer','Music','Ocean','Singing','Siren','Speech','Thunderstorm','Toilet flush'];
  const lanes = {BIG:'Main AI', SMALL:'Backup AI', RAW:'Original stereo'};
  const db = n => n <= -60 ? 'Muted' : (n > 0 ? '+' : '') + n + ' dB';
  const formatLevel = n => n > 0 ? (20*Math.log10(n)).toFixed(1) + ' dBFS' : '—';
  const sim = source => !['recording', 'microphone'].includes(source);
  const clock = sec => {
    const tenths = Math.round(sec*10);
    return String(Math.floor(tenths/600)).padStart(2,'0') + ':' + (tenths%600/10).toFixed(1).padStart(4,'0');
  };
  let control, reconnect, last, session, trial, pageActive = true;
  let muted = false, replayURLs = [], savedURLs = [], savedSamples = [], replayChoice = 1;
  const repeat = EarshotRepeat({
    tracks:()=>savedSamples, second:'Earshot',
    pause:()=>$('replay').pause(), position:()=>$('replay').currentTime,
    level:()=>$('replay').muted?0:Math.min(gain(),$('replay').volume)
  });
  $('replay').addEventListener('play',()=>repeat.stop());
  $('replay').addEventListener('volumechange',repeat.gain);
  const supported = () => !$('forward').checked &&
    ['talk_with_friend','cafe','kitchen','park','street','home_alone'].includes($('source').value);
  let inspection;
  const rows = [];
  $('app').hidden = false;
  $('offline').hidden = true;
  set('connection', 'Checking QNX');
  let trialEnded = false;
  if (arm) {
    set('room-type','Private Arm trial');
    $('arm-session').hidden = false;
    $$('[data-development]').forEach(group => group.remove());
    $('offline-note').textContent = 'Waiting for the temporary QNX guest. Keep the trial running on your Mac.';
    $('end-trial').onclick = async () => {
      $('end-trial').disabled = true;
      trialEnded = true;
      pageActive = false;
      clearTimeout(reconnect);
      stop();
      erase();
      control?.close();
      $('app').hidden = true;
      set('arm-state','Closing the temporary QNX guest…');
      try {
        const response = await fetch('/end-trial',{method:'POST', headers:{'X-Earshot-End':'1'}, signal:AbortSignal.timeout(5000)});
        if (!response.ok) throw Error();
        set('arm-state','Trial ended. You can close this tab. Your regular QNX guest is unchanged.');
        $('end-trial').hidden = true;
        set('connection','Ended');
      } catch {
        set('arm-state','Playback stopped. If the trial is still running, press Control-C in its terminal.');
        set('connection','Stopped');
      }
    };
  }

  function send(payload) {
    if (control?.readyState === WebSocket.OPEN) control.send(JSON.stringify(payload));
  }

  const carry=EarshotCarry({names,db,send,refresh:changeState,canSend:()=>control?.readyState===WebSocket.OPEN});

  function trackList() {
    for (const i of [17, 2, 13, 1, 3, 9, 16, ...names.map((_,i)=>i).filter(i=>![17,2,13,1,3,9,16].includes(i))]) {
      const row = document.createElement('div');
      row.className = 'track';
      row.innerHTML = '<label for="track'+i+'">'+names[i]+'</label><output for="track'+i+'">—</output>' +
        '<div class="level" aria-hidden="true"><i></i></div>' +
        '<input id="track'+i+'" type="range" min="-60" max="12" step="1" value="0">';
      $('bank').append(row);
      const input = row.querySelector('input'), output = row.querySelector('output');
      bind(input, output, value => send({t:'tracks', value:i+' '+value}));
      rows[i] = {input, output, meter:row.querySelector('.level i')};
    }
  }

  function drawFader(input, output, value) {
    if (performance.now() < (input.holdUntil || 0)) return;
    if (input.value !== String(value)) input.value = value;
    input.style.setProperty('--fill', (value+60)*100/72+'%');
    const text = db(value);
    if (output.textContent !== text) {
      output.textContent = text;
      input.setAttribute('aria-valuetext',text);
    }
  }
  function bind(input, output, submit) {
    input.oninput = () => {
      input.holdUntil = performance.now() + 250;
      output.textContent = db(+input.value);
      input.style.setProperty('--fill', (+input.value+60)*100/72+'%');
      input.setAttribute('aria-valuetext', output.textContent);
      if (!input.frame) input.frame = requestAnimationFrame(() => {
        input.frame = 0;
        submit(+input.value);
      });
    };
  }

  function changeState() {
    const mic = $('source').value === 'microphone';
    const file = $('source').value === 'recording';
    const ready = !!last && !!last.ai_ready_pid && !!last.small_ready_pid;
    const reading=!!inspection?.pending;
    const transferring=carry.update(last,!!session||reading||!ready,
      $('source').value==='readers'||$('forward').checked);
    $('start').disabled = reading || transferring || (!session && (!ready || !!last?.streaming || mic && !$('headphones').checked || file && !$('file').files.length));
    $('inspect-options').hidden=!supported();
    $('inspect').disabled=!(session?.inspect && session.history?.count>=80) || !!trial;
    $('source').disabled = !!session;
    for (const key of ['file','headphones','remember','adaptive','forward']) $(key).disabled = !!session;
    $('combined').disabled = !!session || !$('forward').checked;
    const canBuffer=!mic && $('adaptive').checked;
    if(!canBuffer) $('reserve').checked=false;
    $('reserve-control').hidden=!canBuffer;
    $('reserve').disabled=!!session || !canBuffer;
    $('reserve-options').hidden=!$('reserve').checked;
    $('reserve-ms').disabled=!!session||!$('reserve').checked;
    set('reserve-note','Playback and mix changes trail the meters by about '+$('reserve-ms').value+
      ' ms. Last phrase saves the latest guest return.');
    $('start').classList.toggle('running', !!session);
    set('start-label', session ? (session.count ? 'Stop' : 'Cancel') : mic ? 'Start microphone' : 'Start listening');
    $('trials').disabled = !session?.count || !sim(session.source) || !!trial || !ready;
    $('mixer').disabled = $('reset').disabled = !last || transferring;
    $('rewind').disabled = !(session?.history?.count >= 80);
    $('offline-note').hidden = !!last;
    let label = !last ? 'Offline' : session?.count ? 'QNX live' : last.streaming ? 'Guest busy' : ready ? 'QNX ready' : 'Starting AI';
    if (session?.source === 'microphone' && session.stream) label = 'Microphone on';
    set('connection', label);
    $('connection').className = 'tag' + (last ? ' ready' : '') + (label === 'Microphone on' ? ' caution' : '');
  }

  function stats(state) {
    if (state.engine !== engine || state.pipeline !== 'core_real' ||
        state.safety_engine !== 'core_real' || !state.high_res_timer) {
      last=null;
      stop('The guest build changed. Playback stopped.');
      changeState();
      set('connection','Check build');
      $('offline-note').hidden = false;
      return;
    }
    last = state;
    $$('.presets button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.preset === state.preset)));
    drawFader($('speech'), $('speech-db'), state.g_voice_db);
    drawFader($('rest'), $('rest-db'), state.g_rest_db);
    const profile = $('fit');
    let option = [...profile.options].find(o=>o.value === state.profile);
    if (!option && state.profile.startsWith('ref_')) {
      option = new Option('Reference · ' + state.profile.slice(4), state.profile);
      profile.add(option);
    }
    if (option) {
      option.hidden = false;
      profile.value = state.profile;
    }
    const locked = $('source').value === 'readers'||$('forward').checked;
    document.querySelector('[data-preset="nature"]').disabled=locked;
    $('multi').checked = !!state.tracks;
    $('multi').disabled = locked;
    $('tracks').hidden = $('show-tracks').hidden = !state.tracks || locked;
    set('channel-caption', locked ? 'This mode uses the speech and background controls. Individual sounds are unavailable.' :
      state.tracks ? 'Background resets every non-speech gain. Speech stays independent. Estimates may overlap.' :
      'Turn this on to adjust 20 estimated sound types. The speech model runs separately.');
    if (state.tracks && !locked) {
      rows.forEach(({input, output, meter}, i) => {
        drawFader(input, output, state.gains[i]);
        const available = !!(state.meter_mask & (1 << i));
        meter.parentNode.dataset.missing = String(!available);
        const level = available ? Math.min(1, Math.max(0, (state.meter[i]+65)/58)) : 0;
        meter.style.transform = 'scaleX(' + level.toFixed(3) + ')';
      });
    }
    if (session?.count) {
      const s = session;
      const missing = state.safety_missing > s.missing;
      const warning = missing ? 'Alarm monitor missed a decision. QNX restored the room.' :
        state.safety ? 'Warning pattern detected · stereo room open' : '';
      $('warning').hidden = !warning;
      if (warning) set('warning',warning);
      s.missing = state.safety_missing;
      const focus=session?.combined?'Speech in front':session?.forward?'Face forward':'Voice focus';
      set('lane', warning ? 'Stereo override' : state.focused ? focus : lanes[state.src] || 'Waiting');
      $('lane').dataset.lane = state.src;
      set('gaps', number(state.intervals_over_12ms - s.before.intervals_over_12ms));
      set('restarts', number(state.restarts - s.before.restarts));
      if (trial) reportTrial(state);
    }
    changeState();
  }

  function reportTrial(state) {
    const t = trial;
    if (state.action_serial < t.next) return;
    if (state.action_serial !== t.next || state.action_pid !== t.pid || state.action_rc !== 0 ||
        state.action !== (t.kill ? 1 : 2)) {
      set('event','Another action ran or the guest declined. Check the phone controls.');
      trial = null;
      return;
    }
    if (t.kill && state.ai_ready_pid > 1 && state.ai_pid !== t.pid && state.ai_ready_pid === state.ai_pid) {
      set('event','Confirmed restart · Worker ' + t.pid + ' → ' + state.ai_pid + '. ' +
        (state.src === 'BIG' ? 'Main model in use.' : 'Waiting for the main model to be selected.'));
      trial = null;
    } else if (!t.kill && state.resume_rc === 0 && state.ai_pid === t.pid && state.resume_ns > state.action_ns && !state.stopped_pid) {
      set('event','Worker ' + t.pid + ' resumed after ' + ((state.resume_ns-state.action_ns)/1e9).toFixed(3) + ' s.');
      trial = null;
    } else set('event',t.kill ? 'QNX is bringing up a new worker…' : 'Main worker paused · ' + (lanes[state.src]||'Waiting'));
  }

  function connect() {
    if (!pageActive) return;
    clearTimeout(reconnect);
    const socket = control = new WebSocket(addr('/control'));
    socket.onmessage = e => {
      if (control !== socket || trialEnded) return;
      const data = JSON.parse(e.data);
      if (data.t === 'stats') stats(data);
      else if (data.msg?.startsWith('Rejected')) {
        carry.reject();
        msg('The guest declined that setting.');
      }
    };
    socket.onclose = () => {
      if (control !== socket || trialEnded) return;
      last = null;
      if (session) stop('The control connection closed. Playback stopped.');
      changeState();
      if (pageActive) reconnect = setTimeout(connect, 2500);
    };
  }

  trackList();
  // These five-pair estimates belong to the live phone bank. Studio uses other models.
  let effects;
  $('show-effect').onchange=async()=>{
    const show=$('show-effect');
    if(show.checked&&!effects){
      show.disabled=true;
      try{
        const response=await fetch('../docs/evidence/field/faders.json');
        if(!response.ok)throw Error('Missing measurements');
        const {observed:{classes}}=await response.json();
        const expected='alarm_clock baby_cry birds_chirping car_horn cat cock_a_doodle_doo computer_typing cricket dog door_knock glass_breaking gunshot hammer music ocean singing siren speech thunderstorm toilet_flush'.split(' ');
        if(classes.length!==names.length||!classes.every((r,i)=>r.label===expected[i]&&r.pairs===5&&
           [-6,6].every(k=>Number.isFinite(r[k]?.median_db))))throw Error('Mismatched bank');
        const delta=x=>Math.abs(x)<.05?'0.0':(x<0?'−':'+')+Math.abs(x).toFixed(1);
        effects=classes.map((r,i)=>{
          const hint=document.createElement('small');
          hint.id='effect-'+i;
          hint.textContent='−6 → '+delta(r[-6].median_db)+' dB   /   +6 → '+delta(r[6].median_db)+' dB';
          rows[i].input.parentElement.append(hint);
          return hint;
        });
        set('effect-status','');
      }catch{
        show.checked=false;
        set('effect-status','The measurements did not load. Try again or use the controls without them.');
      }finally{show.disabled=false}
    }
    $('effect-explainer').hidden=!show.checked;
    effects?.forEach((hint,i)=>{
      hint.hidden=!show.checked;
      if(show.checked)rows[i].input.setAttribute('aria-describedby',hint.id);
      else rows[i].input.removeAttribute('aria-describedby');
    });
  };
  bind($('speech'), $('speech-db'), value => send({t:'set', g_voice_db:value}));
  bind($('rest'), $('rest-db'), value => send({t:'set', g_rest_db:value}));
  $('fit').onchange = () => send({t:'fit',profile:$('fit').value});
  $('multi').onchange = () => send({t:'tracks',value:$('multi').checked?'on':'off'});
  for (const btn of $$('[data-preset]')) btn.onclick = () => send({t:'preset', name:btn.dataset.preset});
  $('reset').onclick = () => {
    send({t:'tracks',value:'off'});
    send({t:'fit',profile:'normal'});
    send({t:'preset',name:'cafe'});
  };
  for (const btn of $$('[data-test]')) btn.onclick = () => {
    if (!session?.count || !sim(session.source) || trial || !last.ai_ready_pid) return;
    const t = trial = {next:last.action_serial+1, pid:last.ai_pid, kill:btn.dataset.test === 'kill_ai'};
    send({t:'chaos',action:btn.dataset.test});
    set('event','Waiting for the guest…');
    clearTimeout(session.actionTimeout);
    session.actionTimeout = setTimeout(()=>{
      if (trial === t) { trial = null; set('event','No confirmed result. Check QNX.'); changeState() }
    }, 8000);
    changeState();
  };

  const bars = [new Float32Array(144),new Float32Array(144)];
  const scenePeaks = window.scenePreviews || {};
  function preview(){
    if(session) return;
    const src = $('source').value, data = scenePeaks[src];
    bars.forEach(b=>b.fill(0));
    if (data) {
      bars[0].set(data.map(x=>x/1000));
      set('in-level',src === 'readers'||src.startsWith('front_') ? '6 s preview' : src.startsWith('meeting_') ? '12 s preview' : '30 s preview');
    } else set('in-level','—');
    set('out-level','—');
    set('clock','00:00.0');
    drawScope(0);drawScope(1);
  }
  function drawScope(i) {
    const canvas = $(i ? 'after' : 'before'), g = canvas.getContext('2d');
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h }
    g.clearRect(0,0,w,h);
    const points = bars[i], dx = w / points.length;
    g.fillStyle = i ? '#baffde' : '#a1beca';
    for (let j=0; j<points.length; j++) {
      const magnitude = points[j];
      const size = Math.max(dpr, h*Math.pow(Math.min(1, magnitude/.50),.6));
      g.fillRect(j*dx,(h-size)*.5,dx*.62,size);
    }
  }

  function display(s) {
    if (s !== session || !s.count) return;
    if (!s.lastDraw || performance.now() - s.lastDraw >= 48) {
      s.lastDraw = performance.now();
      set('count', number(s.count));
      set('clock',clock(s.count*frames/rate));
      set('rtt',s.delay.toFixed(1)+' ms');
      set('queue',s.queued===undefined?'—':(s.queued/32).toFixed(1)+' ms');
      set('startup',s.startup==null?'Buffering':(s.startup/16).toFixed(1)+' ms');
      set('discarded',s.discarded===undefined?'—':number(s.discarded));
      set('pause-ms',s.gap===undefined?'—':(s.gap/16).toFixed(1)+' ms');
      set('peak',formatLevel(s.peak));
      set('shorts', number(s.under) + (s.over ? ' · ' + s.over + ' overruns' : ''));
      for (let i = 0; i < 2; i++) {
        set(i?'out-level':'in-level', formatLevel(s.level[i]));
        s.level[i]=0;
        drawScope(i);
      }
    }
    s.frame = requestAnimationFrame(()=>display(s));
  }

  function monitor(original) {
    if (!session?.ab || !session.count) return;
    session.ab.original = original;
    $('ab-qnx').setAttribute('aria-pressed',String(!original));
    $('ab-room').setAttribute('aria-pressed',String(original));
    set('ab-note',original ?
      'Original at half amplitude. QNX keeps processing. Meters and saved tracks stay unchanged.' :
      'QNX return. Switch to the original at the same word. Changes follow the playback buffer.');
  }
  $('ab-qnx').onclick=()=>monitor(false);
  $('ab-room').onclick=()=>monitor(true);

  function received(s, buffer) {
    if (buffer.byteLength !== 8 + 2*samples*4 ||
        new DataView(buffer).getUint32(0,true) !== s.count) {
      stop('Stopped because a block was missing or out of order.');
      return;
    }
    const room = new Float32Array(buffer, 8, samples);
    const output = new Float32Array(buffer, 8+samples*4, samples);
    s.delay = new DataView(buffer).getFloat32(4,true);
    s.history?.add(room,output);
    for (let i=0; i<samples; i++){
      s.level[0] = Math.max(s.level[0], Math.abs(room[i]));
      s.level[1] = Math.max(s.level[1], Math.abs(output[i]));
    }
    s.peak = Math.max(s.peak,s.level[1]);
    // Modify only the listening copy, after saving both tracks and meters.
    s.ab?.render(room,output);
    s.node.port.postMessage(output,[buffer]);
    if (++s.count % 4 === 0) {
      bars.forEach((b,i)=>{ b.copyWithin(0,1); b[b.length-1] = s.level[i] });
    }
    if (s.count === 1) {
      if (s.ab) { monitor(false); $('ab').hidden = false }
      clearTimeout(s.timeout);
      display(s);
      changeState();
      msg(s.source === 'microphone' ? 'Microphone active. Switch tabs or press Stop to end.' :
          s.combined ? 'QNX mixed speech in front with the original room. Use Last phrase to compare.' :
          s.forward ? 'QNX is mixing the forward estimate. Try the background slider, or use Last phrase to compare.' :
          s.source === 'readers' ? 'Switch readers without restarting the sentence. Estimates can be wrong.' :
          'Listening to the QNX return. Last phrase stops the session and lets you compare the last 8 seconds.');
    }
  }

  function stop(reason, save=false) {
    const s = session;
    if (!s) return;
    session = trial = null;
    clearTimeout(s.timeout);
    clearTimeout(s.limit);
    clearTimeout(s.actionTimeout);
    cancelAnimationFrame(s.frame);
    s.stream?.getTracks().forEach(t=>t.stop());
    s.socket?.close();
    s.node?.port.postMessage('close');
    s.node?.disconnect();
    s.input?.disconnect();
    s.ctx?.close().catch(()=>{});
    if (save && s.history?.count >= 80) showPhrase(s.history.read());
    s.history?.clear();
    s.ab?.clear();
    $('ab').hidden = true;
    set('ab-note','');
    if (s.source === 'microphone') {
      $('headphones').checked = false;
      $('remember').checked = false;
      bars.forEach(b=>b.fill(0));
      drawScope(0); drawScope(1);
    }
    set('lane', 'Standby');
    $('lane').dataset.lane = '';
    $('warning').hidden = true;
    if (s.source === 'microphone') {
      set('in-level', '—'); set('out-level', '—');
    }
    if ($('event').textContent.includes('paused') || $('event').textContent.includes('Waiting')) {
      set('event','Session stopped. Check the phone controls for worker state.');
    }
    msg(reason || 'Stopped. The session audio has been cleared.');
    changeState();
  }

  async function start() {
    if (session || !last || $('start').disabled) return;
    const source = $('source').value;
    const mic = source === 'microphone';
    if (mic && (!$('headphones').checked || document.hidden)) return;
    erase();
    const s = session = {
      source, forward:$('forward').checked, before:last, missing:last.safety_missing, count:0, delay:0, peak:0,
      combined:$('forward').checked && $('combined').checked,
      level:[0,0], under:0, over:0,
      ab:mic ? null : new EarshotAB(),
      history:(!mic || $('remember').checked) ? new History() : null
    };
    set('event', sim(source) ? 'Choose a trial while the scene is running.' : 'Trials are disabled for personal audio.');
    bars.forEach(b=>b.fill(0));
    for (const key of ['count', 'shorts', 'restarts', 'gaps']) set(key, '0');
    set('clock','00:00.0');
    for (const key of ['peak','rtt','queue','startup','pause-ms','discarded']) set(key,'—');
    changeState();
    msg(mic ? 'Waiting for microphone permission…' : s.combined ? 'Finding speech in front on QNX. Longer recordings take more time…' : s.forward ? 'Preparing Face forward on QNX…' : 'Opening the local audio connection…');
    try {
      s.ctx = new AudioContext({sampleRate:rate, latencyHint:'interactive'});
      const started = s.ctx.resume();
      if (!s.ctx.audioWorklet || s.ctx.sampleRate !== rate) throw Error('Use a browser that supports 16 kHz Web Audio on localhost.');
      const module = s.ctx.audioWorklet.addModule('listen/pcm-worklet.js');
      let file = null;
      await Promise.all([started,module]);
      if (session !== s) return;
      if (mic) {
        if (!navigator.mediaDevices?.getUserMedia) throw Error('Microphone unavailable. Open the local app or try a recording.');
        s.timeout = setTimeout(()=>{
          if (session === s) stop('No microphone response. Check browser permissions or try a recording.');
        },30000);
        const media = await navigator.mediaDevices.getUserMedia({audio:{
          channelCount:{ideal:2}, sampleRate:{ideal:rate},
          echoCancellation:false, noiseSuppression:false, autoGainControl:false
        }});
        clearTimeout(s.timeout);
        if (session !== s || document.hidden) {
          media.getTracks().forEach(t=>t.stop());
          if (session === s) stop('Microphone stopped because this tab was hidden.');
          return;
        }
        s.stream = media;
        changeState();
        msg('Microphone on. Waiting for the QNX return…');
        s.input = s.ctx.createMediaStreamSource(media);
        media.getTracks().forEach(t=>{ t.onended = () => {
          if (session === s) stop('The microphone disconnected.');
        }});
        s.limit = setTimeout(()=>{ if (session===s) stop('Microphone stopped after five minutes.') }, 300000);
      } else if (source === 'recording') {
        file = await decode($('file').files[0],30);
        if (session !== s) return;
      }
      s.node = new AudioWorkletNode(s.ctx,'earshot-monitor',{
        numberOfInputs:mic?1:0, numberOfOutputs:1, outputChannelCount:[2],
        processorOptions:{mic,adaptive:$('adaptive').checked,reserve:!mic && $('reserve').checked,
          reserveMs:Number($('reserve-ms').value)}
      });
      s.node.onprocessorerror = ()=>{ if(session === s) stop('The audio device stopped. Try restarting your browser.') };
      s.gain = s.ctx.createGain();
      s.gain.gain.value = gain();
      s.node.connect(s.gain).connect(s.ctx.destination);
      const direction = s.combined?'&forward=speech':s.forward?'&forward=1':'';
      const ws = s.socket = new WebSocket(addr('/listen?source='+encodeURIComponent(source)+direction+(supported()?'&take=1':'')));
      ws.binaryType = 'arraybuffer';
      s.timeout = setTimeout(()=>{ if(session === s) stop('No audio returned. Confirm that the QNX guest is ready.') },s.combined?100000:s.forward?30000:10000);
      s.node.port.onmessage = ({data}) => {
        if (session !== s) return;
        if (data instanceof Float32Array) {
          if (ws.readyState !== WebSocket.OPEN) return;
          if (ws.bufferedAmount > 768*32) { stop('The microphone fell behind. Start again.'); return }
          ws.send(data);
        } else {
          s.under=data.under; s.over=data.over; s.queued=data.queued; s.gap=data.gapFrames;
          s.startup=data.startup; s.discarded=data.discarded;
        }
      };
      ws.onopen = () => {
        if (session !== s) { ws.close(); return }
        if (file) { ws.send(file); file = null }
        if (source === 'readers') ws.send(document.querySelector('[data-speaker][aria-pressed="true"]').dataset.speaker);
        changeState();
      };
      ws.onmessage = ({data}) => {
        if (session !== s) return;
        if (typeof data === 'string') {
          const meta = JSON.parse(data);
          if (meta.error || meta.rate !== rate || meta.frames !== frames || meta.source !== source ||
              Boolean(meta.forward)!==s.forward || Boolean(meta.combined)!==s.combined) {
            stop(meta.error || 'The guest reported a different stream.');
          } else if (mic) s.input.connect(s.node);
          else if (supported()) {
            s.inspect=meta.can_inspect===true;
            if(!s.inspect)set('inspect-state','Inspecting a take needs the local guest key and decision log.');
          }
        } else received(s,data);
      };
      ws.onclose = () => { if (session === s) stop('Audio link closed. Check the guest and make sure no other stream is running.') };
      s.ctx.onstatechange = () => {
        if (session === s && s.ctx.state !== 'running') stop('Playback was interrupted. Press Start when your device is ready.');
      };
    } catch(e) {
      if (session === s) stop(e.name==='NotAllowedError' ?
        'No microphone permission. Pick a scene or a file instead.' :
        e.name==='NotFoundError' ? 'No microphone detected. Try a recording.' :
        e.name==='NotReadableError' ? 'Cannot open the microphone. Check the device and operating system permissions.' : e.message);
    }
  }

  function gain() { return muted ? 0 : +$('volume').value/100 }
  function volume() {
    const g = gain();
    if (session?.gain) session.gain.gain.setTargetAtTime(g,session.ctx.currentTime,.008);
    $('replay').volume = g;
    $('replay').muted = muted;
    repeat.gain();
    inspection?.view?.gain(g);
    set('volume-label',Math.round(g*100)+'%');
    $('mute').setAttribute('aria-pressed',String(muted));
    $('mute').setAttribute('aria-label',muted?'Unmute playback':'Mute playback');
  }

  function erase() {
    repeat.clear();
    discardTake();
    const audio = $('replay');
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    $('receipt').hidden = true;
    $('save-in').removeAttribute('href');
    $('save-out').removeAttribute('href');
    for (const url of [...replayURLs,...savedURLs]) URL.revokeObjectURL(url);
    savedSamples.forEach(x=>x.fill(0));
    replayURLs = []; savedURLs = []; savedSamples = [];
  }
  function playPhrase(i, play) {
    repeat.stop();
    const audio = $('replay');
    const time = audio.ended || replayChoice === i ? 0 : audio.currentTime;
    replayChoice = i;
    audio.src = replayURLs[i];
    audio.currentTime = time;
    volume();
    [$('listen-in'),$('listen-out')].forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
    if (play) audio.play().catch(e=>{ if(e.name !== 'AbortError') msg('Press play in the recording to continue.') });
  }
  function showPhrase(buffers) {
    erase();
    savedSamples = buffers;
    replayURLs = buffers.map(x=>wav(x));
    savedURLs = buffers.map(x=>wav(x,true));
    $('save-in').href = savedURLs[0];
    $('save-out').href = savedURLs[1];
    $('receipt').hidden = false;
    repeat.set();
    set('receipt-title','Last '+(buffers[0].length/(2*rate)).toFixed(1)+' seconds');
    set('memory-hint','These files stay in this tab until erased or replaced. Downloads keep the original float samples. Playback levels differ.');
    playPhrase(1,true);
    $('replay').focus({preventScroll:true});
  }

  function sourceChanged() {
    if(!inspection)set('inspect-state','');
    const value = $('source').value;
    $('mic-hint').hidden = value !== 'microphone';
    $('file-hint').hidden = value !== 'recording';
    $('speakers').hidden = value !== 'readers';
    $('direction').hidden = arm||value==='readers'||value==='microphone'||value.startsWith('meeting_');
    $('forward').checked = value.startsWith('front_');
    $('combined').checked = false;
    $('direction-note').hidden = !$('forward').checked;
    $('headphones').checked = false;
    $('remember').checked = false;
    if (value !== 'recording') $('file').value = '';
    preview();
    msg(value === 'microphone' ? 'Leave your headphones on. Playback is delayed and can echo.' :
        value === 'readers' ? 'Choose Focus to hear the selected reader more clearly.' :
        value === 'front_side' ? 'The person you want to hear is to the side. Compare what happens with Face forward off.' :
        value.startsWith('front_') ? 'A six-second stereo scene from the directional study. Compare Face forward on and off.' :
        value.startsWith('meeting_') ? 'AMI meeting ES2002a. Two table microphones, recorded together. No synthetic noise.' :
        'Start low. Headphones help. No microphone is used for scenes or files.');
    changeState();
  }
  $('start').onclick = () => session ? stop() : start();
  $('adaptive').onchange=changeState;
  $('reserve').onchange=changeState;
  $('reserve-ms').onchange=changeState;
  $('rewind').onclick = () => stop('Stopped for replay. Press Start to open a new session.', true);
  function discardTake(){
    const old=inspection;
    inspection=null;
    if(old){
      clearTimeout(old.timeout);
      old.socket?.close();
      old.view?.clear();
      old.buffers.forEach(b=>b.fill(0));
    }
    $('take').replaceChildren();
    $('take-wrap').hidden=true;
    set('inspect-state','');
  }
  $('take-erase').onclick=()=>{
    discardTake();
    set('inspect-state','Take erased. Saved files are unchanged.');
    changeState();
    $('start').focus();
  };
  $('inspect').onclick=()=>{
    const s=session;
    if(!supported()||!s?.inspect||s.history?.count<80||trial||s.socket?.readyState!==WebSocket.OPEN)return;
    const ws=s.socket, count=s.count;
    const item=inspection={buffers:s.history.read(),socket:ws,pending:true};
    // Detach this socket before stop(). It can return only the ending
    // decision log. No incoming audio can reach a stopped processor.
    s.socket=null;
    stop('Stopped to inspect the last part of this recording.');
    $('take-wrap').hidden=false;
    set('inspect-state','Checking the QNX log against the recording…');
    function action(result){
      if(inspection!==item||!item.pending)return;
      clearTimeout(item.timeout);
      item.pending=false;
      ws.close();item.socket=null;
      try{
        if(result.scene!==s.source||result.engine!==engine||result.first+result.blocks!==count)
          throw Error('Guest did not return this take');
        item.view=window.EarshotTake.display($('take'),result,item.buffers,gain());
        set('inspect-state','The replay is ready below. Inspect the log or save the take before starting over.');
        $('take-wrap').scrollIntoView({block:'start'});
        $('take').querySelector('h2').focus({preventScroll:true});
      }catch{
        discardTake();
        set('inspect-state','Could not verify the entire take. Check the guest log and try a new recording.');
      }
      changeState();
    }
    ws.onmessage=({data})=>{
      if(typeof data!=='string')return;
      try{action(JSON.parse(data).take)}catch{action()}
    };
    ws.onclose=ws.onerror=()=>action();
    item.timeout=setTimeout(()=>action(),11000);
    try{ws.send('inspect '+count)}catch{action()}
  };
  $('source').onchange = sourceChanged;
  $('forward').onchange = () => {
    $('direction-note').hidden = !$('forward').checked;
    if(!$('forward').checked) $('combined').checked=false;
    changeState();
    if(last)stats(last);
  };
  $('file').onchange = $('headphones').onchange = changeState;
  $('volume').oninput = () => { muted = false; volume() };
  $('mute').onclick = () => { muted = !muted; volume() };
  $('listen-in').onclick = () => playPhrase(0,true);
  $('listen-out').onclick = () => playPhrase(1,true);
  $('forget').onclick = () => { erase(); msg('The replay has been cleared. Saved downloads are unchanged.') };
  for(const b of $$('[data-speaker]')) b.onclick = () => {
    $$('[data-speaker]').forEach(el=>el.setAttribute('aria-pressed',String(el===b)));
    if (session?.source === 'readers' && session.socket?.readyState === WebSocket.OPEN) session.socket.send(b.dataset.speaker);
  };

  $('measure').onclick = async() => {
    $('measure').disabled = true;
    try {
      set('delay-result','Looking for matching markers…');
      const values = [];
      for (const id of ['speaker-file','bud-file']) {
        const body = await decode($(id).files[0],40,false,3);
        const response = await fetch('/delay',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body});
        if (!response.ok) throw Error('Could not verify at least three stable marker pairs in each recording.');
        values.push(await response.json());
      }
      const [a,b] = values;
      const delta = b.median_ms - a.median_ms;
      set('delay-result','Median speaker loop ' + a.median_ms.toFixed(1) + ' ms (' + a.pairs +
        ' pairs). Earbud loop ' + b.median_ms.toFixed(1) + ' ms (' + b.pairs +
        ' pairs). Route difference ' + (delta>0?'+':'') + delta.toFixed(1) + ' ms, including all device and acoustic changes.');
    } catch(e) { set('delay-result',e.message) }
    finally { $('measure').disabled = false }
  };

  document.addEventListener('visibilitychange',()=>{
    if (document.hidden && session?.source === 'microphone') stop('Microphone stopped because this tab was hidden.');
  });
  window.addEventListener('pagehide',()=>{
    pageActive = false;
    stop();
    erase();
    clearTimeout(reconnect);
    control?.close();
  });
  window.addEventListener('pageshow',()=>{ if (!pageActive && !trialEnded) { pageActive = true; connect() } });
  window.addEventListener('resize',()=>{ drawScope(0); drawScope(1) });
  if (Array.from($('source').options).some(o=>o.value===location.hash.slice(1))) {
    $('source').value=location.hash.slice(1);
  }
  sourceChanged();
  drawScope(0);drawScope(1);
  volume();
  connect();
})();
