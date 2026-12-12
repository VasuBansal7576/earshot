"""Edit the spoken lines here. Unmarked beats consist only of recorded sound."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "video/out/entry"
SOURCE = OUT / "sources"
MASTER = OUT / "master"
FIELD = ROOT / "docs/evidence/field"
SITE = ROOT / "site"
SR, FPS, W, H = 48000, 30, 1920, 1080
PHONE_INTERVALS = {"mix": (0.12, 12.25), "fit": (12.86, 22.12), "restart": (22.72, 32.00)}

STORY = [
    ("question", [
        "Start quietly. Listen to this kitchen.",
        "How soon can they send for him?",
    ]),
    ("before", []),
    ("again", ["Same recording. Listen again."]),
    ("after", []),
    ("answer", [
        "In a minute.",
        "Miss three words, and you miss the whole point.",
    ]),
    ("mix", [
        "Turning up the volume turns up the dishes, too.",
        "With Earshot, I can lift the voice and turn down the room.",
        "Watch the mixer respond on QNX.",
    ]),
    ("fit", [
        "I can change the hearing profile for each ear.",
        "For the kitchen, I chose moderate loss and matched the loudness.",
    ]),
    ("turn", [
        "What if the noise is another person?",
        "Listen for the man as I turn away.",
    ]),
    ("two", []),
    ("one", []),
    ("refuse", [
        "QNX matched his voice across two views, offline.",
        "When the match is weak, Earshot can leave the room alone.",
    ]),
    ("guest", [
        "Here’s QNX 8 running on my Mac.",
        "The University of Washington’s model estimates speech.",
        "A higher priority process chooses what to play every six milliseconds.",
    ]),
    ("restart", [
        "Now watch the process number.",
        "One tap to arm. Another to stop the model.",
        "QNX starts a new process. The backup stays put.",
    ]),
    ("setup", [
        "Here’s a separate run. The model stops in the middle of the word sail.",
    ]),
    ("crash", []),
    ("zoom", [
        "One estimate was already waiting.",
        "The backup covered twenty-four blocks while the main worker restarted.",
        "If both arrive late, the mixer can use the room.",
    ]),
    ("load", [
        "Push the processor harder, and you can measure what that costs in clarity.",
    ]),
    ("stress", [
        "A thousand kills. A thousand freezes.",
        "All one million blocks came back in order.",
        "None were silent, but some were late.",
    ]),
    ("limit", [
        "Even while running, the model can’t write to the output.",
        "A separate limiter caps digital peaks. Your headphone volume still matters.",
    ]),
    ("warning", [
        "Now every slider is muted.",
        "Listen for a siren through our virtual sound driver.",
    ]),
    ("siren", []),
    ("alarms", [
        "An independent detector brings the room back.",
        "It can open late, or miss an alarm.",
    ]),
    ("ambulance", [
        "On this recording of a passing ambulance, every block stayed muted.",
        "Never rely on Earshot for warnings.",
    ]),
    ("score", [
        "Does it help?",
        "A speech intelligibility model scored twenty of thirty scenes higher.",
        "Ten got worse, including this café.",
    ]),
    ("meet", [
        "Try it on this real meeting recording.",
        "What are they designing?",
    ]),
    ("ami", []),
    ("close", [
        "A remote control.",
        "Earshot is a research tool. We still need hardware and listener trials.",
        "Try the blind test, then break the model yourself.",
    ]),
    ("credits", []),
]

# Keep the captions idiomatic while spelling out acronyms for the narrator.
def voice_line(text):
    return text.replace("QNX 8", "QNX eight").replace("QNX", "Q N X")


CLIPS = {
    # Start and end are sample indices at 16 kHz. Positive delays on recorded
    # outputs are compensated once when selecting the same source interval.
    "before": ("kitchen-in", 0, 64800),
    "after": ("kitchen-out", 0, 64800),
    "two": ("better-room", 48000, 142720),
    "one": ("better-follow", 48000 + 174, 142720 + 174),
    "crash": ("word-out", 0, 134400),
    "siren": ("warning2", 2048, 2048 + 60800),
    "ami": ("brief-earshot", 38400 + 64, 148800 + 64),
}

AUDIO_CAPTIONS = {
    "before": [(0, 4.0, "[Dishes clatter behind a voice. Listen for the time.]")],
    "after": [(0.45, 2.12, "For if he’s anywhere on the farm,"), (2.12, 3.84, "we can send for him in a minute.")],
    "two": [(0, 5.89, "[A man and a woman speak at the same time.]")],
    "one": [(0, 2.15, "Man: If a layman, in giving baptism,"),
            (2.15, 4.5, "pour the water before saying the words,"),
            (4.5, 5.9, "is the child baptized?")],
    "crash": [(0, 2.38, "But if we have now ceased to advance,"),
              (2.64, 4.66, "why do we yet leave that sail loose,"),
              (4.94, 6.85, "which at the first shock of the tempest"),
              (6.85, 8.38, "may capsize us in a moment?")],
    "siren": [(0, 1.06, "[Muted room]"), (1.07, 3.79, "[A siren rises over traffic.]")],
    # ES2002a.A manual annotation, starting 2.4 s into the published excerpt.
    "ami": [(0.17, 2.61, "Um, I just got the project announcement"),
            (2.61, 4.28, "about what the project is."),
            (4.28, 5.8, "Designing a remote control."),
            (5.8, 6.75, "That’s about it.")],
}

# Optional verbatim track for viewers who prefer words to the listening challenge.
VERBATIM = {"before": AUDIO_CAPTIONS["after"], "two": AUDIO_CAPTIONS["one"]}

SECTIONS = {
    "question": "Can you catch the sentence?",
    "mix": "Mix the room from a phone",
    "turn": "Follow one voice through a turn",
    "guest": "Who owns the next six milliseconds?",
    "restart": "Two taps to stop a main worker",
    "setup": "The word that crossed a restart",
    "stress": "One million blocks under faults",
    "warning": "Mute the room and let a siren through",
    "score": "Twenty higher, ten lower",
    "meet": "Across the table",
    "credits": "Credits",
}
