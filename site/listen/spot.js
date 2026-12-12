/* A playhead mark is a listening aid, never a hearing score.
 * Shared by the recorded gallery and the portable demo. */
'use strict';
window.EarshotSpot=(read,now)=>{
  let mark=null;
  const by=id=>document.getElementById(id);
  const set=(id,text)=>{by(id).textContent=text};
  // Snap to the same six-millisecond block the listener sees. A seek to
  // b * .006 can otherwise round just below block b when divided again.
  const blockAt=t=>Math.min(read().received-1,Math.floor(t/.006+1e-8));
  const stamp=b=>(b*.006).toFixed(3)+' s';
  function markSpot(b){
    mark=b;
    by('pin').hidden=b===null||b<0;
    if(!by('pin').hidden)by('pin').style.left=100*b/read().received+'%';
    by('heard-none').setAttribute('aria-pressed',String(mark===-1));
    set('mark-spot',by('pin').hidden?'Mark this spot':'Move mark here');
    set('spot-text',mark===null?'':mark===-1?'No change heard.':'Marked '+stamp(b));
  }
  function showMark(){
    const record=read();
    const result=by('spot-result');
    result.hidden=mark===null;
    by('your-spot').hidden=mark===null||mark<0;
    if(result.hidden)return;
    const during=mark>=record.first&&mark<record.last;
    const when=mark<0?'You heard no change.':during?'Your mark fell inside the handoff.':
      mark===record.last?'You marked the first block back on the main model.':
      mark<record.first?'Your mark was '+((record.first-mark)*6)+' ms before the backup took over.':
      'Your mark was '+((mark-record.last)*6)+' ms after the main model returned.';
    // Some other blocks really do switch, even without a forced restart.
    // Name the source heard there instead of scoring those marks as wrong.
    const path=mark<0||during?'':[
      ' That block used direct room audio.',
      ' Your block used the backup during a separate switch.',
      ''
    ][+record.sequence[mark]];
    result.textContent=when+path+' The restart used backup audio from '+stamp(record.first)+' to '+stamp(record.last)+'.';
  }
  by('mark-spot').onclick=()=>markSpot(blockAt(now()));
  by('heard-none').onclick=()=>markSpot(mark===-1?null:-1);
  return {
    blockAt,
    enable(on){by('mark-spot').disabled=by('heard-none').disabled=!on},
    clear(){markSpot(null);by('spot-controls').hidden=false;by('your-spot').hidden=true;by('spot-result').hidden=true},
    reveal(){by('spot-controls').hidden=true;showMark()},
    get block(){return mark}
  };
};
