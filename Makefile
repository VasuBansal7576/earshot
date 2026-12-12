SHELL := /bin/bash
PY := world/.venv/bin/python
CONFIG := PIPELINE=real SAFETY=real AI=ort
.PHONY: setup build deploy demo phone compare test gate timing endurance load classes voices guest-test
setup:
	bash qnx/prepare.sh
	@$(MAKE) build
	@if ! curl -fsS --max-time 2 http://127.0.0.1:7001/stats >/dev/null; then $(MAKE) deploy; else echo 'Existing guest services preserved. Run make deploy to replace them.'; fi
build:
	python3 models/qnx_ort/generate_shapes.py
	bash models/qnx_ort/build_qnx.sh
	python3 models/qnx_ort/prepare_production.py
	$(MAKE) -C qnx qnx $(CONFIG)
deploy:
	$(MAKE) -C qnx deploy $(CONFIG)
demo:
	./Live.command
phone:
	./Phone.command
compare:
	$(PY) bridge/comparison.py
test:
	mkdir -p core/out
	clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined tests/controller_policy.c -o core/out/controller-policy
	core/out/controller-policy
	$(PY) tests/audio_contract.py
	clang -std=c11 -O3 -Wall -Wextra tests/warning_path.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/warnings
	core/out/warnings > docs/evidence/field/warnings.log
	cat docs/evidence/field/warnings.log
	clang -O3 tests/confirmation.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/confirm
	core/out/confirm
	$(PY) tests/transitions.py
	$(PY) tests/source_trace.py
	$(PY) tests/endurance_controls.py
	$(PY) tests/live_room.py
	node tests/playout.cjs > core/out/playout.json
	$(PY) bridge/loop_delay.py --self-test
	hearing/.venv/bin/python hearing/verify_reference.py
gate: test
	@status=0; $(PY) tests/gate.py || status=$$?; $(PY) tests/publish_metrics.py || exit 1; exit $$status
guest-test:
	$(PY) qnx/guest_contract.py
	$(PY) qnx/check_protocol.py
	$(PY) tests/remote.py
	$(PY) tests/live_room.py --guest
timing:
	$(PY) qnx/timing_run.py
	qnx/kernel_trace.sh
endurance:
	@test ! -e bridge/out/endurance-field || { echo 'Archive the existing bridge/out/endurance-field directory first.'; exit 1; }
	bash qnx/secure/appliance.sh
	$(PY) qnx/cold_boot.py
	$(PY) qnx/build_record.py --record
	$(PY) qnx/endurance.py
	$(PY) qnx/verify_endurance.py
load:
	$(PY) qnx/load_sweep.py
classes:
	models/.venv/bin/python models/score_classes.py
	models/.venv/bin/python models/score_classes.py --guided
	models/.venv/bin/python models/score_classes.py --mlp
	models/.venv/bin/python models/score_classes.py --hybrid
	models/.venv/bin/python models/balanced.py
	models/.venv/bin/python models/balanced.py --live
	models/.venv/bin/python models/balanced.py --hybrid
voices:
	models/.venv/bin/python models/voice_demo.py
	models/.venv/bin/python models/voice_benchmark.py
	models/.venv/bin/python models/voice_rooms.py
.PHONY: benchmark mixer trace studio alarm
benchmark:
	$(PY) qnx/benchmark.py
mixer:
	$(PY) qnx/mixer_check.py
trace:
	$(PY) qnx/kill_trace.py
studio:
	$(PY) bridge/studio.py
.PHONY: restart detector-time output-time
output-time:
	mkdir -p core/out
	clang -std=c11 -O3 -Wall -Wextra tests/output_bench.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/output-bench
	core/out/output-bench
restart:
	$(PY) qnx/restart_check.py
alarm:
	$(PY) tests/decoys.py 982451
	$(PY) tests/alarm_route.py 982451
	$(PY) tests/alarm_route.py 982451 --unity
detector-time:
	mkdir -p core/out docs/evidence/field
	clang -O3 -Icore -o core/out/current_bench tests/time_detector.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c
	core/out/current_bench
.PHONY: portable wasm
portable:
	mkdir -p core/out
	clang -std=c11 -Wall -Wextra -Werror -O3 -ffp-contract=off tests/portable.c tests/alarm_route.c web/core.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/portable
	node tests/portable.cjs
wasm:
	$(PY) web/fixtures.py
	bash web/build.sh
	$(MAKE) portable
