"""Optional, explicit lookup on two stopped tracks. Never serve this on the phone."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from aiohttp import web

import live

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from captions import assets, guest, phrasing

# The actual predeclared test passed. A different recognizer or a missing
# release record must not silently enable the button.
REPORT = ROOT / "docs/evidence/field/words/lookup.json"
RELEASE = "a23ee1135a62f865cea1e6dea5a989c16e6cf4ba2599bec58eef40da86fbb48d"
PAIR = 2 * live.DATA_SIZE
MIN = 167  # 1.002 seconds
MAX = guest.MAX_BLOCKS


def available():
    try:
        if not all(p.resolve() == p and p.is_file() for p in (guest.BIN, guest.SEAL, assets.WEIGHTS, REPORT)):
            return False
        raw = REPORT.read_bytes()
        if assets.digest(raw) != RELEASE or assets.WEIGHTS.stat().st_size != assets.SIZE:
            return False
        report = json.loads(raw)
        stamp = report["stamp"]
        keys = ("captions/guest.py", "captions/phrasing.py")
        return (
            report.get("release") is True
            and all(stamp[k] == v for k, v in guest.identity().items())
            and all(stamp["files"][k] == assets.digest((ROOT / k).read_bytes()) for k in keys)
        )
    except (OSError, ValueError):
        return False


def decode(pair):
    # Each channel pair is interleaved. Track 0 is followed by track 1.
    weights = assets.weights()
    with guest.helper() as program:
        decoded = guest.run(program, pair, weights)["clips"]
    a, b = [phrasing.anchors(c) for c in decoded]
    return {"room": a, "speech": b}


async def lookup(room, request):
    if room.target is not live.Guest.NORMAL or request.raw_path != "/words":
        raise web.HTTPNotFound()
    if request.headers.getall("X-Earshot-Words", []) != ["compare"]:
        raise web.HTTPForbidden()
    if (request.headers.getall("Content-Type", []) != ["application/octet-stream"]
            or "Content-Encoding" in request.headers):
        raise web.HTTPUnsupportedMediaType()
    size = request.content_length
    if not size or not MIN * PAIR <= size <= MAX * PAIR or size % PAIR:
        raise web.HTTPBadRequest()
    if room.sharing or room.busy.locked():
        raise web.HTTPConflict()
    if not available():
        raise web.HTTPServiceUnavailable()
    try:
        data = await asyncio.wait_for(request.read(), 6)
    except asyncio.TimeoutError as exc:
        raise web.HTTPRequestTimeout() from exc
    if len(data) != size:
        raise web.HTTPBadRequest()
    pair = np.frombuffer(data, dtype="<f4").reshape(2, -1, 2)
    if not np.isfinite(pair).all() or np.max(np.abs(pair)) > 1:
        raise web.HTTPBadRequest()
    if room.sharing or room.busy.locked():
        raise web.HTTPConflict()
    async with room.busy:
        await live.ready(room.client)
        if request.transport is None or request.transport.is_closing():
            raise web.HTTPRequestTimeout()
        if room.sharing:
            raise web.HTTPConflict()
        # Cancelling a fetch cannot retract audio already sent. Keep the
        # room exclusive until the background helper removes its executable.
        task = asyncio.create_task(asyncio.to_thread(decode, pair))
        try:
            words = await asyncio.shield(task)
        except asyncio.CancelledError:
            await asyncio.gather(task, return_exceptions=True)
            raise
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            raise web.HTTPServiceUnavailable(text="No complete word result.") from exc
    return web.json_response({"blocks": size // PAIR, **words})
