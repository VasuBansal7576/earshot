"""Apply narrow build-time hooks to private copies, keeping the verified sources untouched."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "qnx/build/recovery"
SRC = ROOT / "qnx/src"


def generate(source, destination, changes):
    text = (SRC / source).read_text()
    for old, new in changes:
        if text.count(old) != 1:
            raise ValueError(f"Unexpected source in {source} at {old!r}")
        text = text.replace(old, new)
    (OUT / destination).write_text(text)


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    # Only the supervisor initializes this object. It opens the ordinary
    # prefix when observing performance. The main worker maps the tail too.
    generate("common.c", "common.c", [
        ('#include "runtime.h"', '#include "runtime.h"\n#include "journal.h"\n#include <sys/stat.h>'),
        ('    int fd = shm_open(n,', '''    int extend = wr && !strcmp(n, "/earshot-ai");
    if (extend) len = sizeof(Journal);
    int fd = shm_open(n,'''),
        ('    void *p = mmap(', '''    if (extend) {
        struct stat info;
        if (fstat(fd, &info) || info.st_size != (off_t)sizeof(Journal))
            es_die("journal size");
    }
    void *p = mmap('''),
        ('    if (mlock(p, len)', '''    if (create && extend) ((Journal *)p)->format = JOURNAL_FORMAT;
    if (extend && ((Journal *)p)->format != JOURNAL_FORMAT)
        es_die("journal format");
    if (mlock(p, len)'''),
    ])
    generate("ai_ort.c", "dynamic.c", [
        ('libai_engine_ort.so', 'libai_context.so'),
        ('static int (*engine_init)', 'float *(*main_context)(void);\nstatic int (*engine_init)'),
        (' return engine_init(dir);', ''' main_context=(float *(*)(void))dlsym(h,"continuation_state");
 if(!main_context)return -1;
 return engine_init(dir);'''),
    ])
    generate("ai.c", "worker.c", [
        ('#include "agc.h"', '#include "restore.h"\nextern float *(*main_context)(void);'),
        ('    shared_ctl *c = m.ctl;', '''    if (small) return 2;
    FILE *flag = fopen("/data/earshot/models/big/continuation", "r");
    if (!flag) es_die("continuation setting");
    int setting = fgetc(flag);
    if ((setting != '0' && setting != '1') || fgetc(flag) != EOF || ferror(flag)) return 2;
    fclose(flag);
    Journal *journal = setting == '1' ? (Journal *)(void *)m.ai : NULL;
    shared_ctl *c = m.ctl;'''),
        ('    float delta[20] = {0};', '''    const unsigned own = (unsigned)getpid();
    float *state = main_context();
    if (!state) return 2;
    int tried = 0;
    float delta[20] = {0};'''),
        ('        if (recover || mode != next_mode ||', '''        if (journal && !tried) {
            tried = 1;
            if (!next_mode && raw.seq) {
                Progress progress = {0};
                uint64_t start = es_now();
                int ok = catch_up(journal, m.input, c, own, &raw, &agc, gain_hist, state, &progress);
                fprintf(stderr, "context pid=%u ok=%d checkpoint=%llu steps=%u elapsed=%llu\\n",
                        own, ok, (unsigned long long)progress.checkpoint, progress.steps,
                        (unsigned long long)(es_now() - start));
                if (ok) {
                    id = raw.id;
                    warmup = progress.steps >= 4 ? 0 : 4 - (int)progress.steps;
                } else {
                    /* Partial replay is never published. Restart on the next input. */
                    forget(journal);
                    recover = 1;
                    continue;
                }
            } else {
                forget(journal);
            }
        }
        if (recover || mode != next_mode ||'''),
        ('            mode = next_mode;', '            if (journal) forget(journal);\n            mode = next_mode;'),
        ('        es_put(m.ai, &b);', '''        es_put(m.ai, &b);
        if (journal && !mode)
            save_page(journal, &raw, &agc, gain, state, own);'''),
    ])


if __name__ == "__main__":
    main()
