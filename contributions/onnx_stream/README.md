# Run one TFGridNet block with ONNX Runtime

This optional example exports the trained layers and the input and output overlap. A C or C++ client supplies 96 new stereo samples every 6 ms at 16 kHz. It carries the state arrays from one call to the next. It does not need a separate STFT, complex tensor operator or Python process at run time.

## Export and check

Run from the repository root in an isolated Python 3.11 environment. The versions used for this test were PyTorch 2.15.0, NumPy 2.4.6, ONNX 1.23.2 and ONNX Runtime 1.32.0 on a Mac with Apple silicon. The script uses the legacy `torch.onnx.export` tracer and opset 18. Only the tested fixed shapes are supported.

```sh
python -m pip install torch==2.15.0 numpy==2.4.6 onnx==1.23.2 onnxruntime==1.32.0
python -m scripts.onnx_stream.export "$MODEL" outputs/receiver.onnx --checkpoint last --blocks 500
```

Set `MODEL` to a trusted local directory from [the published checkpoints](https://huggingface.co/ooshyun/fine_grained_soundscape_control/tree/5197565959392e3a56376908cfb4a984c0f7c768) containing `config.json` and `checkpoints/last.pt`. For an example look for the `tfgridnet_small` folder containing `1out` and `film_all_except_first`. The loader maps the legacy class names in these configs to `src.tse` and loads all weights strictly. The supported cases are stereo, causal, 96/96/64 TFGridNet, 20 labels, and one, five or twenty mono outputs. The TFMLPNet and the other architectures are outside this example.

The output folder gets a model and JSON with the names, shapes, hashes and errors. All files are local. No training data or extra checkpoint is required. The synthetic input is seeded, includes transients at hop boundaries and ends in an incomplete hop. The check runs a full upstream forward pass, a streaming upstream pass with its native FFT, and ONNX Runtime. A final padded block flushes the tail. It verifies the very first output again after a reset. The example fails for non-finite values, audio peak error above 0.0001 or audio SNR below 60 dB. Recurrent-state differences are reported separately. A passing audio check does not imply equality of intermediate state or useful acoustic quality.

## Streaming contract

1. Query all input and output names. Zero each state tensor for a new session. Keep a separate set of arrays for each microphone pair.
2. Send `audio` as contiguous float32 `[1, 2, 96]` in channel order and a `[1, 20]` float32 mask in `embedding`. For the one-output example, element 17 selects speech. Keep the same conditioning for the session.
3. Read `output` as `[1, num_outputs, 96]`. Pass each `next_X` to `X` on the next call. Never pass through state from a previous listener, worker instance or unrelated recording.
4. Account for 64 samples of algorithmic offset. For a file with `N` samples in each channel, append zeros to reach `ceil((N + 64) / 96)` hops. Keep `output[..., 64:64 + N]` after concatenating the hops. Do not discard samples per hop.

The first state is 160 samples of stereo history. Appending a hop yields a rectangular 256-sample analysis frame. Fixed matrix products produce 129 real and imaginary bins, including the single DC and Nyquist terms. The inverse transform restores the negative-frequency contributions using conjugate symmetry. Weighted overlap-add needs the 64-sample tail of the previous frame. The export retains a bounded history in the upstream state shape. The step reference trims excess **frames** on the last axis of the synthesis buffer. The full-pass comparison independently checks this choice.

## Timing on QNX

On QNX 8.0 AArch64 the ORT C API with the CPU provider can use these same input and output names. Configure the environment and a sequential session once, start with one intra-op thread, allocate tensors outside the audio callback and warm up before measuring. Bind separate current and next state arrays, then swap them after each successful step. A client must handle late or missing results. A p99 below the hop length still allows individual misses.

An Apple M4 QEMU/HVF experiment with ONNX Runtime 1.24.4-r0, 100,000 isolated steps per speech model and this adapter measured p99 of 1.275 ms on the small model with one intra-op thread and 2.658 ms on the large with two. Sixty large-model calls exceeded 6 ms. Those measurements use the Earshot deployment build and its prepared test input. The host parity check here uses a separate synthetic signal and a newer runtime. No guest binaries, pretrained weights, dependency changes or claims of hard real-time execution are part of this example.
