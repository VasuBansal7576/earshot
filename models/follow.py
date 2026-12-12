"""Host controls for the recorded voice comparisons. The interactive mode runs on QNX."""

from voice import Uncertain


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
