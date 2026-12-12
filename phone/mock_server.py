#!/usr/bin/env python3
"""Stdlib-only HTTP + RFC 6455 WebSocket mock server for the Earshot phone UI."""

import argparse
import base64
import hashlib
import json
import math
import os
import socket
import socketserver
import struct
import threading
import time
from pathlib import Path

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
HERE = Path(__file__).resolve().parent
INDEX_PATH = HERE / "index.html"

PRESETS = {
    "cafe": (6.0, -20.0),
    "street": (3.0, -24.0),
    "focus": (8.0, -60.0),
    "home": (4.0, -6.0),
    "raw": (0.0, 0.0),
}

PROFILE_ALIASES = {
    "normal_hearing": "normal",
    "sloping_hf": "sloping",
}
VALID_PROFILES = {"normal", "mild", "moderate", "sloping"}
VALID_EMPATHY = {"normal", "loss", "loss_earshot"}


def recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("EOF")
        buf.extend(chunk)
    return bytes(buf)


def ws_encode_frame(opcode: int, payload: bytes) -> bytes:
    length = len(payload)
    header = bytearray([0x80 | (opcode & 0x0F)])
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack("!H", length))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", length))
    return bytes(header) + payload


def ws_read_frame(sock: socket.socket):
    b1, b2 = recv_exact(sock, 2)
    fin = (b1 >> 7) & 1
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
    return fin, opcode, bytes(payload)


class EarshotState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.clients = []  # list of (socket, send_lock)
        self.t0 = time.time()

        self.src = "BIG"
        self.preset = "cafe"
        self.g_voice_db = 6.0
        self.g_rest_db = -20.0
        self.profile = "moderate"
        self.empathy = "loss_earshot"

        self.ceiling_dbfs = -6.0
        self.silent_blocks = 0
        self.alarms = 2
        self.last_alarm = {"type": "siren", "t": time.time() - 42.0}
        self.safety = False
        self.miss_ai = 0
        self.miss_host = 0
        self.clamped = 4

        self.slack_ms = [3.45 for _ in range(20)]
        self.safety_until = 0.0
        self.attack_until = 0.0
        self.override_src = None
        self.override_until = 0.0
        self.pending_restart_msg = None
        self.storm_active = False

    def add_client(self, sock: socket.socket) -> threading.Lock:
        send_lock = threading.Lock()
        with self.lock:
            self.clients.append((sock, send_lock))
        return send_lock

    def remove_client(self, sock: socket.socket) -> None:
        with self.lock:
            self.clients = [(s, lk) for (s, lk) in self.clients if s is not sock]

    def broadcast_json(self, obj: dict) -> None:
        frame = ws_encode_frame(0x1, json.dumps(obj, separators=(",", ":")).encode("utf-8"))
        with self.lock:
            targets = list(self.clients)
        dead = []
        for sock, send_lock in targets:
            try:
                with send_lock:
                    sock.sendall(frame)
            except OSError:
                dead.append(sock)
        for sock in dead:
            self.remove_client(sock)

    def emit_event(self, kind: str, msg: str) -> None:
        self.broadcast_json({
            "t": "event",
            "kind": kind,
            "msg": msg,
            "ts": round(time.time(), 3),
        })

    def snapshot_locked(self) -> dict:
        now = time.time()
        dt = now - self.t0

        # Resolve timed overrides
        events_to_emit = []
        if self.override_src and now >= self.override_until:
            self.override_src = None
            self.src = "BIG"
            if self.pending_restart_msg:
                events_to_emit.append(("restart", self.pending_restart_msg))
                self.pending_restart_msg = None

        if self.safety and now >= self.safety_until:
            self.safety = False
            events_to_emit.append(("safety", "Law 2 safety hold ended -> returning to AI mix"))

        in_dbfs = round(-31.0 + 3.2 * math.sin(dt * 1.9) + 1.1 * math.cos(dt * 5.3), 1)
        voice_contrib = in_dbfs + (self.g_voice_db if self.g_voice_db > -60 else -60.0)
        rest_contrib = (in_dbfs - 4.0) + (self.g_rest_db if self.g_rest_db > -60 else -60.0)
        raw_out = max(voice_contrib, rest_contrib)
        if self.safety:
            raw_out = max(raw_out, in_dbfs + 2.0)

        gr_db = 0.0
        if now < self.attack_until:
            raw_out = 14.0
            gr_db = round(raw_out - self.ceiling_dbfs, 1)
            out_dbfs = self.ceiling_dbfs
            peak_dbfs = self.ceiling_dbfs
        elif raw_out > self.ceiling_dbfs:
            gr_db = round(raw_out - self.ceiling_dbfs, 1)
            out_dbfs = self.ceiling_dbfs
            peak_dbfs = self.ceiling_dbfs
        else:
            out_dbfs = round(max(-60.0, raw_out), 1)
            peak_dbfs = round(min(self.ceiling_dbfs, out_dbfs + 3.8), 1)

        if self.override_src == "RAW":
            base_slack = 5.45
        elif self.override_src == "SMALL":
            base_slack = 1.15 if self.storm_active else 4.10
        else:
            base_slack = 3.45

        new_slack = round(base_slack + 0.18 * math.sin(dt * 4.7) + 0.08 * math.cos(dt * 11.1), 2)
        self.slack_ms = (self.slack_ms + [new_slack])[-20:]

        stats = {
            "t": "stats",
            "mock": True,
            "streaming": True,
            "src": self.override_src or self.src,
            "in_dbfs": in_dbfs,
            "out_dbfs": out_dbfs,
            "gr_db": gr_db,
            "peak_dbfs": peak_dbfs,
            "ceiling_dbfs": self.ceiling_dbfs,
            "silent_blocks": self.silent_blocks,
            "alarms": self.alarms,
            "last_alarm": self.last_alarm,
            "safety": self.safety,
            "slack_ms": list(self.slack_ms),
            "miss_ai": self.miss_ai,
            "miss_host": self.miss_host,
            "clamped": self.clamped,
            "preset": self.preset,
            "g_voice_db": self.g_voice_db,
            "g_rest_db": self.g_rest_db,
            "profile": self.profile,
            "empathy": self.empathy,
        }
        return stats, events_to_emit

    def tick(self) -> None:
        with self.lock:
            stats, pending_events = self.snapshot_locked()
        for kind, msg in pending_events:
            self.emit_event(kind, msg)
        self.broadcast_json(stats)

    def handle_command(self, cmd: dict) -> None:
        t = cmd.get("t")
        now = time.time()
        events_to_emit = []

        with self.lock:
            if t == "set":
                if isinstance(cmd.get("g_voice_db"), (int, float)):
                    self.g_voice_db = max(-60.0, min(12.0, float(cmd["g_voice_db"])))
                    self.preset = "custom"
                if isinstance(cmd.get("g_rest_db"), (int, float)):
                    self.g_rest_db = max(-60.0, min(12.0, float(cmd["g_rest_db"])))
                    self.preset = "custom"

            elif t == "preset":
                name = str(cmd.get("name", "")).lower()
                if name in PRESETS:
                    self.preset = name
                    self.g_voice_db, self.g_rest_db = PRESETS[name]

            elif t == "fit":
                prof = str(cmd.get("profile", "")).lower()
                prof = PROFILE_ALIASES.get(prof, prof)
                if prof in VALID_PROFILES:
                    self.profile = prof

            elif t == "empathy":
                mode = str(cmd.get("mode", "")).lower()
                if mode in VALID_EMPATHY:
                    self.empathy = mode

            elif t == "chaos":
                action = str(cmd.get("action", "")).lower()
                if action == "kill_ai":
                    self.override_src = "RAW"
                    self.override_until = now + 1.0
                    self.storm_active = False
                    self.miss_ai += 1
                    self.slack_ms = (self.slack_ms + [-0.45])[-20:]
                    self.pending_restart_msg = "QPLMS restarted earshot-ai-big; warmed 4 blocks -> BIG"
                    events_to_emit.append(("chaos", "Kill AI (SIGKILL) -> BIG -> RAW (0 silent blocks)"))

                elif action == "hang_ai":
                    self.override_src = "SMALL"
                    self.override_until = now + 2.0
                    self.storm_active = False
                    self.miss_ai += 1
                    self.slack_ms = (self.slack_ms + [-0.30])[-20:]
                    self.pending_restart_msg = "AI resumed after 2.0 s SIGSTOP hang -> BIG"
                    events_to_emit.append(("chaos", "Hang AI (SIGSTOP 2s) -> BIG -> SMALL (0 silent blocks)"))

                elif action == "cpu_storm":
                    self.override_src = "SMALL"
                    self.override_until = now + 5.0
                    self.storm_active = True
                    self.pending_restart_msg = "CPU storm cleared -> ladder restored SMALL -> BIG"
                    events_to_emit.append(("chaos", "CPU storm (5s) -> ladder stepped down BIG -> SMALL"))

                elif action == "loud_attack":
                    self.attack_until = now + 0.6
                    self.clamped += 1
                    events_to_emit.append(("chaos", f"Loudness attack (+40 dB) clamped at {self.ceiling_dbfs:.1f} dBFS"))

                elif action == "inject_siren":
                    self.safety = True
                    self.safety_until = now + 2.2
                    self.alarms += 1
                    self.last_alarm = {"type": "siren", "t": round(now, 2)}
                    events_to_emit.append(("safety", "Siren injected -> Law 2 passthrough active (2.2 s hold)"))

            stats, more_events = self.snapshot_locked()
            events_to_emit.extend(more_events)

        for kind, msg in events_to_emit:
            self.emit_event(kind, msg)
        self.broadcast_json(stats)


STATE = EarshotState()


class MockHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        sock = self.request
        sock.settimeout(30.0)
        try:
            raw = b""
            while b"\r\n\r\n" not in raw:
                chunk = sock.recv(4096)
                if not chunk:
                    return
                raw += chunk
                if len(raw) > 16384:
                    return
        except OSError:
            return

        head_bytes, _ = raw.split(b"\r\n\r\n", 1)
        lines = head_bytes.decode("latin1").split("\r\n")
        if not lines:
            return
        parts = lines[0].split(" ")
        if len(parts) < 2:
            return
        method, path = parts[0].upper(), parts[1].split("?", 1)[0]

        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        if path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
            key = headers.get("sec-websocket-key", "")
            if not key:
                sock.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")
                return
            accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
            resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
            ).encode("ascii")
            sock.sendall(resp)
            self.serve_ws(sock)
            return

        if method == "GET" and path in ("/", "/index.html"):
            body = INDEX_PATH.read_bytes()
            resp = (
                "HTTP/1.1 200 OK\r\n"
                "Content-Type: text/html; charset=utf-8\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Cache-Control: no-store\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii") + body
            sock.sendall(resp)
            return

        body = b"Not Found\n"
        resp = (
            "HTTP/1.1 404 Not Found\r\n"
            "Content-Type: text/plain\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii") + body
        sock.sendall(resp)

    def serve_ws(self, sock: socket.socket) -> None:
        sock.settimeout(None)
        send_lock = STATE.add_client(sock)
        # Immediately push current stats + ready event to this client
        with STATE.lock:
            stats, _ = STATE.snapshot_locked()
        try:
            with send_lock:
                sock.sendall(ws_encode_frame(0x1, json.dumps(stats, separators=(",", ":")).encode("utf-8")))
            while True:
                _, opcode, payload = ws_read_frame(sock)
                if opcode == 0x8:  # close
                    with send_lock:
                        sock.sendall(ws_encode_frame(0x8, b""))
                    break
                elif opcode == 0x9:  # ping
                    with send_lock:
                        sock.sendall(ws_encode_frame(0xA, payload))
                elif opcode == 0x1:  # text
                    try:
                        cmd = json.loads(payload.decode("utf-8"))
                        if isinstance(cmd, dict):
                            STATE.handle_command(cmd)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        pass
        except (ConnectionError, OSError):
            pass
        finally:
            STATE.remove_client(sock)


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def stats_loop(stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        STATE.tick()
        stop_event.wait(0.1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Earshot phone UI mock HTTP + WebSocket server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=7001, help="Port (default: 7001)")
    args = parser.parse_args()

    stop_event = threading.Event()
    ticker = threading.Thread(target=stats_loop, args=(stop_event,), daemon=True)
    ticker.start()

    with ReusableThreadingTCPServer((args.host, args.port), MockHandler) as httpd:
        print(f"Earshot mock server listening on http://{args.host}:{args.port} (ws://{args.host}:{args.port}/ws)", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop_event.set()


if __name__ == "__main__":
    main()
