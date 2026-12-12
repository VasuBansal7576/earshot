"""Exercise the invitation and authenticated phone on loopback only."""

import asyncio
import sys
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from aiohttp import (
    ClientError,
    ClientSession,
    CookieJar,
    WSMsgType,
    WSServerHandshakeError,
    web,
)
from aiohttp.test_utils import TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import live
import pairing
from listening_room import Room

import phone

LOOP = "127.0.0.1"


@contextmanager
def loopback():
    with patch.object(phone, "address", return_value=LOOP):
        yield


@asynccontextmanager
async def fixture(guest=False, *, periodic=True):
    """Only the --guest browser variant may reach the real QNX service."""
    with loopback():
        if guest:
            yield
            return
        state = {
            "t": "stats",
            "engine": "onnxruntime",
            "pipeline": "core_real",
            "safety_engine": "core_real",
            "high_res_timer": 1,
            "src": "BIG",
            "streaming": 0,
            "source_sessions": 7,
            "ai_pid": 101,
            "ai_ready_pid": 101,
            "small_pid": 51,
            "small_ready_pid": 51,
            "stopped_pid": 0,
            "action_serial": 0,
            "preset": "cafe",
            "profile": "normal",
            "empathy": "normal",
            "g_voice_db": 6,
            "g_rest_db": -20,
            "tracks": 0,
            "horn": 0,
            "gains": [6 if i == 17 else -20 for i in range(20)],
            "meter": [-120] * 20,
            "meter_mask": 0,
            "safety_missing": 0,
            "intervals_over_12ms": 0,
            "restarts": 0,
            "levels": [-120] * 20,
            "tracks_active": 0,
            "source_blocks": 1700,
            "blocks": 1700,
            "slack_ms": [5.9, 5.6, 5.92],
            "in_dbfs": -30.5,
            "out_dbfs": -20.2,
            "peak_dbfs": -16,
            "gr_db": 0,
            "ceiling_dbfs": -6,
            "tx_drops": 0,
            "silent_blocks": 0,
            "host_repeats": 0,
            "worst_interval_ms": 6.4,
        }
        requests = []
        peers = set()

        async def controller(req):
            return web.Response(body=(ROOT / "phone/index.html").read_bytes(), content_type="text/html")

        async def stats(req):
            return web.json_response(state)

        async def channel(req):
            socket = web.WebSocketResponse()
            await socket.prepare(req)
            peers.add(socket)

            async def heartbeat():
                while not socket.closed:
                    await asyncio.sleep(0.4)
                    if not socket.closed:
                        await socket.send_json(state)

            timer = asyncio.create_task(heartbeat()) if periodic else None
            try:
                await socket.send_json(state)
                async for msg in socket:
                    assert msg.type == WSMsgType.TEXT
                    change = msg.json()
                    requests.append(change)
                    if change["t"] == "preset":
                        assert change["name"] == "cafe"
                        state["preset"] = "cafe"
                        state["g_voice_db"] = state["gains"][17] = 6
                    if change["t"] == "set" and "g_voice_db" in change:
                        state["preset"] = "custom"
                        state["g_voice_db"] = state["gains"][17] = change["g_voice_db"]
                    for dest in list(peers):
                        if not dest.closed:
                            await dest.send_json(state)
            finally:
                if timer:
                    timer.cancel()
                    await asyncio.gather(timer, return_exceptions=True)
                peers.discard(socket)
            return socket

        app = web.Application()
        app.router.add_get("/", controller)
        app.router.add_get("/stats", stats)
        app.router.add_get("/ws", channel)
        async with TestServer(app, host=LOOP) as server:
            endpoint = str(server.make_url("")).rstrip("/")
            with (
                patch.object(phone, "GUEST", endpoint),
                patch.object(live.Guest.NORMAL, "control", endpoint),
            ):
                yield requests


async def refused(client, path, origin, want):
    try:
        async with client.ws_connect(path, origin=origin):
            raise AssertionError("Unexpected connection")
    except WSServerHandshakeError as exc:
        assert exc.status == want, (exc.status, want)


async def disconnected(client, url):
    for _ in range(60):
        try:
            async with client.get(url, timeout=0.2):
                pass
        except ClientError:
            # A closing keep-alive connection may fail once while the listener
            # still accepts new connections. Require a fresh refusal too.
            async with ClientSession() as probe:
                try:
                    async with probe.get(url, timeout=0.3):
                        pass
                except ClientError:
                    return
                except TimeoutError:
                    pass
        except TimeoutError:
            pass
        await asyncio.sleep(0.03)
    raise AssertionError("Listener outlived its owner")


async def pair(client, origin):
    mac = await client.ws_connect(origin + "/pair", origin=origin)
    await mac.send_str("invite")
    invitation = await mac.receive_json(timeout=2)
    assert invitation["state"] == "invite", invitation.get("state")
    url = invitation["url"]
    assert urlsplit(url).hostname == LOOP
    assert invitation["code"] == pairing.code(url)
    async with client.get(url) as page:
        cookie = page.cookies["earshot_pair"]
        assert cookie["httponly"] and cookie["samesite"] == "Strict"
        assert cookie["path"] == urlsplit(url).path and 0 < int(cookie["max-age"]) <= 600
    return mac, url, "http://" + urlsplit(url).netloc


async def wait_for_state(ws, state):
    reply = await ws.receive_json(timeout=4)
    assert reply["state"] == state, reply["state"]
    return reply


async def approve(client, mac, url, remote):
    async with client.ws_connect(url + "join", origin=remote) as incoming:
        code = await incoming.receive_json(timeout=2)
        confirm = await wait_for_state(mac, "confirm")
        assert confirm["code"] == code["code"]
        await mac.send_str("allow " + confirm["ticket"])
        await wait_for_state(mac, "allowed")
        return remote + (await incoming.receive_json(timeout=2))["path"]


async def test():
    for host in ["0.0.0.0", "::1", "192.0.2.4", "169.254.1.1", "224.1.2.3", "example.invalid"]:
        try:
            phone.private(host)
        except ValueError:
            continue
        raise AssertionError("Accepted an unrelated interface")
    room = Room()
    async with (
        fixture(periodic=False) as sent,
        TestServer(room.application(), host=LOOP) as server,
        ClientSession(cookie_jar=CookieJar(unsafe=True)) as client,
    ):
        origin = str(server.make_url("")).rstrip("/")
        room.authority = urlsplit(origin).netloc
        main = origin + "/pair"
        await refused(client, main, "http://example.invalid", 403)
        await refused(client, main + "?start=1", origin, 400)
        async with client.ws_connect(main, origin=origin) as probe:
            await probe.send_str("open")
            assert (await probe.receive()).type == WSMsgType.CLOSE
            assert room.sharing is None
        async with room.busy, client.ws_connect(main, origin=origin) as probe:
            await probe.send_str("invite")
            await wait_for_state(probe, "busy")
            assert room.sharing is None
        with patch.object(phone, "address", return_value="0.0.0.0"):
            async with client.ws_connect(main, origin=origin) as probe:
                await probe.send_str("invite")
                await wait_for_state(probe, "network")
            assert room.sharing is None
        mac, url, remote = await pair(client, origin)
        assert room.sharing and room.sharing.open()
        async with client.ws_connect(main, origin=origin) as other:
            await other.send_str("invite")
            await wait_for_state(other, "busy")
        with patch("phrase_trace.available", return_value=True):
            for source in ("recording", "recording&take=kitchen", "microphone", "readers", "cafe&forward=1"):
                await refused(client, origin + "/listen?source=" + source, origin, 409)
        for path, status in [
            (url, 200),
            (url + "?x=1", 403),
            (remote + "/", 404),
            (url + "ws", 404),
            (remote + room.sharing.controller, 403),
            (remote + "/status", 404),
        ]:
            async with client.get(path) as r:
                assert r.status == status, r.status
                if status == 200:
                    src = await r.text()
                    assert "Request controls" in src and "QNX live" not in src
                    assert room.sharing.controller not in src
        async with client.get(url, headers={"Host": "example.invalid"}) as r:
            assert r.status == 403
        async with ClientSession() as stranger:
            await refused(stranger, url + "join", remote, 403)
        await refused(client, url + "join", "http://example.invalid", 403)
        async with client.ws_connect(url + "join", origin=remote) as first:
            a = await first.receive_json(timeout=1)
            msg = await wait_for_state(mac, "confirm")
            assert msg["code"] == a["code"] and len(a["code"]) == 4 and "ticket" not in a
            await refused(client, url + "join", remote, 409)
        await wait_for_state(mac, "waiting")
        async with client.ws_connect(url + "join", origin=remote) as second:
            await second.receive_json(timeout=1)
            new = await wait_for_state(mac, "confirm")
            assert new["ticket"] != msg["ticket"]
            await mac.send_str("allow " + msg["ticket"])
            await wait_for_state(mac, "closed")
            assert (await second.receive(timeout=2)).type in (WSMsgType.CLOSED, WSMsgType.CLOSE)
        await mac.close()
        await disconnected(client, url)
        assert not sent and not room.sharing
        print(
            "PASS access checks, empty invitation, competing device, replayed approval and closed listener"
        )
        mac, url, remote = await pair(client, origin)
        controller = await approve(client, mac, url, remote)
        assert controller != url
        async with ClientSession() as stranger:
            async with stranger.get(controller) as check:
                assert check.status == 403
            await refused(stranger, controller + "ws", remote, 403)
        async with client.get(url) as r:
            assert r.status == 410
        async with client.get(controller) as r:
            assert r.status == 200 and (await r.read()) == (ROOT / "phone/index.html").read_bytes()
        await refused(client, controller + "ws", origin, 403)
        async with client.ws_connect(controller + "ws", origin=remote) as remote_phone:
            await wait_for_state(mac, "connected")
            assert (await remote_phone.receive_json(timeout=2))["ai_pid"] == 101
            await refused(client, controller + "ws", remote, 409)
            level = {"t": "set", "g_voice_db": 4}
            await remote_phone.send_json(level)
            for _ in range(4):
                if (await remote_phone.receive_json(timeout=2))["g_voice_db"] == 4:
                    break
            else:
                raise AssertionError("Changed gain did not come back")
            assert sent == [level]
            await remote_phone.send_bytes(bytes(80))
            assert (await remote_phone.receive(timeout=2)).type == WSMsgType.CLOSE
            await wait_for_state(mac, "reconnecting")
            assert sent == [level]
        async with client.ws_connect(controller + "ws", origin=remote) as remote_phone:
            await wait_for_state(mac, "connected")
            assert (await remote_phone.receive_json(timeout=2))["g_voice_db"] == 4
            await mac.send_str("end")
            await wait_for_state(mac, "closed")
            assert (await remote_phone.receive(timeout=2)).type == WSMsgType.CLOSE
        await mac.close()
        await disconnected(client, controller)
        assert not room.sharing
        print(
            "PASS two-stage approval, no controller before approval, one device, text only, reconnect and revocation"
        )
        with patch.object(pairing, "LIMIT", 0.3):
            mac, url, remote = await pair(client, origin)
            await wait_for_state(mac, "expired")
            await mac.close()
            await disconnected(client, url)
        for expiry in (False, True):
            with patch.object(pairing, "LIMIT", 0.55 if expiry else 10):
                mac, url, remote = await pair(client, origin)
                controller = await approve(client, mac, url, remote)
                async with client.ws_connect(controller + "ws", origin=remote) as remote_phone:
                    await wait_for_state(mac, "connected")
                    assert (await remote_phone.receive_json(timeout=2))["g_voice_db"] == 4
                    if not expiry:
                        await mac.close()
                    assert (await remote_phone.receive(timeout=3)).type == WSMsgType.CLOSE
                    if expiry:
                        await wait_for_state(mac, "expired")
                        await mac.close()
                await disconnected(client, controller)
                assert not room.sharing and sent == [level]
        print("PASS connected phone loses control when the owner leaves or the invitation expires")
        mac, url, remote = await pair(client, origin)
        await mac.close()
        await disconnected(client, url)
        with patch.object(pairing, "WAIT", 0.15):
            mac, url, remote = await pair(client, origin)
            async with client.ws_connect(url + "join", origin=remote) as peer:
                await peer.receive_json(timeout=1)
                await wait_for_state(mac, "confirm")
                await wait_for_state(mac, "waiting")
            await mac.close()
            await disconnected(client, url)
        assert room.sharing is None
        print("PASS expiry, closing the Mac tab, phone timeout and cleanup. All listeners on loopback.")


if __name__ == "__main__":
    asyncio.run(test())
