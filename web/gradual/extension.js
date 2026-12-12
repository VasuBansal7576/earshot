/* Appended to the unchanged worklet for this variant only. A recording can
 * start after 20 packets, then spend time near 0.9975× to build a deeper
 * reserve. Microphones and nonadaptive playback keep their normal policy. */
class EarshotGradual extends EarshotMonitor {
  constructor(options) {
    super({...options,processorOptions:{...options.processorOptions,reserveMs:120}});
  }
  tune(queued) {
    if(this.reserve)this.target=120*96;
    super.tune(queued);
  }
}
registerProcessor('earshot-gradual',EarshotGradual);
