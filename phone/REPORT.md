# Earshot Phone App Verification Report (`phone/REPORT.md`)

## 1. Deliverables

- `/Users/vasu/Desktop/Earshot/phone/index.html` — Self-contained HTML/CSS/JS phone app (59,257 bytes, 0 external network requests, inline SVG icons and charts, embedded audiograms from `hearing/profiles.json` and NAL-R insertion gains from `hearing/nalr_gains.json`).
- `/Users/vasu/Desktop/Earshot/phone/PROTOCOL.md` — HTTP and RFC 6455 JSON WebSocket contract for `earshot-ctl` / `earshot-world`.
- `/Users/vasu/Desktop/Earshot/phone/mock_server.py` — Python 3 stdlib-only HTTP + RFC 6455 WebSocket server (default port `7001`, configurable via `--port`).
- `/Users/vasu/Desktop/Earshot/phone/test_ws.py` — Stdlib-only end-to-end HTTP + WebSocket verification client.
- `/Users/vasu/Desktop/Earshot/phone/screens/{mix,laws,timing,chaos,fit}.png` — Headless Chrome screenshots captured at `390x844` mobile emulation against the live mock server.

---

## 2. End-to-End HTTP + WebSocket Test Output

> Note: TCP port `7001` on `127.0.0.1` was already bound by a running `qemu-system` instance (`lsof -nP -iTCP:7001 -sTCP:LISTEN` -> `qemu-syst PID 51794`) during verification, so `mock_server.py` was started on `--port 7011` for testing and screenshot capture (default `--port` in `mock_server.py` remains `7001`).

Command run:
```bash
python3 /Users/vasu/Desktop/Earshot/phone/mock_server.py --port 7011 >/tmp/earshot_mock.log 2>&1 &
SRV_PID=$!
trap "kill $SRV_PID 2>/dev/null || true" EXIT
sleep 0.5
python3 /Users/vasu/Desktop/Earshot/phone/test_ws.py 7011
```

Observed output:
```text
[HTTP] GET / -> 200 OK (59257 bytes, 0 external network refs)
[WS] Connected to ws://127.0.0.1:7011/ws (101 Switching Protocols)
[WS] Received 4 stats frames in 0.30s: src=BIG, slack_len=20
[CMD] {"t": "set", "g_voice_db": 9} -> OK (src=BIG, preset=custom, safety=False, gr_db=0.0, profile=moderate, empathy=loss_earshot)
[CMD] {"t": "set", "g_rest_db": -12} -> OK (src=BIG, preset=custom, safety=False, gr_db=0.0, profile=moderate, empathy=loss_earshot)
[CMD] {"t": "preset", "name": "focus"} -> OK (src=BIG, preset=focus, safety=False, gr_db=0.0, profile=moderate, empathy=loss_earshot)
[CMD] {"t": "preset", "name": "cafe"} -> OK (src=BIG, preset=cafe, safety=False, gr_db=0.0, profile=moderate, empathy=loss_earshot)
[CMD] {"t": "fit", "profile": "sloping"} -> OK (src=BIG, preset=cafe, safety=False, gr_db=0.0, profile=sloping, empathy=loss_earshot)
[CMD] {"t": "empathy", "mode": "loss"} -> OK (src=BIG, preset=cafe, safety=False, gr_db=0.0, profile=sloping, empathy=loss)
[CMD] {"t": "chaos", "action": "loud_attack"} -> OK (src=BIG, preset=cafe, safety=False, gr_db=20.0, profile=sloping, empathy=loss)
      [EVENT] kind=chaos: Loudness attack (+40 dB) clamped at -6.0 dBFS
[CMD] {"t": "chaos", "action": "inject_siren"} -> OK (src=BIG, preset=cafe, safety=True, gr_db=20.0, profile=sloping, empathy=loss)
      [EVENT] kind=safety: Siren injected -> Law 2 passthrough active (2.2 s hold)
[CMD] {"t": "chaos", "action": "kill_ai"} -> OK (src=RAW, preset=cafe, safety=True, gr_db=20.0, profile=sloping, empathy=loss)
      [EVENT] kind=chaos: Kill AI (SIGKILL) -> BIG -> RAW (0 silent blocks)
[CMD] {"t": "chaos", "action": "hang_ai"} -> OK (src=SMALL, preset=cafe, safety=True, gr_db=20.0, profile=sloping, empathy=loss)
      [EVENT] kind=chaos: Hang AI (SIGSTOP 2s) -> BIG -> SMALL (0 silent blocks)
[CMD] {"t": "chaos", "action": "cpu_storm"} -> OK (src=SMALL, preset=cafe, safety=True, gr_db=20.0, profile=sloping, empathy=loss)
      [EVENT] kind=chaos: CPU storm (5s) -> ladder stepped down BIG -> SMALL
[RECOVERY] {'t': 'event', 'kind': 'restart', 'msg': '(mock) supervisor restarted earshot-ai-big; warmed 4 blocks -> BIG', 'ts': 1797010191.603}
[RESTORED] src=BIG silent_blocks=0
ALL TESTS PASSED
```

---

## 3. Headless Chrome Screenshots (`390x844`)

Captured using `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` (`--headless=new`, CDP `Emulation.setDeviceMetricsOverride` with `width=390, height=844, deviceScaleFactor=1, mobile=True`) against `mock_server.py --port 7011`, confirming `LIVE` WebSocket connection and zero horizontal overflow (`scrollWidth == 390`) on all five tabs:

- `/Users/vasu/Desktop/Earshot/phone/screens/mix.png` (`innerWidth: 390, scrollWidth: 390, conn: LIVE`)
- `/Users/vasu/Desktop/Earshot/phone/screens/laws.png` (`innerWidth: 390, scrollWidth: 390, conn: LIVE`)
- `/Users/vasu/Desktop/Earshot/phone/screens/timing.png` (`innerWidth: 390, scrollWidth: 390, conn: LIVE`)
- `/Users/vasu/Desktop/Earshot/phone/screens/chaos.png` (`innerWidth: 390, scrollWidth: 390, conn: LIVE`)
- `/Users/vasu/Desktop/Earshot/phone/screens/fit.png` (`innerWidth: 390, scrollWidth: 390, conn: LIVE`)
