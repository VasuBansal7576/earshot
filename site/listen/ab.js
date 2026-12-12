/* Monitor-only A/B. Apply to the packet on its way to the browser queue
 * after saving both unmodified tracks. No mic use, no control messages.
 * Raw is delayed by 64 model frames + 110 samples of nominal fitting delay.
 * Warning overrides and special fitting paths can have a different delay. */
'use strict';
window.EarshotAB=class{
  constructor(){
    this.tail=new Float32Array(174*2);
    this.clear();
  }
  clear(){
    this.tail.fill(0);
    this.at=0;
    this.blend=0;
    this.original=false;
  }
  render(room,out){
    const n=this.tail.length;
    // The usual path is bit-exact. Save just enough stereo input to be
    // able to change the selection on the very next packet.
    if(!this.blend&&!this.original){
      const cut=Math.min(n-this.at,room.length);
      this.tail.set(cut===room.length?room:room.subarray(0,cut),this.at);
      if(cut<room.length)this.tail.set(room.subarray(cut));
      this.at=(this.at+room.length)%n;
      return;
    }
    // Twelve milliseconds to switch fully. Keep polarity and ear order.
    // Half-amplitude bounds the reference even on a full-scale file.
    for(let i=0;i<room.length;i+=2){
      this.blend=Math.max(0,Math.min(192,this.blend+(this.original?1:-1)));
      const t=this.blend/192;
      for(let j=0;j<2;j++){
        const reference=this.tail[this.at];
        this.tail[this.at]=room[i+j];
        out[i+j]=out[i+j]*(1-t)+.5*t*Math.max(-1,Math.min(1,reference));
        this.at=(this.at+1)%n;
      }
    }
  }
};
