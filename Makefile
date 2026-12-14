SHELL := /bin/bash
.DEFAULT_GOAL := offline
PY := world/.venv/bin/python
CONFIG := PIPELINE=real SAFETY=real AI=ort
.PHONY: setup build deploy demo phone compare test gate timing endurance load classes voices guest-test
.PHONY: contract audit qualify qualify-cached evaluation-inputs offline doctor
doctor:
	python3 infra/foundation.py
offline:
	$(PY) web/offline.py
	$(PY) web/offline.py --check
qualify:
	python3 qnx/qualify.py --run
qualify-cached:
	python3 qnx/qualify.py --cached-inputs --run
audit:
	@if test -x $(PY); then $(PY) tests/audit.py; else uv run --no-project --python 3.11 --with numpy==2.4.6 --with soundfile==0.14.0 tests/audit.py; fi
setup:
	bash qnx/prepare.sh
	@$(MAKE) build
	@if $(PY) qnx/dev_ports.py ready; then echo 'Existing guest services preserved. Run make deploy to replace them.'; \
	elif [ "$$?" = 3 ]; then $(MAKE) deploy; else exit 1; fi
build:
	python3 models/qnx_ort/generate_shapes.py
	bash models/qnx_ort/build_qnx.sh
	python3 models/qnx_ort/prepare_production.py
	$(MAKE) -C qnx qnx $(CONFIG)
	$(MAKE) front-guest
	$(MAKE) conversation-guest
	$(MAKE) follow-guest
deploy:
	$(MAKE) -C qnx deploy $(CONFIG)
demo:
	./Live.command
.PHONY: arm-build arm-demo arm-test
arm-build:
	models/.venv/bin/python models/c_infer/export_weights.py
	bash models/c_infer/accelerate/build.sh guest
arm-demo:
	./Arm.command
arm-test:
	$(PY) tests/arm_routes.py
	node tests/arm_session.cjs --guest
.PHONY: catchup-build catchup-demo catchup-natural
catchup-build:
	bash recovery/gaps/build.sh guest
catchup-demo:
	./Arm.command --catch-up
catchup-natural:
	$(PY) recovery/gaps/natural.py --run
.PHONY: recovery-check recovery-build recovery-pilot
recovery-check:
	bash recovery/build.sh controls
	$(PY) recovery/controls.py
	$(PY) recovery/evidence.py --check
	$(PY) recovery/player.py --check
recovery-build:
	bash recovery/build.sh model
	bash recovery/build.sh guest
recovery-pilot:
	$(PY) recovery/capture.py pilot
phone:
	./Phone.command
.PHONY: empathy compare-long
SCENE ?= cafe
TAKE ?= 1
compare:
	$(PY) bridge/comparison.py --play --scene "$(SCENE)" --take "$(TAKE)"
compare-long:
	$(PY) bridge/comparison.py --play --long --scene "$(SCENE)"
empathy:
	$(PY) qnx/hearing_trial.py --only empathy
	hearing/.venv/bin/python hearing/empathy_qnx.py --workers 2
	$(PY) bridge/comparison.py --long --check
contract:
	mkdir -p core/out
	clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined tests/controller_policy.c -o core/out/controller-policy
	core/out/controller-policy
	$(PY) tests/audio_contract.py
	clang -std=c11 -O3 -Wall -Wextra tests/warning_path.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/warnings
	core/out/warnings > docs/evidence/field/warnings.log
	cat docs/evidence/field/warnings.log
test: contract
	python3 tests/foundation.py
	python3 -I -S tests/gallery_checks.py
	$(PY) tests/qualification.py
	$(PY) tests/lesson_evidence.py
	clang -O3 tests/confirmation.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/confirm
	core/out/confirm
	$(PY) tests/transitions.py
	$(PY) tests/source_trace.py
	$(PY) tests/transport.py
	clang -O2 -std=c11 -Wall -Wextra -Werror tests/frame_clock.c -o core/out/frame-clock
	core/out/frame-clock
	$(PY) tests/endurance_controls.py
	$(PY) tests/deferred_trace.py
	$(PY) tests/timing.py
	$(PY) tests/live_room.py
	$(PY) tests/find_api.py
	$(PY) tests/phone_link.py
	$(PY) tests/table_api.py
	$(PY) tests/kitchen_api.py
	node tests/kitchen_controls.cjs
	node tests/kitchen_capture.cjs
	$(PY) tests/phrase_trace.py
	$(PY) tests/arm_routes.py
	$(PY) world/recordings/second/tests.py
	$(PY) tests/conversation.py
	$(PY) web/meeting_lines.py
	$(PY) bridge/comparison.py --check
	$(PY) tests/turn_api.py
	node tests/playout.cjs > core/out/playout.json
	node tests/reserve.cjs --controls
	node tests/focus_mix.cjs
	node tests/repeat.cjs
	node tests/ab.cjs
	$(PY) tests/rejoin.py
	node tests/restart.cjs
	node tests/loop_core.cjs
	bash direction/build.sh host
	node tests/front_core.cjs
	$(PY) tests/meter_scores.py --check
	$(PY) tests/shortcut_scores.py --check
	$(PY) tests/voice_evidence.py
	$(PY) tests/direction_evidence.py --player
	$(PY) tests/turn_evidence.py
	$(PY) tests/site_links.py
	$(PY) web/studio_pack.py --check
	$(PY) world/recipes.py --check
	$(PY) bridge/loop_delay.py --self-test
	hearing/.venv/bin/python hearing/verify_reference.py
gate: test
	@status=0; $(PY) tests/gate.py || status=$$?; $(PY) tests/publish_metrics.py || exit 1; $(PY) web/offline.py || exit 1; exit $$status
guest-test:
	$(PY) qnx/guest_contract.py
	$(PY) qnx/check_protocol.py
	$(PY) tests/remote.py --comparison
	$(PY) tests/live_room.py --guest
timing:
	$(PY) qnx/timing_run.py
	$(PY) qnx/timing_archive.py --publish
	qnx/kernel_trace.sh
endurance:
	caffeinate -i $(PY) qnx/local_soak.py
load:
	$(PY) qnx/load_sweep.py
evaluation-inputs:
	uv pip install --python models/.venv/bin/python -r models/requirements-quality.lock.txt
	uv pip check --python models/.venv/bin/python
	models/.venv/bin/python models/app_inputs.py --evaluation
	@test -s models/out/big20.onnx || models/.venv/bin/python models/export_onnx.py --models big20 --checkpoint best
classes: evaluation-inputs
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
.PHONY: benchmark mixer trace studio alarm fitting network sound
sound:
	bash qnx/audio/build_guest.sh
	bash qnx/audio/build_host.sh
	$(PY) qnx/audio/backend.py
	$(PY) qnx/audio/evaluate.py
network:
	$(PY) qnx/prime_trial.py
	$(PY) qnx/buffer_trial.py
fitting:
	hearing/.venv/bin/python hearing/verify_reference.py
	bash qnx/build_fit_probe.sh
	hearing/.venv/bin/python hearing/fit_curves.py
	$(PY) qnx/fitting_probe.py
benchmark:
	$(PY) qnx/benchmark.py
mixer:
	$(PY) qnx/mixer_check.py
trace:
	$(PY) qnx/low_delay.py $(PY) qnx/kill_trace.py --lesson --word
.PHONY: word
word:
	$(PY) web/word/card.py --selected --open
.PHONY: lesson
lesson:
	python3 qnx/lesson.py
	python3 qnx/lesson.py --take pause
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
.PHONY: portable wasm browser-ai parity
.PHONY: front front-guest front-study
.PHONY: follow-guest follow-check follow-study
follow-guest:
	bash direction/talker/build.sh guest
follow-check:
	bash direction/talker/build.sh host
	models/.venv/bin/python direction/talker/compare.py
	$(PY) tests/turn_api.py
follow-study: evaluation-inputs front-guest follow-guest follow-check
	bash direction/build.sh host
	models/.venv/bin/python direction/turn_bench.py test
	$(PY) direction/turn_results.py
	models/.venv/bin/python direction/turn_examples.py
	$(PY) direction/turn_record.py
	$(PY) web/turn.py
	$(PY) direction/turn_results.py --check
	$(PY) web/turn.py --check
	$(PY) tests/turn_evidence.py
front-guest:
	bash direction/build.sh guest
.PHONY: table-study table-check
table-study: front-guest
	$(PY) direction/table/assets.py --check
	$(PY) direction/table/capture.py --record
	$(PY) direction/table/report.py --raw
table-check:
	$(PY) direction/table/report.py --controls
	$(PY) direction/table/report.py --check
.PHONY: conversation-guest conversation-study
conversation-guest:
	bash direction/conversation/build.sh guest
conversation-study: evaluation-inputs conversation-guest
	@test ! -e docs/evidence/field/conversation.json || { echo "Existing conversation results preserved. Use a fresh measurement directory."; exit 1; }
	bash direction/conversation/build.sh host
	$(PY) direction/conversation/guest_pair.py
	@test -s direction/out/challenge/manifest.json && test -s direction/out/challenge/stereo.npy || models/.venv/bin/python direction/scenes.py challenge
	$(PY) direction/conversation/measure.py angle
	$(PY) direction/conversation/measure.py capture
	hearing/.venv/bin/python direction/conversation/score_clips.py
	$(PY) direction/conversation/results.py --publish
	$(PY) web/conversation.py --publish
	$(PY) web/conversation_trace.py --publish
.PHONY: passing-study passing-check
passing-study:
	@test -s docs/evidence/field/conversation.json && test -d direction/out/conversation || { echo "Keep the raw captures from make conversation-study first."; exit 1; }
	@test ! -e docs/evidence/field/without-siren/summary.json || { echo "Existing results preserved. Use a separate working copy for a new measurement."; exit 1; }
	$(PY) direction/conversation/subtract.py prepare
	$(PY) direction/conversation/subtract.py record
	hearing/.venv/bin/python direction/conversation/score_control.py --workers 2
	$(PY) direction/conversation/report_control.py --publish
	$(PY) web/passing.py --publish
	$(PY) web/openings.py --publish
	$(MAKE) passing-check
passing-check:
	$(PY) tests/without_siren.py --records
	$(PY) web/passing.py
	$(PY) web/openings.py

.PHONY: readers-prepare readers-study readers-check
readers-prepare:
	$(PY) world/recordings/readers/study.py prepare
readers-study: readers-prepare
	@test ! -e docs/evidence/field/readers/summary.json || { echo "Keep existing results and use a separate checkout."; exit 1; }
	$(PY) world/recordings/readers/study.py record
	$(PY) world/recordings/readers/check.py --publish
	$(MAKE) readers-check
readers-check:
	$(PY) world/recordings/readers/check.py

.PHONY: lookup-build lookup-study lookup-check
lookup-build:
	bash captions/build.sh --fetch
lookup-study:
	@test ! -e docs/evidence/field/words/lookup.json || { echo "Use a separate checkout to keep recorded results." ; exit 1; }
	$(PY) tests/words.py --guest
	$(PY) captions/study.py --sources
	$(PY) captions/study.py --record
	$(PY) captions/study.py --publish
	$(PY) web/word_lookup.py --publish
	$(MAKE) lookup-check
lookup-check:
	$(PY) tests/find_api.py
	$(PY) tests/words.py
	$(PY) captions/study.py --check
	$(PY) web/word_lookup.py --check
.PHONY: kitchen-study kitchen-check
kitchen-study:
	@test ! -e docs/evidence/field/kitchen/summary.json || { echo "Existing results preserved. Use a separate working copy for a new measurement."; exit 1; }
	$(PY) web/kitchen/study.py prepare
	$(PY) web/kitchen/study.py record
	$(PY) web/kitchen/report.py publish
	$(PY) web/kitchen/after.py publish
	$(MAKE) kitchen-check
kitchen-check:
	node tests/kitchen_controls.cjs
	node tests/kitchen_capture.cjs
	$(PY) tests/kitchen_api.py
	$(PY) web/kitchen/report.py controls
	$(PY) web/kitchen/report.py check
	$(PY) web/kitchen/after.py check
front:
	bash direction/build.sh host
	bash direction/build.sh browser
front-study: evaluation-inputs front-guest
	bash direction/build.sh host
	models/.venv/bin/python direction/scenes.py challenge
	$(PY) direction/reference.py
	$(PY) direction/challenge.py
	$(PY) direction/listen.py
	hearing/.venv/bin/python direction/listening_score.py
	$(PY) web/front.py
	$(PY) tests/direction_evidence.py
	$(PY) bridge/scene_previews.py
.PHONY: browser-deps browser-test browser-guest meters faders meeting
browser-deps:
	npm ci --prefix tests --ignore-scripts --no-fund --no-audit
browser-test: browser-deps
	$(PY) tests/browser.py
browser-guest: browser-deps
	$(PY) tests/browser.py --guest
.PHONY: accessibility engines
accessibility: browser-deps
	$(PY) tests/browser.py --only accessibility
engines: browser-deps
	PLAYWRIGHT_BROWSERS_PATH="$(CURDIR)/out/testing-browsers" node tests/node_modules/playwright-core/cli.js install firefox webkit
	PLAYWRIGHT_BROWSERS_PATH="$(CURDIR)/out/testing-browsers" $(PY) tests/browser.py --only engines
meters: evaluation-inputs
	@test ! -e docs/evidence/field/meter_frames.jsonl || { echo "Existing meter measurements preserved. Use a fresh evaluation directory."; exit 1; }
	models/.venv/bin/python models/meter_set.py
	$(PY) qnx/meter_trial.py
	$(PY) tests/meter_scores.py
	models/.venv/bin/python phone/rank.py --write
	models/.venv/bin/python models/meter_set.py --challenge
	$(PY) qnx/meter_trial.py --challenge
	$(PY) tests/shortcut_scores.py
faders: evaluation-inputs
	@test ! -e docs/evidence/field/faders.json && test ! -e docs/evidence/field/presets.json || { echo "Use a fresh measurement directory. Existing results preserved."; exit 1; }
	models/.venv/bin/python models/meter_set.py --faders
	$(PY) qnx/fader_trial.py --presets
	$(PY) qnx/fader_trial.py
	$(PY) qnx/fader_scores.py --publish
	$(PY) web/preset_examples.py --publish
meeting:
	$(PY) world/meeting.py
	$(PY) qnx/meeting_trial.py
	$(PY) bridge/scene_previews.py
parity: evaluation-inputs reference-audio
	$(PY) qnx/parity.py
	models/.venv/bin/python models/bank_parity.py
.PHONY: reference-audio
reference-audio:
	@test -s models/out/input_mix.wav || models/.venv/bin/python models/make_audio.py --prepare-only
	models/.venv/bin/python models/generate_ref_vectors.py
	models/.venv/bin/python models/long_reference.py
.PHONY: browser-studio
browser-studio:
	models/.venv/bin/python models/c_infer/export_weights.py big5
	python3 -B web/stems/layout.py
	bash web/stems/build.sh
	node web/stems/render.cjs --controls
	$(PY) web/stems/study.py --controls
	$(PY) web/remix/build.py --build
	node tests/mix_snapshot.cjs

browser-ai:
	python3 web/voice_layout.py
	bash web/build_voice.sh
	node tests/voice_wasm.cjs
	node tests/focus_mix.cjs
portable:
	mkdir -p core/out
	clang -std=c11 -Wall -Wextra -Werror -O3 -ffp-contract=off tests/portable.c tests/alarm_route.c web/core.c qnx/src/extended_adapter.c core/{safety,limiter,fit,ladder,mixer,pipeline}.c -o core/out/portable
	node tests/portable.cjs
wasm:
	$(PY) web/fixtures.py
	bash web/build.sh
	$(MAKE) portable
