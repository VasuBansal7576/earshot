"""Six seconds of stereo prepared locally. The reference voice is never required here."""

import live
import numpy as np
import phrase_trace

COUNT = 1000
SCENE = "kitchen_mix"


def settings(stats):
    # The alignment for the optional score assumes 64 samples and no FIR.
    return (
        stats.get("engine") == "onnxruntime"
        and stats.get("preset") == "cafe"
        and stats.get("profile") == "normal"
        and stats.get("g_voice_db") == 6
        and stats.get("g_rest_db") == -20
        and stats.get("horn") == 0
        and stats.get("tracks") == 0
        and stats.get("stopped_pid") == 0
    )


class Log(phrase_trace.Take):
    def stop(self, msg):
        phrase_trace.check(msg == "inspect 1000")
        super().stop(msg)

    def parse(self, after, lines):
        phrase_trace.check(settings(self.before) and settings(after))
        phrase_trace.check(self.end == COUNT)
        info = super().parse(after, lines)
        # No attribution to the original café file. This page has its own
        # source notices and does not include a link to a personal file.
        info.pop("notices")
        return info


class Kitchen(live.Stream):
    def __init__(self, state):
        if not settings(state):
            raise ValueError("Use the café preset and normal profile.")
        super().__init__("recording")
        self.take = Log(state, SCENE, False)

    async def playback(self, ws):
        if not self.room or len(self.room) != COUNT * live.DATA_SIZE:
            raise ValueError("Expected six seconds.")
        samples = np.frombuffer(self.room, dtype="<f4")
        peak = float(np.max(abs(samples)))
        if not 0.0001 < peak <= 0.5:
            raise ValueError("Expected a finite, peak-limited mixture.")
        await super().playback(ws)
