/* A temporary two-pass player for the in-tab mixer and the stopped QNX replay.
 * Only the caller owns the source tracks. This player keeps no recording
 * after a stop, an edit, changing tabs, or the end of the second pass. */
'use strict';
window.EarshotRepeat=({tracks,position,pause,level,second,beforePlay,follow,first='Room'})=>{
  const $=id=>document.getElementById('rp-'+id);
  const panel=document.getElementById('repeat');
  const {rate,render}=window.EarshotSlow;
  panel.insertAdjacentHTML('beforeend',`
    <div class="rp-row"><label for="rp-at">Phrase</label>
      <span id="rp-span"></span><button id="rp-here">Use playhead</button></div>
    <div class="rp-wave"><canvas aria-hidden="true" id="rp-signal"></canvas>
      <div id="rp-window"><i id="rp-mark" hidden></i></div>
      <input type="range" id="rp-at" min="0" value="0" step="1">
    </div>
    <div class="rp-row">
      <label>Length<select id="rp-length">
        <option value="1">1 s</option><option value="2" selected>2 s</option><option value="4">4 s</option>
      </select></label>
      <label>Speed<select id="rp-speed">
        <option value="1">1×</option><option value=".8" selected>0.8×</option><option value=".65">0.65×</option>
      </select></label>
    </div>
    <div class="rp-row">
      <button id="rp-play" class="rp-primary">Play both</button>
      <button id="rp-twice"></button>
    </div>
    <p id="rp-state" role="status"></p>
    <p>Drag the highlighted section to catch a few words. Slow replay can change the sound. Saved audio stays at its original speed.</p>`);
  const idle=()=>'First the '+first.toLowerCase()+', then '+(second==='My mix'?'your mix':second)+'.';
  const answer=()=>'Repeat '+(second==='My mix'?'mix':second);
  const format=t=>(t/rate).toFixed(2)+' s';
  const player=new EarshotPlayer(tick);
  let output=null,again=false,total=0,from=0,size=0;
  function message(s){if($('state').textContent!==s)$('state').textContent=s}
  function tick(t,playing){
    if(!playing||!output)return;
    const {first:duration,next}=output,gap=t>=duration&&t<next;
    $('mark').hidden=gap;
    const ratio=(t>=next?t-next:t)/duration;
    $('mark').style.left=(100*Math.min(1,ratio))+'%';
    if(!gap)follow?.((from+ratio*size)/rate);
    message(gap?'…':(t<duration?'First · '+(again?second:first):'Second · '+second));
  }
  function stop(reason=idle()){
    if(output)follow?.(position());
    player.clear();
    output?.data.fill(0);output=null;
    $('mark').hidden=true;
    $('play').textContent='Play both';$('twice').textContent=answer();
    message(reason);
  }
  function clear(){
    stop();panel.open=false;panel.hidden=true;
    total=from=size=0;
    $('at').value='0';$('at').max='0';$('at').removeAttribute('aria-valuetext');
    $('span').textContent='';
    $('length').value='2';$('speed').value='.8';
    $('signal').width=0;
  }
  function draw(){
    if(!panel.open||!total)return;
    const x=tracks()?.[0];
    if(!x)return;
    const c=$('signal'),g=c.getContext('2d'),d=Math.min(2,devicePixelRatio||1);
    const w=c.width=Math.round(c.clientWidth*d),h=c.height=Math.round(c.clientHeight*d);
    const n=Math.floor(w/(d*3)),bars=new Float32Array(n);
    if(!n)return;
    let max=.0001;
    for(let j=0;j<x.length;j++){
      const i=Math.floor(j*n/x.length);
      const v=Math.abs(x[j]);
      if(v>bars[i])bars[i]=v;
      if(v>max)max=v;
    }
    g.fillStyle='#c4e3db';
    for(let i=0;i<n;i++){
      const value=Math.max(d,.42*h*Math.sqrt(bars[i]/max));
      g.fillRect(i*w/n,h/2-value,w/n*.61,2*value);
    }
  }
  function choose(at){
    if(!total)return;
    stop();
    size=Math.min(total,rate*Number($('length').value));
    from=Math.max(0,Math.min(total-size,Math.round(at)));
    $('window').style.width=(100*size/total)+'%';
    $('window').style.left=(100*from/total)+'%';
    const span=format(from)+' – '+format(from+size);
    $('span').textContent=span;
    // Steps of 10 ms. Always include the exact end of the available clip.
    const step=rate/100;
    $('at').max=Math.ceil((total-size)/step);
    $('at').value=from===total-size?$('at').max:Math.round(from/step);
    $('at').disabled=size===total;
    $('at').setAttribute('aria-valuetext',span);
  }
  function here(){
    pause();
    const time=position();
    choose(Math.round(time*rate)-size*.7);
  }
  function set(label=second){
    second=label;
    const n=tracks()?.[0]?.length/2;
    if(!n){clear();return}
    if(total===n){stop();draw();return}
    clear();
    total=n;
    const options=[...$('length').options];
    for(const option of options){
      option.disabled=rate*Number(option.value)>total;
      option.textContent=option.value+' s';
    }
    if(total<rate){
      options[0].textContent=format(total);
      options[0].disabled=false;
    }
    $('length').value=total<2*rate?'1':'2';
    $('length').disabled=total<2*rate;
    choose(0);
    panel.hidden=false;
  }
  function gain(){
    player.volume=level();
    if(player.playing)player.select(0);
  }
  async function play(twice){
    if(output&&again===twice){stop();return}
    beforePlay?.();pause();stop();
    let active;
    try{
      again=twice;
      output=active=render(tracks(),from,size,Number($('speed').value),again);
      gain();
      player.set([output.data]);
      $(again?'twice':'play').textContent='Stop';
      await player.play();
    }catch{
      if(active===output||!output)stop('Could not replay the phrase. Try another selection.');
    }
  }
  function cue(begin,end){
    if(!panel.open||!total)return false;
    if(total>=4*rate)$('length').value=end-begin<.76?'1':end-begin<1.76?'2':'4';
    choose((begin-.12)*rate);
    play(false);
    return true;
  }
  $('at').oninput=()=>choose(Number($('at').value)*rate/100);
  $('play').onclick=()=>play(false);
  $('twice').onclick=()=>play(true);
  $('length').onchange=()=>choose(from+(size-rate*Number($('length').value))/2);
  $('speed').onchange=()=>stop();
  $('here').onclick=here;
  // A deferred toggle event can arrive after a new selection and reset it.
  // Observe the attribute before the next input event instead.
  new MutationObserver(()=>{
    if(panel.open&&total){here();draw()}
    else stop();
  }).observe(panel,{attributes:true,attributeFilter:['open']});
  player.addEventListener('ended',()=>stop('Played twice. Choose another phrase or replay it.'));
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
  window.addEventListener('resize',draw);
  window.addEventListener('pagehide',()=>{clear();player.release()});
  clear();
  return {set,stop,clear,gain,cue};
};
