# Can the private speech mixer finish sooner?

The [browser](../../site/focus.html) separates up to 30 seconds of a recording in a worker. Each model step processes 96 stereo frames. This experiment asks if the same numerical result can be obtained in less waiting time. No QNX scheduling changes.

## Two builds

**A** is the current browser code with [the original reference comparison](../../docs/evidence/field/browser_models.json), SHA-256 `a152294262247077c51042cd013d32f5715e2d91b8852f29896e97275e7c11f1`. **B** reuses the matrix packing, row reuse and Fourier loops from the [Arm trial](../../models/c_infer/accelerate/PROTOCOL.md) using WebAssembly SIMD. Keep the browser’s rounding order, reference samples, initialized state, checkpoint, activation functions, gain control and 64-frame alignment. No relaxed SIMD, fused arithmetic, fast math, quantization, training, shorter input or processing on a remote server.

Use Zig 0.14.1, 128-bit SIMD and the same compiler options for both builds. Compare both executables with the same 2,000-step PyTorch reference and the available QNX estimate for each model. Require bit equality between A and B on the neural estimates, the restored stereo-input path and the recorded samples. Check the zero tail, fresh state, corruption handling and the built-in focus examples. Record executable size and allocated linear memory.

## Fixed comparison

Use one quiet Mac and Chrome in headless mode. Exercise the browser’s real Worker and [loader](../../site/listen/separator.js) with local copies of the pinned assets. No microphone, playback, external network or concurrent guest trials. Store all source and output hashes. One untimed engineering check or reduced run may be used for debugging. The first complete timed series counts.

* For each of the two models, use four pairs of six-second excerpts. Begin with Kitchen 14 (`site/listen/kitchen.wav`) and follow with the segments starting at 0, 12 and 24 seconds in the phone experiment’s `in.wav`. Use the same input for both halves of a pair.
* In each pair start a new worker per take. Load a verified model and code. Run 100 warm-up steps and reset the state. Measure the complete 1,000-block separation and its final flush with `performance.now`. Measure loading separately. Keep the final output hash, elapsed time and designated order. Exclude network transfer, room mixing and queueing on QNX. The large and small models alternate within each pair.
* Run the small model in **AB, BA, BA, AB** order and the large model in **BA, AB, AB, BA** order. Report all eight paired time ratios and both medians. These are judgments on the tested host, without a claim about all browsers or devices.
* Use B for the page only if both model sizes have at least three faster takes out of four and a median time reduction of at least 5%, with at most 1 MiB extra linear memory per instance and all parity requirements met. Otherwise keep A. Repeat the browser parity checks in Firefox and WebKit before adopting B. Any failure keeps the original file in use.
