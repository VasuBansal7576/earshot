#!/usr/bin/env python3
"""End-to-end stdlib HTTP + WebSocket test client for Earshot phone/mock_server.py."""

import base64
import hashlib
import json
import os
import re
import socket
import struct
import sys
import time
import urllib.request

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("EOF")
        buf.extend(chunk)
    return bytes(buf)


def ws_send_text(sock: socket.socket, text: str) -> None:
    payload = text.encode("utf-8")
    mask = os.urandom(4)
    header = bytearray([0x81])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    header.extend(mask)
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def ws_recv_json(sock: socket.socket, timeout: float = 3.0) -> dict:
    sock.settimeout(timeout)
    while True:
        b1, b2 = recv_exact(sock, 2)
        opcode = b1 & 0x0F
        masked = (b2 >> 7) & 1
        length = b2 & 0x7F
        if length == 126:
            (length,) = struct.unpack("!H", recv_exact(sock, 2))
        elif length == 127:
            (length,) = struct.unpack("!Q", recv_exact(sock, 8))
        mask = recv_exact(sock, 4) if masked else b""
        payload = bytearray(recv_exact(sock, length))
        if masked:
            for i in range(length):
                payload[i] ^= mask[i & 3]
        if opcode == 0x1:
            return json.loads(payload.decode("utf-8"))
        elif opcode == 0x8:
            raise ConnectionError("Server closed WS")


def ws_connect(host: str, port: int) -> socket.socket:
    sock = socket.create_connection((host, port), timeout=5.0)
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    req = (
        f"GET /ws HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Upgrade: websocket\r\n"
        f"Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\n\r\n"
    ).encode("ascii")
    sock.sendall(req)
    raw = b""
    while b"\r\n\r\n" not in raw:
        raw += sock.recv(4096)
    head = raw.split(b"\r\n\r\n", 1)[0].decode("latin1")
    assert "101 Switching Protocols" in head, f"Handshake failed: {head}"
    expected_accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
    assert expected_accept in head, "Invalid Sec-WebSocket-Accept"
    return sock


def wait_for(sock: socket.socket, pred, timeout: float = 3.0):
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        msg = ws_recv_json(sock, timeout=max(0.1, deadline - time.time()))
        seen.append(msg)
        if pred(msg):
            return msg, seen
    raise AssertionError(f"Timed out waiting for predicate; last msgs={seen[-3:]}")


def main() -> int:
    host = "127.0.0.1"
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 7001

    # 1. HTTP GET /
    with urllib.request.urlopen(f"http://{host}:{port}/", timeout=5.0) as resp:
        html = resp.read().decode("utf-8")
        assert resp.status == 200
        assert "<title>Earshot</title>" in html
        ext_urls = re.findall(r"""(?:src|href)\s*=\s*["']https?://""", html, re.I)
        assert not ext_urls, f"Found external URLs: {ext_urls}"
        print(f"[HTTP] GET / -> 200 OK ({len(html)} bytes, 0 external network refs)")

    # 2. WebSocket handshake + initial 10 Hz stats stream
    sock = ws_connect(host, port)
    print(f"[WS] Connected to ws://{host}:{port}/ws (101 Switching Protocols)")

    stats_frames = []
    t0 = time.time()
    while len(stats_frames) < 4:
        m = ws_recv_json(sock)
        if m.get("t") == "stats":
            stats_frames.append(m)
    dt = time.time() - t0
    print(f"[WS] Received {len(stats_frames)} stats frames in {dt:.2f}s: src={stats_frames[-1]['src']}, slack_len={len(stats_frames[-1]['slack_ms'])}")

    # 3. Send each command and confirm reply
    tests = [
        ({"t": "set", "g_voice_db": 9}, lambda m: m.get("t") == "stats" and m.get("g_voice_db") == 9.0),
        ({"t": "set", "g_rest_db": -12}, lambda m: m.get("t") == "stats" and m.get("g_rest_db") == -12.0),
        ({"t": "preset", "name": "focus"}, lambda m: m.get("t") == "stats" and m.get("preset") == "focus" and m.get("g_voice_db") == 8.0 and m.get("g_rest_db") == -60.0),
        ({"t": "preset", "name": "cafe"}, lambda m: m.get("t") == "stats" and m.get("preset") == "cafe" and m.get("g_voice_db") == 6.0 and m.get("g_rest_db") == -20.0),
        ({"t": "fit", "profile": "sloping"}, lambda m: m.get("t") == "stats" and m.get("profile") == "sloping"),
        ({"t": "empathy", "mode": "loss"}, lambda m: m.get("t") == "stats" and m.get("empathy") == "loss"),
        ({"t": "chaos", "action": "loud_attack"}, lambda m: m.get("t") == "stats" and m.get("gr_db", 0) > 10.0 and m.get("peak_dbfs", 0) <= m.get("ceiling_dbfs", -6.0)),
        ({"t": "chaos", "action": "inject_siren"}, lambda m: m.get("t") == "stats" and m.get("safety") is True and m.get("last_alarm", {}).get("type") == "siren"),
        ({"t": "chaos", "action": "kill_ai"}, lambda m: m.get("t") == "stats" and m.get("src") == "RAW" and m.get("silent_blocks") == 0),
        ({"t": "chaos", "action": "hang_ai"}, lambda m: m.get("t") == "stats" and m.get("src") == "SMALL" and m.get("silent_blocks") == 0),
        ({"t": "chaos", "action": "cpu_storm"}, lambda m: m.get("t") == "stats" and m.get("src") == "SMALL"),
    ]

    for cmd, pred in tests:
        ws_send_text(sock, json.dumps(cmd))
        matched, seen = wait_for(sock, pred, timeout=3.0)
        ev_msgs = [m for m in seen if m.get("t") == "event"]
        print(f"[CMD] {json.dumps(cmd)} -> OK (src={matched.get('src')}, preset={matched.get('preset')}, safety={matched.get('safety')}, gr_db={matched.get('gr_db')}, profile={matched.get('profile')}, empathy={matched.get('empathy')})")
        for ev in ev_msgs:
            print(f"      [EVENT] kind={ev.get('kind')}: {ev.get('msg')}")

    # Verify kill_ai / cpu_storm recovery event + return to BIG
    # Trigger a quick kill_ai and wait up to 2.0s for restart event
    ws_send_text(sock, json.dumps({"t": "chaos", "action": "kill_ai"}))
    ev, _ = wait_for(sock, lambda m: m.get("t") == "event" and m.get("kind") == "restart", timeout=2.5)
    print(f"[RECOVERY] {ev}")
    big_msg, _ = wait_for(sock, lambda m: m.get("t") == "stats" and m.get("src") == "BIG", timeout=2.0)
    print(f"[RESTORED] src={big_msg['src']} silent_blocks={big_msg['silent_blocks']}")

    sock.close()
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
