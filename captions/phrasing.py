"""Render approximate replay anchors. Keep recognition separate from answer matching."""

import math
import re

LETTERS = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)*")


def words(s):
    return LETTERS.findall(s.lower().replace("’", "'"))


def anchors(record):
    """Turn split byte tokens into words without inventing text or unbounded times."""
    duration = 6 * record["blocks"]  # milliseconds
    if record["skipped"]:
        return []
    displayed = []
    for seg in record["segments"]:
        tokens = seg["tokens"]
        if (
            not tokens
            or seg["no_speech"] >= 0.5
            or sum(math.log(max(t[2], 1.0e-30)) for t in tokens) < len(tokens) * math.log(0.5)
        ):
            continue
        # Latin-1 is a temporary byte-preserving view. One offset per original
        # byte lets us reunite both parts of a UTF-8 apostrophe before matching.
        raw = bytearray()
        indices = []
        for j, token in enumerate(tokens):
            data = bytes.fromhex(token[3])
            raw.extend(data)
            indices.extend([j] * len(data))
        text = raw.decode("latin-1")
        tick = "’".encode().decode("latin-1")
        for match in re.finditer(r"[A-Za-z0-9]+(?:(?:'|" + tick + r")[A-Za-z0-9]+)*", text):
            first = tokens[indices[match.start()]][0] * 10
            last = tokens[indices[match.end() - 1]][1] * 10
            if not 0 <= first < duration or last < first:
                continue
            end = min(duration, max(last, first + 10))
            shown = match[0].replace(tick, "'")
            if len(shown) > 64:
                return []
            displayed.append({"text": shown, "start": first, "end": end})
    if not 2 <= len(displayed) <= 96:
        return []
    values = [word["text"].lower() for word in displayed]
    if any(len(set(values[k : k + 4])) == 1 for k in range(len(values) - 3)):
        return []
    return displayed


def answer(found, options):
    if not found:
        return "none"
    sentence = " " + " ".join(w["text"].lower() for w in found) + " "
    present = [" " + " ".join(words(a)) + " " in sentence for a in options]
    if any(present[1:]):
        return "distractor"
    return "hit" if present[0] else "other"
