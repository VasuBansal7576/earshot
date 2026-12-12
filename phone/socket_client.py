"""Shared, dependency-free RFC 6455 client for Earshot controller tests."""
import base64
import hashlib
import json
import os
import socket
import struct
import time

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
        if length>65536:
            raise ConnectionError("Oversize controller frame")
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
        # The controller can send its first stats frame in the same
        # packet. Consume exactly the HTTP header, never part of a frame.
        if len(raw)>8192:
            sock.close()
            raise ConnectionError("Oversize handshake")
        raw += recv_exact(sock, 1)
    head = raw.split(b"\r\n\r\n", 1)[0].decode("latin1")
    assert "101 Switching Protocols" in head, f"Handshake failed: {head}"
    expected_accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
    assert expected_accept in head, "Invalid Sec-WebSocket-Accept"
    return sock


def wait_for(sock: socket.socket, pred, timeout: float = 3.0):
    deadline = time.monotonic() + timeout
    seen = []
    while time.monotonic() < deadline:
        msg = ws_recv_json(sock, timeout=max(0.1, deadline - time.monotonic()))
        seen.append(msg)
        if pred(msg):
            return msg, seen
    raise AssertionError(f"Timed out waiting for predicate; last msgs={seen[-3:]}")
