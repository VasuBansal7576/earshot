"""Short recording only. Compare both speakers with a noisy forward-facing cue.

This code runs in a short-lived CPU process. Neither embeddings nor recordings
are returned to the UI. Only a selected signal can reach the normal mixer.
"""

from follow_rule import choose
from voice import Uncertain, normalized


def features(model, cue, forward):
    # The residual often contains the *other* person in the first view.
    # It serves as negative evidence when that talker continues speaking.
    references = []
    for signal in (cue, forward, cue - forward):
        try:
            references.append(model.embed(signal))
        except Uncertain:
            references.append(None)
    return references


def candidates(model, references, room, front):
    sources = [*model.separate(room), room - front, front]
    scores = []
    for source in sources:
        try:
            vector = model.embed(source)
        except Uncertain:
            vector = None
        scores.append(
            [float(vector @ v) if v is not None and vector is not None else None for v in references]
        )
    return sources, scores


def match(model, cue, forward, room, front):
    identity = features(model, cue, forward)
    sources, scores = candidates(model, identity, room, front)
    pick = choose(scores)
    if pick is None:
        raise Uncertain("No clear voice match")
    return normalized(sources[pick]), pick
