/* The Mac owns a temporary phone link. No socket, address discovery,
 * invite or LAN listener exists until the user explicitly starts it. */
'use strict';
window.EarshotPair=refresh=>{
  const $=id=>document.getElementById(id), panel=$('pair-panel');
  let current=null,ready=false,timer=null,expires=0,ticket='',approved=false,ending=false;
  const qr=$('pair-qr'),ctx=qr.getContext('2d');
  const intro='Use your phone to adjust the mix and test the workers. The scene plays on the Mac.';
  const exits={
    expired:'Time is up. To connect again, request a fresh invitation.',
    busy:'The room is in use. Stop listening or disconnect the other phone first.',
    network:'Could not start pairing. Check private Wi-Fi and the local bridge installation.',
    unavailable:'Wait for the local QNX service to be ready.',
    closed:'The phone link has ended.'
  };
  $('pair-toggle').hidden=false;
  function clean(){
    ticket='';
    $('pair-digits').textContent='';
    $('pair-url').textContent='';
    $('pair-invite').hidden=$('pair-confirm').hidden=true;
    $('pair-address').open=false;
    ctx.clearRect(0,0,qr.width,qr.height);
  }
  function label(){
    let title='Use your phone';
    if(current){
      const seconds=Math.max(0,Math.ceil((expires-performance.now())/1000));
      const left=Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
      title=approved?'Phone · '+left:expires?'Pairing · '+left:'Connecting…';
      if(ending)title='Disconnecting…';
    }
    $('pair-label').textContent=title;
  }
  function state(heading,body){
    $('pair-title').textContent=heading;
    $('pair-state').textContent=body;
  }
  function update(mayStart){
    ready=mayStart;
    $('pair-hint').hidden=ready;
    $('pair-start').disabled=!ready||!!current||!$('pair-ok').checked;
  }
  function disconnect(){
    if(!current||ending)return;
    ending=true;
    clean();
    $('pair-stop').disabled=true;
    if(current.readyState===WebSocket.OPEN)current.send('end');
    else current.close();
    label();
  }
  function draw(invite){
    const rows=invite.code,n=rows.length;
    if(n<29||n>121||rows.some(row=>row.length!==n||/[^01]/.test(row)))throw Error('Invalid QR');
    qr.width=qr.height=n*9;
    ctx.fillStyle='white';ctx.fillRect(0,0,qr.width,qr.height);
    ctx.fillStyle='#132834';
    rows.forEach((row,y)=>{
      for(let x=0;x<n;x++)if(row[x]==='1')ctx.fillRect(x*9,y*9,9,9);
    });
    $('pair-url').textContent=invite.url;
    $('pair-invite').hidden=false;
    state('Scan to connect.','Use the phone camera, open the link, then tap Request controls.');
  }
  function finish(reason){
    current=null;approved=false;ending=false;expires=0;
    clearInterval(timer);clean();
    $('pair-setup').hidden=false;
    $('pair-session').hidden=true;
    $('pair-done').hidden=true;
    $('pair-stop').disabled=false;
    $('pair-stop').textContent='Cancel invitation';
    $('pair-ok').checked=false;
    state('Mix from your phone.',reason);
    label();refresh();
  }
  function begin(){
    if(!ready||current||document.hidden||!panel.open||!$('pair-ok').checked)return;
    $('pair-setup').hidden=true;
    $('pair-session').hidden=false;
    state('Opening the link…','Keep this tab open.');
    let socket;
    try{socket=current=new WebSocket('ws://'+location.host+'/pair')}
    catch{finish(exits.network);return}
    label();refresh();
    let invite,reason='The room disconnected. The phone link will close automatically.';
    socket.onopen=()=>{if(socket===current&&!ending)socket.send('invite')};
    socket.onmessage=({data})=>{
      if(socket!==current)return;
      try{
        const msg=JSON.parse(data);
        if(Object.hasOwn(exits,msg.state)){reason=exits[msg.state];return}
        if(ending)return;
        if(msg.state==='invite'){
          invite=msg;
          expires=performance.now()+msg.seconds*1000;
          timer=setInterval(label,1000);label();
          draw(invite);
        }else if(msg.state==='confirm'){
          clean();
          if(!/^\d{4}$/.test(msg.code)||!/^[A-Za-z0-9_-]{20}$/.test(msg.ticket))throw Error();
          ticket=msg.ticket;
          state('Do the codes match?','Check all four digits on your phone. Cancel if they are different.');
          $('pair-digits').textContent=msg.code;
          $('pair-confirm').hidden=false;
          $('pair-allow').disabled=false;
        }else if(msg.state==='waiting'){
          clean();draw(invite);
        }else if(['allowed','connected','reconnecting'].includes(msg.state)){
          clean();invite=null;approved=true;
          $('pair-done').hidden=false;
          $('pair-stop').textContent='Disconnect phone';
          if(msg.state==='connected')state('Phone connected.','Start the scene on your Mac. Move a fader on your phone and listen for the change.');
          else state(msg.state==='allowed'?'Phone approved.':'Waiting for your phone.','Keep the controller page open on the phone.');
          label();
        }else disconnect();
      }catch{disconnect()}
    };
    socket.onclose=()=>{if(socket===current)finish(reason)};
  }
  function dismiss(){
    if(current&&!approved)disconnect();
    if(!current){$('pair-ok').checked=false;update(ready)}
    panel.close();
  }
  $('pair-toggle').onclick=()=>{
    if(!current)$('pair-state').textContent=intro;
    panel.showModal();
  };
  $('pair-x').onclick=dismiss;
  panel.oncancel=e=>{e.preventDefault();dismiss()};
  $('pair-ok').onchange=()=>update(ready);
  $('pair-allow').onclick=()=>{
    if(!ticket||current?.readyState!==WebSocket.OPEN||ending||document.hidden)return;
    $('pair-allow').disabled=true;
    current.send('allow '+ticket);
    ticket='';
  };
  $('pair-start').onclick=begin;
  $('pair-stop').onclick=disconnect;
  $('pair-done').onclick=dismiss;
  window.addEventListener('pagehide',()=>{
    if(current){const ws=current;disconnect();ws.close();finish(exits.closed)}
    if(panel.open)dismiss();
  });
  return {get active(){return !!current},update,disconnect};
};
