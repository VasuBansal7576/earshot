"""A short-lived invitation to the existing phone controller.

The loopback owner must request a listener, approve the particular phone and
stay connected. The invitation URL is never a live controller credential.
"""

import asyncio
import hmac
import re
import secrets
from contextlib import suppress
from pathlib import Path

import live
from aiohttp import WSMsgType, web

import phone

LIMIT = 600
WAIT = 60
JOIN = Path(__file__).with_name("join.html")


def code(url):
    import qrcode

    qr = qrcode.QRCode(border=4)
    qr.add_data(url)
    qr.make()
    return ["".join("1" if b else "0" for b in row) for row in qr.get_matrix()]


async def close(socket):
    if socket is not None and socket.prepared and not socket.closed:
        with suppress(OSError, asyncio.TimeoutError):
            await asyncio.wait_for(socket.close(), 1)


class Link:
    def __init__(self, owner, client):
        self.owner = owner
        self.client = client
        self.invite = "/" + secrets.token_urlsafe(24) + "/"
        self.controller = self.invite + "remote/"
        self.signing = secrets.token_bytes(32)
        self.cookie = None
        self.pending = None
        self.ticket = None
        self.digits = None
        self.peer = None
        self.approved = False
        self.active = False
        self.end = 0

    def open(self):
        return self.active and not self.owner.closed and asyncio.get_running_loop().time() < self.end

    async def notify(self, state, **fields):
        if self.open():
            await self.owner.send_json({"state": state, **fields})

    def issue(self, nonce):
        return nonce + "." + hmac.digest(self.signing, nonce.encode("ascii"), "sha256").hex()

    async def request(self, req):
        landing = req.path == self.invite
        phone.guard(req, self.authority, origin=not landing)
        if not self.open() or self.approved:
            raise web.HTTPGone()
        if landing:
            page = phone.html(JOIN.read_bytes(), self.authority)
            # Bind approval to the requesting browser. A copied URL alone
            # must never become permission to operate the guest.
            page.set_cookie(
                "earshot_pair",
                self.issue(secrets.token_urlsafe(24)),
                path=self.invite,
                httponly=True,
                samesite="Strict",
                max_age=max(1, int(self.end - asyncio.get_running_loop().time())),
            )
            return page
        value = req.cookies.get("earshot_pair", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{32}\.[a-f0-9]{64}", value) or not secrets.compare_digest(
            self.issue(value[:32]), value
        ):
            raise web.HTTPForbidden()
        if self.pending is not None:
            raise web.HTTPConflict()
        incoming = web.WebSocketResponse(max_msg_size=32, heartbeat=8)
        self.pending = incoming
        self.cookie = value
        try:
            await incoming.prepare(req)
            if self.open():
                self.digits = f"{secrets.randbelow(10000):04d}"
                await incoming.send_json({"code": self.digits})
                self.ticket = secrets.token_urlsafe(15)
                await self.notify("confirm", code=self.digits, ticket=self.ticket)
                with suppress(asyncio.TimeoutError):
                    await incoming.receive(timeout=WAIT)
        finally:
            if self.pending is incoming:
                self.pending = None
                self.ticket = None
                self.digits = None
                if not self.approved:
                    self.cookie = None
                    if self.open():
                        await self.notify("waiting")
            await close(incoming)
        return incoming

    async def forward(self, req):
        landing = req.path == self.controller
        phone.guard(req, self.authority, origin=not landing)
        cookie = req.cookies.get("earshot_pair", "")
        if (
            not self.open()
            or not self.approved
            or not self.cookie
            or not cookie.isascii()
            or not secrets.compare_digest(cookie, self.cookie)
        ):
            raise web.HTTPForbidden()
        if landing:
            return await phone.page(self.client, self.authority)
        if self.peer is not None:
            raise web.HTTPConflict()
        peer = self.peer = web.WebSocketResponse(max_msg_size=256, heartbeat=10)
        try:
            return await phone.channel(
                req, self.client, peer, self.open, lambda: self.notify("connected")
            )
        finally:
            self.peer = None
            if self.open():
                await self.notify("reconnecting")

    async def allow(self, instruction):
        pending = self.pending
        if (
            not self.open()
            or self.approved
            or pending is None
            or pending.closed
            or not self.digits
            or not self.ticket
            or instruction != "allow " + self.ticket
        ):
            return False
        self.approved = True
        self.ticket = None
        self.digits = None
        await self.notify("allowed")
        await pending.send_json({"path": self.controller})
        await close(pending)
        return True

    async def run(self):
        host = phone.private(phone.address())
        app = web.Application(client_max_size=256)
        app.router.add_get(self.invite, self.request, allow_head=False)
        app.router.add_get(self.invite + "join", self.request, allow_head=False)
        app.router.add_get(self.controller, self.forward, allow_head=False)
        app.router.add_get(self.controller + "ws", self.forward, allow_head=False)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await runner.setup()
        self.authority = ""
        try:
            await web.TCPSite(runner, host, 0).start()
            assert len(runner.addresses) == 1 and runner.addresses[0][0] == host
            self.authority = f"{host}:{runner.addresses[0][1]}"
            url = "http://" + self.authority + self.invite
            rows = await asyncio.to_thread(code, url)
            loop = asyncio.get_running_loop()
            self.end = loop.time() + LIMIT
            self.active = True
            await self.notify("invite", url=url, code=rows, seconds=LIMIT)
            # The owner can only approve the current pending phone or end
            # the session. New requests never extend the hard time limit.
            while self.open():
                remaining = self.end - loop.time()
                if remaining <= 0:
                    break
                try:
                    msg = await asyncio.wait_for(self.owner.receive(), remaining)
                except TimeoutError:
                    break
                if msg.type != WSMsgType.TEXT or not await self.allow(msg.data):
                    return "closed"
            return "expired"
        finally:
            self.active = False
            self.approved = False
            self.cookie = None
            self.digits = None
            await asyncio.gather(close(self.pending), close(self.peer))
            await runner.cleanup()


async def pair(room, request):
    if request.raw_path != "/pair" or request.can_read_body or room.target is not live.Guest.NORMAL:
        raise web.HTTPBadRequest()
    owner = web.WebSocketResponse(max_msg_size=32, heartbeat=8)
    await owner.prepare(request)
    try:
        first = await owner.receive(timeout=4)
        if first.type != WSMsgType.TEXT or first.data != "invite":
            return owner
        if room.busy.locked() or room.sharing is not None:
            await owner.send_json({"state": "busy"})
            return owner
        link = room.sharing = Link(owner, room.client)
        try:
            async with room.busy:
                await live.ready(room.client, room.target)
            state = await link.run()
        except (web.HTTPConflict, web.HTTPServiceUnavailable):
            state = "unavailable"
        except (ValueError, OSError, ImportError):
            state = "network"
        finally:
            room.sharing = None
        if not owner.closed:
            await owner.send_json({"state": state})
    except (TimeoutError, OSError):
        pass
    finally:
        await close(owner)
    return owner
