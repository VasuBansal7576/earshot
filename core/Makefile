CC = clang
AR ?= ar
CFLAGS = -std=c11 -O2 -Wall -Wextra -Werror -pedantic
CPPFLAGS = -I.
LDLIBS = -lm
export PYTHONDONTWRITEBYTECODE := 1
PYTHON ?= ../world/.venv/bin/python
MODULES = safety limiter fit ladder mixer pipeline adapter
OBJECTS = $(MODULES:%=out/%.o)
TESTS = $(MODULES:%=out/test_%)
.PHONY: all test unit evaluate sanitize heldout acceptance ai-regression clean
all: out/libearshot_core.a out/libearshot_core.dylib
out:
	mkdir -p out
out/%.o: %.c $(wildcard *.h) | out
	$(CC) $(CPPFLAGS) $(CFLAGS) -fPIC -c $< -o $@
out/adapter.o: ../qnx/include/pipeline.h ../qnx/include/safety_engine.h
out/libearshot_core.a: $(OBJECTS)
	$(AR) rcs $@ $^
out/libearshot_core.dylib: $(OBJECTS)
	$(CC) -shared $^ $(LDLIBS) -o $@
out/test_%: tests/test_%.c out/libearshot_core.a
	$(CC) $(CPPFLAGS) $(CFLAGS) $< out/libearshot_core.a $(LDLIBS) -o $@
out/bench_safety: tests/bench_safety.c out/libearshot_core.a
	$(CC) $(CPPFLAGS) $(CFLAGS) $< out/libearshot_core.a $(LDLIBS) -o $@
out/eval_bridge.dylib: tests/eval_bridge.c out/libearshot_core.a
	$(CC) $(CPPFLAGS) $(CFLAGS) -shared -fPIC $< out/libearshot_core.a $(LDLIBS) -o $@
unit: $(TESTS)
	@set -e; for t in $(TESTS); do ./$$t; done
evaluate: out/eval_bridge.dylib out/bench_safety
	$(PYTHON) tests/evaluate.py
	./out/bench_safety
sanitize:
	$(PYTHON) tests/sanitize.py
out/heldout_scenes/index.json: tests/make_heldout.py out/detector_freeze.json
	$(PYTHON) tests/make_heldout.py
heldout: out/eval_bridge.dylib out/heldout_scenes/index.json
	$(PYTHON) tests/evaluate.py --scene-root out/heldout_scenes --seed 20360107 --tag heldout --safety-only --verify-freeze out/detector_freeze.json
acceptance:
	$(PYTHON) tests/check_targets.py
ai-regression: out/libearshot_core.dylib out/eval_bridge.dylib
	$(PYTHON) tests/ai_gain_regression.py
test: unit evaluate heldout ai-regression
clean:
	rm -f out/*.o out/*.a out/*.dylib out/test_* out/bench_safety
