# Bring one sound back

[Studio](../site/studio.html) starts with six seconds in a park. Can you keep a conversation and still hear the birds?

1. Start at low volume. Play the loop with **Original** selected.
2. Choose **Speech**. Listen for birds or traffic in the background. Some noise may still be audible.
3. Try **Speech + birds**. Move **Birds** down and up by hand. Choose **Solo** to hear which other sounds the estimate contains. Tap again to return to the mix.
4. Choose a listening profile and press **Render mix**. Switch between the original and rendered sound at the same point. The waveform marks any blocks in which the detector restored the room. **Save WAV** keeps the stereo render.

A fader adjusts a model estimate. It does not prove that a sound is present. Muting a class can leave some of that sound in other channels. There is no guarantee that an alarm will open the room or that a listening level is safe.

## Pick a source

| Source | Where the estimates come from | Required |
| --- | --- | --- |
| 30 included rooms | Recordings made on QNX 8.0. Studio verifies all 22 channels of each pack before playback. | Browser |
| **Try this scene** | Separates the selected scene again inside this tab. This time the input is the stored 16-bit stereo pair. | Browser with WebAssembly SIMD and a model |
| **Mix your own recording** | Decodes the first 12 seconds of a file in this tab, then separates it here. Use a recording you have permission to process. | Same as above |
| **Send a clip to this Mac’s QNX guest** | A separate picker sends the decoded samples to the local guest on selection. The model runs in batch mode. | Running development guest and [listening server](../BUILD.md) |
| **Saved mixer** | A self-contained HTML copy with the input and estimates embedded. It starts paused at the saved position. | Recent browser, no install or network |

When you choose **Separate 20 sounds** on the hosted edition, Studio asks Hugging Face for an 11.4 MB [UW model](https://huggingface.co/ooshyun/fine_grained_soundscape_control/tree/5197565959392e3a56376908cfb4a984c0f7c768/tfgridnet_large_snr_ctl_v2_5ch_5spk_5out_20000samples_20sounds_16000sr_96chunk_film_all_except_first_onflight/checkpoints). The provider sees the model request. Your recording and its filename stay local. To skip this request choose the five-output `last.pt` under **Use a model file instead**. The development server uses a local copy. Just opening the mixer does not request model weights.

The page checks the checkpoint before copying any numeric ranges. It checks the assembled model and the WebAssembly module again before sending audio to a worker. Workers run up to four groups in parallel depending on available CPUs. Cancelling stops the workers. Changing scenes discards an unfinished result. **Clear recording and return to scene** releases your clip from the player. Browser memory and previous downloads are outside that control.

## Four ways to keep a mix

| Control | What it retains |
| --- | --- |
| **Save settings** | The gains and profile in this browser. A solo selection stores its effective mix. |
| **Link to this mix** | The public scene ID, gains and profile. Personal recordings cannot be linked. |
| **Save WAV** | The rendered stereo result, including any room openings. |
| **Save an editable copy** | The original stereo sound, all 20 estimates, 21 fader positions, solo selection, listening profile and playhead. The separate phone and QNX controls are absent. |

An editable copy contains **muted voices and sounds**. Keep it private unless you have permission to share all of them. Only open HTML from a trusted source. The checksum can detect damaged samples. It cannot authenticate the person who sent the file.

To try this offline, choose **Save an editable copy → Prepare file → Save offline mixer**. Open the downloaded file, adjust the faders and use **Render mix → Save WAV**. **Restore saved mix** returns to the stored controls and playback position. Changes to the original file are never automatic.

## What the computer does

[The runner](../web/stems/bank.c) uses the same four label sets as [the QNX comparison](../models/bank_parity.py). Each has five outputs. A pass starts with empty neural and overlap history. The first output reuses the [speech implementation](../models/c_infer/earshot.c). Four other outputs share its features and have independent inverse transforms and overlap. One extra zero block supplies the last 64 samples. A stereo remainder preserves whatever the 20 estimates did not explain.

The loop is a reduced-level fader preview. For the final WAV, a separate worker combines the saved estimates and applies the C detector, fitting, override and limiter again. The browser does no QNX scheduling. It can render a new mix even after disconnecting the network in the saved edition.

## How closely did the port match?

For three seconds of Park 03, we kept all 20 channels at full precision. The largest absolute sample differences were 0.00000354 against QNX and 0.00000231 against PyTorch, rounded up. Combined signal-to-error ratios were 110.74 and 113.32 dB respectively. The [per-channel results](evidence/field/browser_studio.json) include much quieter estimates. The lowest ratio against QNX was 69.33 dB.

For the 30 complete scenes we supplied the same original stereo floats to the WebAssembly port and compared its estimates to the 16-bit packs from QNX. Of 57,600,000 estimated samples, 43,013 rounded differently. The largest absolute difference before rounding the new output was 0.000016. This comparison includes quantization. The **Try this scene** button starts from the compressed pack's 16-bit stereo track, so listening on the page is a different test.

On this Mac, four Node workers running the same module took a median 4.32 seconds to process six seconds, with a maximum of 4.45 seconds. This measures file processing after model setup. Phones, downloads and real-time QNX playback have different costs.

The [test plan](../web/stems/PROTOCOL.md) separates comparisons against unrounded model outputs from comparisons with the recorded 16-bit files. To reproduce the engine, prepare the [models and Zig compiler](../web/README.md), then run `make browser-studio`. With the original room inputs and idle development guest, run the following from the repository root.

```sh
world/.venv/bin/python -Bu web/stems/study.py --record
world/.venv/bin/python web/remix/build.py --check
world/.venv/bin/python web/remix/build.py --example out/Earshot-studio.html
node tests/remix_file.cjs out/Earshot-studio.html
world/.venv/bin/python tests/browser.py --only studio personal remix
```

The portable example command creates a new file. It refuses to overwrite an existing copy. The three-engine check uses the Playwright browsers installed by `make engines` with `PLAYWRIGHT_BROWSERS_PATH` set to `$PWD/out/testing-browsers`. Use `python3 web/remix/build.py --build` after editing the shared mixer controls.
