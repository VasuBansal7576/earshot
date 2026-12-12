ROOT := $(abspath ..)
PIPELINE ?= stub
SAFETY ?= stub
AI ?= stub
SCENE ?= talk_with_friend
BUILD = build/$(PIPELINE)-$(SAFETY)-$(AI)
DEV_PORT := $(shell python3 dev_ports.py ssh)
ifeq ($(filter 2222 12222,$(DEV_PORT)),)
$(error No permitted development endpoint)
endif
SSH = ssh -p $(DEV_PORT) -o HostKeyAlias=[127.0.0.1]:2222 -i $(ROOT)/infra/state/ssh/guest -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$(ROOT)/infra/state/ssh/known_hosts root@127.0.0.1
SCP = scp -O -P $(DEV_PORT) -o HostKeyAlias=[127.0.0.1]:2222 -i $(ROOT)/infra/state/ssh/guest -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$(ROOT)/infra/state/ssh/known_hosts
.PHONY: qnx deploy demo stop trace-pull
qnx:
	cd $(ROOT) && . infra/env.sh && docker run --rm --platform linux/amd64 -v "$$QNX_SDP:/root/qnx800:ro" -v "$$QNX_LICENSE:/root/.qnx" -v "$(ROOT):/work" -w /work "$$QNX_HVF_IMAGE" bash -c 'source /root/qnx800/qnxsdp-env.sh >/dev/null && make -C qnx -f Makefile.guest PIPELINE=$(PIPELINE) SAFETY=$(SAFETY) AI=$(AI)'
deploy: qnx
	$(SSH) 'if [ -f /data/earshot/stop.sh ]; then /data/earshot/stop.sh || exit 1; fi; mkdir -p /data/earshot'
	$(SCP) $(BUILD)/earshot-* start.sh stop.sh workers.plms $(ROOT)/phone/index.html root@127.0.0.1:/data/earshot/
	printf 'AI_MODE=%s\nPIPELINE_MODE=%s\nSAFETY_MODE=%s\n' '$(AI)' '$(PIPELINE)' '$(SAFETY)' > $(BUILD)/runtime.conf
	$(SCP) $(BUILD)/runtime.conf root@127.0.0.1:/data/earshot/
ifeq ($(AI),ort)
	cd $(ROOT) && . infra/env.sh && cd "$$QNX_SDP/target/qnx/aarch64le" && tar -cf - usr/sbin/plms usr/sbin/plmsctrl usr/lib/libplms.so.1 | $(SSH) 'mkdir -p /data/earshot/plms && cd /data/earshot/plms && tar -xf -'
	$(SCP) $(ROOT)/models/qnx_ort/production.tar root@127.0.0.1:/data/earshot/
	$(SSH) 'cd /data/earshot && tar -xf production.tar'
endif
	$(SSH) 'chmod 755 /data/earshot/earshot-* /data/earshot/*.sh; /data/earshot/start.sh'
demo:
	$(ROOT)/world/.venv/bin/python $(ROOT)/bridge/earshot_world.py --scene $(SCENE)
stop:
	$(SSH) '/data/earshot/stop.sh'
trace-pull:
	mkdir -p logs
	$(SCP) root@127.0.0.1:/data/earshot/trace.jsonl logs/trace.jsonl
	$(SCP) root@127.0.0.1:/data/earshot/trace.jsonl.workers.jsonl logs/workers.jsonl
