"""Private listening room. Only explicit in-page actions can send audio to QNX."""
import argparse
import asyncio
from contextlib import nullcontext
import subprocess
import sys
import webbrowser

from aiohttp import web, ClientSession, ClientTimeout
import numpy as np

import clips
import gallery
import follow_clip
import live
import phrase_trace
import pairing
import table_guest
import kitchen
import word_replay

ROOT = live.ROOT
MAX_INPUT = 12 + live.RATE * 4 * 53
HEADERS = {"Cache-Control": "no-store", "X-Frame-Options": "DENY",
           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
           "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)"}


async def static(request, target=live.Guest.NORMAL):
    route = request.path
    path = gallery.disk_path(route)
    if path is None:
        raise web.HTTPNotFound()
    if route == "/":
        route = "/index.html"
    if path.suffix != ".html" or route in ("/offline.html", "/session.html") or route.startswith(("/listen/words/","/listen/takes/")):
        return web.FileResponse(path)
    if target is live.Guest.ARM and route != "/live.html":
        # This appliance forwards the audio and controller only. In particular
        # never advertise helper requests that would go to the ordinary guest.
        return web.FileResponse(path)
    label = ' data-arm="1"' if target is live.Guest.ARM else ""
    if route == "/live.html" and target is live.Guest.NORMAL and word_replay.available():
        label = ' data-words="1"'
    html = path.read_text().replace("<body>", f'<body data-local="1"{label}>', 1)
    if route == "/index.html":
        html = html.replace("</body>", '<script src="listen/local.js"></script></body>')
    return web.Response(text=html, content_type="text/html")


class Room:
    def __init__(self, target=live.Guest.NORMAL):
        self.target = target
        self.closed = asyncio.Event()
        self.authority = None
        self.sharing = None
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
        if request.headers.getall("Host", []) != [self.authority] or not self.authority:
            raise web.HTTPForbidden()
        if request.path in ("/control", "/listen", "/pair") or request.method == "POST":
            if request.headers.getall("Origin", []) != ["http://" + self.authority]:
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
        return await live.controller(request, self.client, self.target)

    async def page(self, request):
        return await static(request, self.target)

    async def close_trial(self, request):
        if request.headers.get("X-Earshot-End") != "1" or request.can_read_body:
            raise web.HTTPBadRequest()
        self.closed.set()
        return web.Response(status=204)

    async def model(self, request):
        # Only the three public checkpoints are available, never arbitrary paths.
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
        take = request.query.get("take", "0")
        solo = take == "kitchen" and name == "recording" and forward == "0"
        if (name not in live.SOURCES or forward not in ("0", "1", "speech") or
            (take not in ("0","1") and not solo) or (take == "1" and (name not in live.SCENES or forward != "0")) or
            (forward != "0" and name not in live.STEREO) or
            any(len(request.query.getall(k)) != 1 or k not in ("source", "forward", "take") for k in request.query)):
            raise web.HTTPBadRequest(text="Unknown source.")
        if self.target is live.Guest.ARM and (forward != "0" or name == "readers" or name in live.spatial.DEMOS):
            raise web.HTTPBadRequest(text="Use the development guest for direction or voice focus.")
        if solo and (self.target is not live.Guest.NORMAL or not phrase_trace.available()):
            raise web.HTTPServiceUnavailable(text="Use the development guest with decision logs.")
        if self.sharing and (name not in live.SCENES or forward != "0"):
            raise web.HTTPConflict(text="Disconnect the phone before using this source.")
        if self.busy.locked():
            raise web.HTTPConflict()
        async with self.busy:
            state = await live.ready(self.client, self.target)
            if solo:
                if not kitchen.settings(state):
                    raise web.HTTPConflict(text="Use the café preset and normal profile.")
                return await kitchen.Kitchen(state).run(request, self.client)
            try:
                session = await asyncio.to_thread(
                    live.Stream, name, forward != "0", forward == "speech", self.target
                )
            except (ValueError, OSError, RuntimeError) as exc:
                raise web.HTTPServiceUnavailable(text="Missing sound scene.") from exc
            if take == "1" and phrase_trace.available():
                session.take = phrase_trace.Take(state, name, self.target is live.Guest.ARM)
            return await session.run(request, self.client)

    async def status(self, request):
        try:
            if self.busy.locked():
                return web.json_response({"available": False, "busy": True})
            state = await live.ready(self.client, self.target)
            return web.json_response({"available": True, "busy": False, "profile": state["profile"],
                                      "preset": state["preset"], "engine": state["engine"]})
        except web.HTTPConflict:
            return web.json_response({"available": False, "busy": True})
        except web.HTTPServiceUnavailable:
            return web.json_response({"available": False, "busy": False})

    async def post(self, request):
        if self.target is live.Guest.ARM and request.path != "/delay":
            raise web.HTTPNotFound()
        if request.headers.get("Content-Type") != "application/octet-stream":
            raise web.HTTPUnsupportedMediaType()
        if not request.content_length or request.content_length > MAX_INPUT:
            raise web.HTTPBadRequest()
        if request.path == "/table":
            if ("Content-Encoding" in request.headers or request.raw_path != "/table" or
                    not table_guest.MIN_BYTES <= request.content_length <= table_guest.MAX_BYTES):
                raise web.HTTPBadRequest()
            if self.sharing or self.busy.locked():
                raise web.HTTPConflict()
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
            if request.path == "/table":
                views = table_guest.parse(data)
            elif follow:
                parts = follow_clip.parse(data)
            else:
                samples = clips.parse(data, focus)
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        if self.busy.locked() or self.sharing:
            raise web.HTTPConflict()
        async with self.busy:
            state = await live.ready(self.client)
            try:
                if request.path == "/table":
                    pcm, headers = await asyncio.to_thread(table_guest.process, views)
                    return web.Response(body=pcm, headers=headers, content_type="application/octet-stream")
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

    async def words(self, request):
        return await word_replay.lookup(self, request)

    async def pair_phone(self, request):
        return await pairing.pair(self, request)

    async def end_pairing(self, app):
        if self.sharing:
            self.sharing.active = False
            await pairing.close(self.sharing.owner)

    def application(self):
        app = web.Application(middlewares=[self.local_only], client_max_size=MAX_INPUT + 1)
        app.cleanup_ctx.append(self.start)
        app.router.add_get("/control", self.control, allow_head=False)
        app.router.add_get("/listen", self.stream, allow_head=False)
        app.router.add_get("/status", self.status)
        app.router.add_get("/model/{name:small|big|big5}", self.model)
        for route in ("/process", "/studio", "/focus", "/follow", "/delay", "/table"):
            app.router.add_post(route, self.post)
        if self.target is live.Guest.ARM:
            app.router.add_post("/end-trial", self.close_trial)
        else:
            app.router.add_get("/pair", self.pair_phone, allow_head=False)
            app.router.add_post("/words", self.words)
            app.on_shutdown.append(self.end_pairing)
        app.router.add_get("/{path:.*}", self.page)
        return app


async def serve(no_open, go_live, target=live.Guest.NORMAL):
    room = Room(target)
    runner = web.AppRunner(room.application(), access_log=None, shutdown_timeout=3)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        room.authority = "127.0.0.1:" + str(runner.addresses[0][1])
        url = "http://" + room.authority + "/"
        if target is live.Guest.ARM:
            url += "live.html"
        print("Earshot local room", url, "· Ctrl+C to close", flush=True)
        if not no_open:
            webbrowser.open(url + ("live.html" if go_live and target is live.Guest.NORMAL else ""))
        await room.closed.wait()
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
