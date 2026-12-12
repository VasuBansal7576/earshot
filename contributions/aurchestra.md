# Add an optional fixed-block ONNX export for the stereo TFGridNet models

This example makes the recurrent state explicit for deployment on a CPU with ONNX Runtime. It exports a 96-frame stereo input, a 20-way mask and named state arrays, with a fixed 64-frame offset. Matrix DFT and inverse DFT operations avoid complex tensor support. The trained layers are unchanged.

The patch adds three files under `scripts/onnx_stream`. It makes no changes to training, evaluation, dependencies or checkpoint formats. The included instructions cover names, shapes, reset, overlap, a final partial hop and how to measure the deployed client. Users supply their own released checkpoints.

## How I checked the example

I used a clean archive of `135eaeb99834f92ff3afb6e58843f0f564ef2105`, applied the patch and ran the script on the small and large one-output models and the large five- and twenty-output models. I used `best.pt` for the 20-output baseline and `last.pt` for the other three. Each streaming implementation carries its own state for 501 consecutive steps including a flush. I compared the output with a native FFT step path and a full upstream forward pass. All three use the same seeded input with boundary transients. The [measurements](https://github.com/VasuBansal7576/earshot/blob/EARSHOT_REVISION/docs/evidence/field/onnx_example.json) report intermediate-state drift separately from audio error. A real-world separation quality test would need a different input.

The step reference trims synthesis history on its last dimension. In this revision `Net.synthesis` uses the window length when slicing the frame axis, so an untrimmed streaming call can accumulate redundant frames. The example bounds that history at the shape returned by `init_buffers` and leaves the upstream implementation alone.

I also ran the same streaming adapter in a QNX 8.0 ARM64 guest. [Guest comparison with PyTorch](https://github.com/VasuBansal7576/earshot/blob/EARSHOT_REVISION/docs/evidence/field/parity.json) and [timing by thread count](https://github.com/VasuBansal7576/earshot/blob/EARSHOT_REVISION/docs/evidence/field/benchmark.json) describe that deployment separately from the host verification.

I used AI assistance for this implementation and test work. The example is intended for the existing project licence. Thanks for releasing the models and training code.
