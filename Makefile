SHELL := /bin/bash
PY := world/.venv/bin/python
CONFIG := PIPELINE=real SAFETY=real AI=ort
.PHONY: setup build deploy demo phone compare test gate timing endurance load classes voices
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
	./Listen.command
phone:
	./Phone.command
compare:
	$(PY) bridge/comparison.py
test:
	$(PY) tests/audio_contract.py
	$(PY) tests/transitions.py
	$(PY) tests/source_trace.py
	$(PY) bridge/loop_delay.py --self-test
	hearing/.venv/bin/python hearing/verify_reference.py
gate: test
	@status=0; $(PY) tests/gate.py || status=$$?; $(PY) tests/publish_metrics.py || exit 1; exit $$status
timing:
	$(PY) qnx/timing_run.py
	qnx/kernel_trace.sh
endurance:
	@test ! -e bridge/out/endurance || { echo 'Archive the existing bridge/out/endurance directory first.'; exit 1; }
	bash qnx/secure/appliance.sh
	$(PY) qnx/cold_boot.py
	$(PY) qnx/endurance.py
	$(PY) qnx/verify_endurance.py
load:
	$(PY) qnx/load_sweep.py
classes:
	models/.venv/bin/python models/score_classes.py
	models/.venv/bin/python models/score_classes.py --guided
	models/.venv/bin/python models/score_classes.py --mlp
	models/.venv/bin/python models/balanced.py
	models/.venv/bin/python models/balanced.py --live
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
alarm:
	$(PY) tests/alarm_route.py
