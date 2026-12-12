# Replay a few words

In a busy conversation you can miss a word, then miss the next sentence while trying to work it out. **Replay a few words** stops playback and lets you hear the difficult part twice. Set a comfortable low volume first.

* In [Across the table](../site/index.html#meeting), choose **Two voices at once**, press **Listen**, then open **Read along** and **Replay a few words**. Select the line about remote controls. Hear the table microphones first and the QNX recording second. The text highlights both people where their words overlap. Try a different line or compare the next few seconds by moving the selection. Close the replay panel to return to ordinary transcript playback.
* In [the browser mixer](../site/focus.html), separate speech first. Find a busy phrase, pause near the difficult sound and open **Replay a few words**. The comparison uses the original and your current mix, including the **Match levels** setting. The recording and the speech model run in this tab. The tab may download model weights.
* In [the local QNX app](../site/live.html), select **Last phrase**. It stops the audio session, including any microphone track. The retained interval is up to eight seconds of corresponding input and QNX return blocks. The microphone requires separate permission and an explicit choice to remember audio. These recordings travel through the Mac bridge and its QNX guest. Do not record others without permission.

**Play both** compares the same passage. **Repeat Earshot** or **Repeat mix** plays the processed passage twice. Move the highlighted window with the mouse, touch, arrow keys or Home and End. Select a duration of one, two or four seconds where available. **Use playhead** takes a new selection around the current playback position. Full-length downloads retain their original speed. Closing the panel, hiding the page, moving the selection or starting ordinary playback stops the paired replay. Erasing a recording removes its selection, waveform and playback buffers from the app. Erase cannot remove files you already saved.

## How it works

The [player](../site/listen/repeat.js) constructs two short stereo copies, applies a five-millisecond fade to each cut and inserts a quarter-second gap. It applies no extra amplification. With 0.8× or 0.65× selected, [waveform similarity overlap-add](../site/listen/slow.js) extends the signal while trying to retain pitch. It finds similar overlapping waveforms in a 9 ms search on either side of an expected location. The same source positions, taper and output positions apply to both recordings and both ears. No one channel gets a different edit. A muted channel stays muted.

This can smear consonants or repeat a transient. It does not guarantee that a listener understands a word. Transcript times from the [AMI annotations](../site/listen/meeting-words.js) are approximate. The stopped live replay keeps the normal pipeline delay between the input and returned channels. It uses the newest return, which can be ahead of buffered playback.

Run `node tests/repeat.cjs` for pitch, sample alignment, exact cuts, silent channels and malformed inputs. Eight pure tones at three speeds exercise the renderer. These are signal checks. The muted [browser tests](../tests/browser.py) also check transcript selection, mix changes, keyboard navigation, interruption, unchanged downloads and erasure.
