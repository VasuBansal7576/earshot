"""Private listening room. Only explicit in-page actions can send audio to QNX."""
import argparse
import asyncio
from contextlib import nullcontext
import re
import subprocess
import sys
import webbrowser

from aiohttp import web, ClientSession, ClientTimeout
import numpy as np

import clips
import follow_clip
import live

ROOT = live.ROOT
SITE = ROOT / "site"
PUBLIC = {"/" + p for p in (
    "README.md", "BUILD.md", "CREDITS.md", "LIMITS.md", "docs/CODELAB.md", "docs/PLAYBACK.md", "world/ASSETS.md",
    "qnx/HASPI_CAPTURE_REPORT.md", "qnx/REPORT.md", "qnx/evidence/shipping/summary.json",
    "qnx/evidence/acceptance-summary.json", "core/REPORT.md", "models/REPORT.md", "hearing/REPORT.md",
    "docs/evidence/handoff.csv", "docs/evidence/scores.csv", "docs/evidence/summary.json",
    "docs/evidence/full/gate.jsonl", "qnx/workers.plms", "direction/PROTOCOL.md",
    "direction/TURNS.md", "infra/hvf/README.md",
    "docs/evidence/field/loaded/README.md", "docs/evidence/field/stream.ns.gz",
    "docs/evidence/field/clocks/ticks.json.gz",
    "docs/TRANSFERS.md", "docs/evidence/field/transfers/results.json", "docs/evidence/field/transfers/times.json.gz",
    "docs/evidence/field/quiet/returns.ns.gz", "docs/evidence/field/soak/returns.ns.gz",
)}
MAX_INPUT = 12 + live.RATE * 4 * 53
HEADERS = {"Cache-Control": "no-store", "X-Frame-Options": "DENY",
           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
           "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)"}


def evidence_path(url):
    if url in PUBLIC or re.fullmatch(
        r"/docs/evidence/(?:full|revision(?:/soak)?|field(?:/(?:soak|quiet|clocks|982451(?:-unity)?))?)/"
        r"[A-Za-z0-9_-]+\.(?:md|csv|json|jsonl|log)", url
    ):
        path = ROOT / url[1:]
        if path.is_file() and path.resolve() == path:
            return path
    return None


async def static(request):
    route = request.path
    path = evidence_path(route)
    if path:
        return web.FileResponse(path)
    if route == "/":
        route = "/index.html"
    if not re.fullmatch(r"/(?:[a-z-]+\.html|data\.json|DATA_SCHEMA\.md|(?:listen|audio|screens)/[A-Za-z0-9_./-]+)", route):
        raise web.HTTPNotFound()
    path = SITE / route[1:]
    if not path.is_file() or path.resolve() != path or not path.is_relative_to(SITE):
        raise web.HTTPNotFound()
    if path.suffix != ".html" or route == "/offline.html":
        return web.FileResponse(path)
    html = path.read_text().replace("<body>", '<body data-local="1">', 1)
    if route == "/index.html":
        html = html.replace("</body>", '<script src="listen/local.js"></script></body>')
    return web.Response(text=html, content_type="text/html")


class Room:
    def __init__(self):
        self.authority = None
        self.busy = asyncio.Lock()
        self.client = None

    async def start(self, app):
        self.client = ClientSession(timeout=ClientTimeout(total=5))
        try:
            yield
        finally:
            await self.client.close()

    @web.middleware
    async def local_only(self, request, handler):
        if request.host != self.authority or not self.authority:
            raise web.HTTPForbidden()
        if request.path in ("/control", "/listen") or request.method == "POST":
            if request.headers.get("Origin") != "http://" + self.authority:
                raise web.HTTPForbidden()
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            exc.headers.update(HEADERS)
            raise
        if not response.prepared:
            response.headers.update(HEADERS)
        return response

    async def control(self, request):
        return await live.controller(request, self.client)

    async def model(self, request):
        # Only the two public checkpoints are available, never arbitrary paths.
        if request.headers.get("X-Earshot-Model") != "1":
            raise web.HTTPForbidden()
        name = request.match_info["name"]
        file = ROOT / "models/downloads" / name / "checkpoints/last.pt"
        if not file.is_file() or file.resolve() != file:
            raise web.HTTPNotFound()
        return web.FileResponse(file, headers={"Cross-Origin-Resource-Policy": "same-origin"})

    async def stream(self, request):
        name = request.query.get("source")
        forward = request.query.get("forward", "0")
        if (name not in live.SOURCES or forward not in ("0", "1") or
            (forward == "1" and name not in live.STEREO) or
            any(len(request.query.getall(k)) != 1 or k not in ("source", "forward") for k in request.query)):
            raise web.HTTPBadRequest(text="Unknown source.")
        if self.busy.locked():
            raise web.HTTPConflict()
        async with self.busy:
            await live.ready(self.client)
            try:
                session = await asyncio.to_thread(live.Stream, name, forward == "1")
            except (ValueError, OSError, RuntimeError) as exc:
                raise web.HTTPServiceUnavailable(text="Missing sound scene.") from exc
            return await session.run(request)

    async def status(self, request):
        try:
            if self.busy.locked():
                return web.json_response({"available": False, "busy": True})
            state = await live.ready(self.client)
            return web.json_response({"available": True, "busy": False, "profile": state["profile"],
                                      "preset": state["preset"], "engine": state["engine"]})
        except web.HTTPConflict:
            return web.json_response({"available": False, "busy": True})
        except web.HTTPServiceUnavailable:
            return web.json_response({"available": False, "busy": False})

    async def post(self, request):
        if request.headers.get("Content-Type") != "application/octet-stream":
            raise web.HTTPUnsupportedMediaType()
        if not request.content_length or request.content_length > MAX_INPUT:
            raise web.HTTPBadRequest()
        try:
            data = await asyncio.wait_for(request.read(), 8)
        except asyncio.TimeoutError:
            raise web.HTTPRequestTimeout()
        if request.path == "/delay":
            if not live.RATE * 3 * 4 <= len(data) <= live.RATE * 40 * 4 or len(data) % 4:
                raise web.HTTPBadRequest()
            samples = np.frombuffer(data, dtype="<f4")
            if not np.isfinite(samples).all() or np.max(abs(samples)) > 1:
                raise web.HTTPBadRequest()
            try:
                from loop_delay import analyze
                return web.json_response(await asyncio.to_thread(analyze, samples))
            except ValueError as exc:
                raise web.HTTPUnprocessableEntity(text=str(exc)) from exc
        focus = request.path == "/focus"
        follow = request.path == "/follow"
        try:
            if follow:
                parts = follow_clip.parse(data)
            else:
                samples = clips.parse(data, focus)
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        if self.busy.locked():
            raise web.HTTPConflict()
        async with self.busy:
            state = await live.ready(self.client)
            try:
                if request.path == "/studio":
                    from studio import estimate
                    stereo = np.frombuffer(samples, dtype="<f4").reshape(-1, 2)
                    output = await asyncio.to_thread(estimate, stereo)
                    return web.Response(body=output.astype("<f4").tobytes(), content_type="application/octet-stream")
                voice, links = None, 0
                if focus:
                    voice, links = await asyncio.to_thread(clips.focus_estimate, data, len(samples)//8)
                if follow:
                    samples, voice = await asyncio.to_thread(follow_clip.estimate, parts)
                if focus or follow:
                    if request.transport is None or request.transport.is_closing():
                        raise web.HTTPRequestTimeout()
                    state = await live.ready(self.client)
                output, zero = await asyncio.to_thread(clips.render, samples, voice)
            except clips.Uncertain:
                raise web.HTTPUnprocessableEntity(text="No confident match.")
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                raise web.HTTPServiceUnavailable(text="No complete QNX output.") from exc
            return web.Response(body=output, content_type="application/octet-stream", headers={
                "X-Blocks": str(len(output)//live.DATA_SIZE), "X-Zero": str(zero),
                "X-Profile": str(state["profile"]), "X-Turn-Links": str(links)})

    def application(self):
        app = web.Application(middlewares=[self.local_only], client_max_size=MAX_INPUT + 1)
        app.cleanup_ctx.append(self.start)
        app.router.add_get("/control", self.control, allow_head=False)
        app.router.add_get("/listen", self.stream, allow_head=False)
        app.router.add_get("/status", self.status)
        app.router.add_get("/model/{name:small|big}", self.model)
        for route in ("/process", "/studio", "/focus", "/follow", "/delay"):
            app.router.add_post(route, self.post)
        app.router.add_get("/{path:.*}", static)
        return app


async def serve(no_open, go_live):
    room = Room()
    runner = web.AppRunner(room.application(), access_log=None, shutdown_timeout=3)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        room.authority = "127.0.0.1:" + str(runner.addresses[0][1])
        url = "http://" + room.authority + "/"
        print("Earshot local room", url, "· Ctrl+C to close", flush=True)
        if not no_open:
            webbrowser.open(url + ("live.html" if go_live else ""))
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-open", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--low-delay", action=argparse.BooleanOptionalAction, default=False,
                        help="Temporarily shorten the dedicated QNX VM's delayed ACK timer")
    args = parser.parse_args()
    guard = nullcontext()
    if args.low_delay:
        sys.path.insert(0, str(ROOT / "qnx"))
        from low_delay import audio_network
        guard = audio_network()
    try:
        with guard:
            asyncio.run(serve(args.no_open, args.live))
    except KeyboardInterrupt:
        pass
