"""Apply the small scheduling experiment to private build copies only."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "qnx/build/gaps"
SOURCE = ROOT / "qnx/src/ai.c"

# Fault injection and study logging are absent from the no-fault build.
SETUP = """
    FILE *file = fopen("/data/earshot/models/big/gaps", "r");
    if (!file) es_die("gap trial flag");
    int value = fgetc(file);
    int previous = fgetc(file);
    if (previous < 0 || previous >= 28) return 2;
    if ((value != '0' && value != '1') || fgetc(file) != EOF || ferror(file)) return 2;
    fclose(file);
    const int filling = value == '1';
    unsigned seen = 0, stream = (unsigned)previous, suppress = 0, mask_seen = 0;
    unsigned success = 0, failed = 0, replayed = 0, resets = 0, planned = 0;
    int reported = 0;
"""
INJECT = """
        if (seen != raw.session) {
            seen = raw.session;
            suppress = ((++stream / 2) % 2);
            reported = mask_seen = success = failed = replayed = resets = planned = 0;
        }
        if (suppress && (raw.seq == 199 || raw.seq == 200)) {
            mask_seen |= 1u << (raw.seq - 199);
            continue;
        }
        if (raw.seq >= 997 && !reported) {
            fprintf(stderr, "shortgap stream=%u session=%u enabled=%d inject=%u mask=%u "
                    "ok=%u failed=%u steps=%u reset=%u planned=%u at=%u\\n",
                    stream, seen, filling, suppress, mask_seen, success, failed,
                    replayed, resets, planned, (unsigned)raw.seq);
            reported = 1;
        }
"""
FILL = """
        if (filling && !recover && !mode && !next_mode && !warmup && !us &&
            last && id > last + 1 && raw.session == session) {
            unsigned steps;
            int ok = fill_gap(m.input, c, last, last_seq, session, &raw, &agc, gain_hist, &steps);
            /* STUDY */
            if (!ok) {
                recover = 1;
                continue;
            }
            id = raw.id;
            last = id - 1;
            last_seq = raw.seq - 1;
        }
"""
METRICS = """replayed += steps;
            failed += !ok;
            success += ok;
            planned += ok && suppress && last_seq == 198 && raw.seq >= 201;"""


def worker(trial):
    source = SOURCE.read_text()
    changes = [
        ('#include "agc.h"', '#include "fill.h"'),
        ('    shared_ctl *c = m.ctl;', ('    shared_ctl *c = m.ctl;' +
         (SETUP if trial else '\n    const int filling = 1;'))),
        ('        if (recover || mode != next_mode ||',
         (INJECT if trial else '') + FILL.replace("/* STUDY */", METRICS if trial else '') +
         '        if (recover || mode != next_mode ||'),
    ]
    if trial:
        changes.append(('            mode = next_mode;',
                        '            resets += raw.session == session;\n            mode = next_mode;'))
    for old, new in changes:
        assert source.count(old) == 1
        source = source.replace(old, new)
    if not trial:
        assert all(term not in source for term in ("suppress", "shortgap", "models/big/gaps"))
    return source


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for trial, name in enumerate(("fill", "test")):
        (OUT / (name + ".c")).write_text(worker(trial))
