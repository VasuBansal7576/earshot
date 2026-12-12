"""Prove the private session cannot accidentally address the ordinary application's helpers."""

import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import listening_room as app
import live


async def controls(target):
    session = app.Room(target)
    async with TestClient(TestServer(session.application())) as user:
        session.authority = f"{user.host}:{user.port}"
        origin = "http://" + session.authority
        headers = {"Origin": origin, "X-Earshot-End": "1"}
        trial = target == live.Guest.ARM
        status = await user.get("/live.html")
        text = await status.text()
        assert status.status == 200 and 'data-local="1"' in text
        assert ('data-arm="1"' in text) == trial
        for p in ["/", "/index.html", "/turn.html", "/front.html"]:
            response = await user.get(p)
            assert response.status == 200
            assert ('data-local="1"' in await response.text()) != trial
        with patch.object(
            live,
            "guest_stats",
            AsyncMock(
                return_value={
                    "engine": target.engine,
                    "streaming": False,
                    "profile": "normal",
                    "preset": "cafe",
                }
            ),
        ) as check:
            result = await user.get("/status?engine=other")
            assert (await result.json())["engine"] == target.engine
            check.assert_awaited_once_with(session.client, target)
        response = await user.post("/end-trial", headers=headers | {"Origin": "https://example.org"})
        assert response.status in ((403,) if trial else (403, 405)) and not session.closed.is_set()
        if not trial:
            assert (await user.post("/end-trial", headers=headers)).status == 405
            assert not session.closed.is_set()
            return
        with patch.object(live, "ready", AsyncMock()) as check:
            for query in (
                "source=readers",
                "source=front_near",
                "source=cafe&forward=1",
                "source=recording&forward=speech",
                "source=cafe&guest=normal",
            ):
                assert (await user.get("/listen?" + query, headers=headers)).status == 400
            for path in ("/studio", "/follow", "/focus", "/process"):
                assert (await user.post(path, headers=headers, data=b"x")).status == 404
            check.assert_not_awaited()
        assert (await user.post("/end-trial", headers={"Origin": origin})).status == 400
        assert (await user.post("/end-trial", headers=headers, data=b"x")).status == 400
        assert not session.closed.is_set()
        assert (await user.post("/end-trial", headers=headers)).status == 204
        assert session.closed.is_set()


async def main():
    for target in live.Guest:
        await controls(target)
    assert live.Guest.ARM.audio == 7100 and live.Guest.NORMAL.audio == 7000
    assert live.Guest.ARM.control == "http://127.0.0.1:7101"
    for name, forward in [("front_side", False), ("cafe", True), ("readers", False)]:
        try:
            live.Stream(name, forward, target=live.Guest.ARM)
        except ValueError:
            continue
        raise AssertionError(f"Unexpected Arm source {name}")
    origin = live.Guest.ARM.control
    data = {
        "engine": "onnxruntime",
        "streaming": False,
        "pipeline": "core_real",
        "safety_engine": "core_real",
        "high_res_timer": True,
    }
    with patch("aiohttp.ClientSession.get") as fetch:
        fetch.return_value.__aenter__.return_value.json = AsyncMock(return_value=data)
        fetch.return_value.__aenter__.return_value.raise_for_status = lambda: None
        async with app.ClientSession() as service:
            try:
                await live.ready(service, live.Guest.ARM)
            except web.HTTPServiceUnavailable:
                pass
            else:
                raise AssertionError("Wrong engine accepted.")
            fetch.assert_called_once_with(origin + "/stats", timeout=2, allow_redirects=False)
            data["engine"] = "neon-speech"
            assert await live.ready(service, live.Guest.ARM) == data
    print(
        "Arm trial and regular QNX controls stayed separate. Verified engine, source, origin and teardown checks."
    )


if __name__ == "__main__":
    asyncio.run(main())
