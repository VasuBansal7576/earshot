/* Audio thread, 16 kHz. No files, external requests, device selection or DOM. */
class EarshotMonitor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const args = options.processorOptions;
    if (sampleRate !== 16000) throw Error('Earshot requires a 16 kHz audio context.');
    this.mic = args.mic;
    this.packet = new Float32Array(192);
    this.written = 0;
    this.fifo = new Float32Array(192 * 32);
    this.tail = this.head = this.under = this.over = 0;
    this.target = 5 * 192;
    this.nextReport = 0;
    this.playing = false;
    this.done = false;
    this.port.onmessage = e => {
      const data = e.data;
      if (data === 'close') {
        this.fifo.fill(0);
        this.packet.fill(0);
        this.done = true;
        return;
      }
      if (!(data instanceof Float32Array) || data.length !== 192 || this.done) return;
      if (this.head - this.tail + data.length > this.fifo.length) {
        // Bound stale playback if the browser stopped consuming without suspending.
        this.tail = this.head - this.target;
        this.over++;
      }
      this.fifo.set(data, this.head % this.fifo.length);
      this.head += data.length;
    };
  }

  process(inputs, outputs) {
    if (this.done) return false;
    const [left, right] = outputs[0];
    const [a, b = a] = inputs[0];
    if (this.mic && a) {
      for (let i=0; i<a.length; i++) {
        this.packet[this.written++] = Math.max(-1, Math.min(1, a[i]));
        this.packet[this.written++] = Math.max(-1, Math.min(1, b[i]));
        if (this.written === 192) {
          this.port.postMessage(this.packet);
          this.written = 0;
        }
      }
    }
    if (!this.playing && this.head - this.tail >= this.target) this.playing = true;
    if (this.playing) {
      const n = Math.min(left.length, (this.head - this.tail) / 2);
      for (let i=0; i<n; i++){
        left[i] = this.fifo[this.tail++ % this.fifo.length];
        right[i] = this.fifo[this.tail++ % this.fifo.length];
      }
      if (n < left.length) {
        this.under++;
        this.playing = false;
      }
    }
    if (currentFrame >= this.nextReport) {
      this.nextReport = currentFrame + 4000;
      this.port.postMessage({under:this.under, over:this.over, queued:this.head-this.tail});
    }
    return true;
  }
}
registerProcessor('earshot-monitor', EarshotMonitor);
