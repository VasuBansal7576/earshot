# Can I find the word I missed?

[Try the 24 sentences](../site/lookup.html) · [Study plan](PROTOCOL.md) · [All outcomes and answers](../docs/evidence/field/words/lookup.json) · [Model tokens](../docs/evidence/field/words/tokens.jsonl.gz)

**The recognizer found 14 of 24 details in the room and 14 of 24 after speech filtering.** The totals conceal one gain and one loss. The raw room was the only one of those two to contain the answer on question 2. Speech was the only one on question 6. Both found the answer on 13 questions. Neither did on nine.

We gave Whisper tiny.en each audio clip by itself on QNX 8. No prompts, questions, answers or speaker identities. Only after decoding did we look for the chosen phrase in the displayed words. The [24 listening questions](../site/session.html) are in English. Try the listening exercise before looking at the guesses.

| Six-second input | Correct alternative only | Any wrong alternative | Other words | No words shown |
| --- | ---: | ---: | ---: | ---: |
| Room | 14 | 0 | 5 | 5 |
| Fitting | 11 | 0 | 8 | 5 |
| Speech | 14 | 0 | 6 | 4 |
| Facing forward | 13 | 0 | 8 | 3 |
| Direction then speech | 14 | 0 | 6 | 4 |

The small recognizer and the display rules met the [criteria fixed before the run](PROTOCOL.md). It showed no words on eight controls, including tones and random noise. That does not rule out inventions. Getting the reference phrase right says nothing about errors elsewhere in the sentence. These are repeated recordings under different conditions, without human answers.

Median decoding took **2.12 seconds per speech clip** on two virtual CPUs. Loading the model took a median 37 ms per batch. Sending eight clips with the model and reading the results on the Mac took a median 17.57 seconds. All 16 first attempts completed. The audio mixer never waits for decoding.

## Use it after stopping

1. On the prepared [development guest](../BUILD.md#phone-and-audio), open **Live**. Start with a scene. Choose **Last phrase** after a few seconds. This stops the stream. There must be just over a second of saved sound. For an optional microphone session, remembering the audio is a separate choice made beforehand.
2. With the phone disconnected, open **Find a word in this phrase**. Only continue with permission from everyone recorded. Confirm and press **Check both clips**. This sends the stopped tracks again to the Mac service and local QNX guest. It cannot listen to a new sentence.
3. Select any guess to replay approximately that moment. Listen for the room first and the QNX return second. If the guess or timing is wrong, use the slider in **Replay a few words**.
4. **Clear the words** removes the guesses. **Erase** also removes the two clips from the player. A request already sent can still finish. The helper runs in the restricted AI role, receives audio in memory and does not write audio or words to disk. There is no cloud recognition. These controls cannot erase a file someone already downloaded.

This is a replay aid. It can invent a speaker’s words, choose the other talker or skip speech. Check the sound and ask the speaker before making an important decision. Merely opening Live never starts it.

## Repeat the check

Run `make lookup-check` after [setup](../BUILD.md) to check the token archive, anchors, score table and all 120 playable previews. Run `make lookup-build` to prepare the optional guest helper. To repeat the full test, use a separate developer checkout with the original [conversation outputs](../direction/CONVERSATION.md), an idle development guest and `make lookup-study`. New test data do not silently enable the personal button. It uses the recorded release decision and matching helper sources.
