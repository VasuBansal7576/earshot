"""Explicit LAN remote. Serve only the QNX controller and its control socket."""

import argparse
import asyncio
import ipaddress
import secrets
import socket
import sys

from aiohttp import ClientError, ClientSession, WSMsgType, web

GUEST = "http://127.0.0.1:7001"
LOCAL_NETS = tuple(
    ipaddress.ip_network(net)
    for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.1/32")
)


def address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]


def private(host):
    addr = ipaddress.ip_address(host)
    if not any(addr in net for net in LOCAL_NETS):
        raise ValueError("Choose a private IPv4 interface or loopback")
    return str(addr)


def guard(request, authority, origin=False):
    if (
        request.headers.getall("Host", []) != [authority]
        or request.query_string
        or request.can_read_body
        or request.raw_path != request.path
        or (origin and request.headers.getall("Origin", []) != ["http://" + authority])
    ):
        raise web.HTTPForbidden()


def html(body, authority):
    return web.Response(
        body=body,
        content_type="text/html",
        charset="utf-8",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "X-Content-Type-Options": "nosniff",
            "Permissions-Policy": "camera=(),geolocation=(),microphone=()",
            "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; "
            "style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src ws://" + authority,
        },
    )


async def page(client, authority):
    try:
        async with client.get(GUEST + "/", allow_redirects=False, timeout=4) as response:
            if response.status != 200:
                raise web.HTTPBadGateway()
            return html(await response.read(), authority)
    except (TimeoutError, ClientError) as exc:
        raise web.HTTPBadGateway() from exc


async def channel(request, client, peer, allowed, on_open=None):
    """Forward text while this connection is still authorized. Never queue a command."""

    async def forward(src, dst):
        async for msg in src:
            if msg.type != WSMsgType.TEXT or not allowed():
                return
            await dst.send_str(msg.data)

    try:
        async with client.ws_connect(GUEST + "/ws", max_msg_size=8192) as guest:
            if not allowed():
                raise web.HTTPForbidden()
            await peer.prepare(request)
            if on_open:
                await on_open()
            tasks = [
                asyncio.create_task(forward(peer, guest)),
                asyncio.create_task(forward(guest, peer)),
            ]
            try:
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for t in tasks:
                    t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except (TimeoutError, ClientError, OSError) as exc:
        if not peer.prepared:
            raise web.HTTPBadGateway() from exc
    finally:
        if peer.prepared:
            await peer.close()
    return peer


async def main(host, port):
    try:
        host = private(host)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if not 1 <= port <= 65535:
        raise SystemExit("Choose a port from 1 to 65535")
    base = "/" + secrets.token_urlsafe(24) + "/"
    authority = f"{host}:{port}"
    async with ClientSession() as client:

        async def handle(request):
            guard(request, authority, request.path != base)
            if request.path == base:
                return await page(client, authority)
            peer = web.WebSocketResponse(max_msg_size=256, heartbeat=15)
            return await channel(request, client, peer, lambda: True)

        app = web.Application()
        app.router.add_get(base, handle, allow_head=False)
        app.router.add_get(base + "ws", handle, allow_head=False)
        runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)
        await runner.setup()
        try:
            await web.TCPSite(runner, host, port).start()
            url = "http://" + authority + base
            if sys.stdout.isatty():
                import qrcode

                code = qrcode.QRCode(border=4)
                code.add_data(url)
                code.make()
                code.print_ascii(invert=True)
            print(url, flush=True)
            print(
                "Trusted Wi-Fi only. HTTP is unencrypted. Anyone with this link can change the mix and run faults. Ctrl+C disconnects.",
                flush=True,
            )
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host")
    parser.add_argument("--port", type=int, default=7180)
    args = parser.parse_args()
    try:
        asyncio.run(main(args.host or address(), args.port))
    except KeyboardInterrupt:
        pass
