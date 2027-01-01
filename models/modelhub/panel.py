# SPDX-License-Identifier: Apache-2.0
"""Interface of the app. Only reachable through Home Assistant, which checks the login."""

import asyncio
import contextlib
import hashlib
import json
import os
import time
from pathlib import Path

import aiohttp
from aiohttp import web

from .engines import EngineError
from .gpu import system_memory
from .hub import HubError
from .inference import Failure, decode, wav_header
from .library import DEFAULTS
from .scheduler import Busy
from .voices import RATE

STATIC = Path(__file__).parent / "static"
PAGE = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(STATIC.iterdir()))).hexdigest()[:12]


class Panel:
    def __init__(self, library, scheduler, launcher, engines, gpu, changes, failed: dict[str, str], speech=None):
        self.library, self.scheduler, self.launcher, self.engines = library, scheduler, launcher, engines
        self.gpu, self.changes, self.failed, self.speech = gpu, changes, failed, speech

    def application(self) -> web.Application:
        app = web.Application(middlewares=[self._errors], client_max_size=16 << 20)
        get, post = app.router.add_get, app.router.add_post
        get("/", self.index)
        app.router.add_static("/static", STATIC)
        get("/api/state", self.state)
        get("/api/events", self.events)
        get("/api/search", self.search)
        get("/api/details", self.details)
        post("/api/models", self.add)
        post("/api/models/{id}/settings", self.settings)
        post("/api/models/{id}/{action:load|unload|remove|cancel|retry}", self.action)
        get("/api/models/{id}/log", self.log)
        post("/api/models/{id}/listen", self.listen)
        post("/api/recordings/{name}", self.record)
        app.router.add_delete("/api/recordings/{name}", self.forget)
        return app

    @web.middleware
    async def _errors(self, request: web.Request, handler):
        try:
            return await handler(request)
        except (HubError, EngineError, Busy, Failure) as err:
            return web.json_response({"error": str(err)}, status=400)
        except aiohttp.ClientError as err:
            return web.json_response({"error": str(err) or type(err).__name__}, status=502)
        except KeyError as err:
            return web.json_response({"error": f"Unknown: {err}"}, status=404)

    async def index(self, request):
        """The names of the files change with every version, so that browsers do not keep old ones."""
        page = (STATIC / "index.html").read_text().replace('.css"', f'.css?{PAGE}"').replace('.js"', f'.js?{PAGE}"')
        return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-cache"})

    def _view(self, model: dict) -> dict:
        instance = self.scheduler.loaded.get(model["id"])
        state = "loading" if self.scheduler.loading == model["id"] else "stored"
        if instance and instance.alive:
            state = "working" if instance.users else "ready"
        return {
            **{k: model[k] for k in ("id", "kind", "title", "repo", "size", "settings", "meta")},
            "encoder": bool(model["encoder"]),
            "draft": model["draft"] and model["draft"]["type"],
            "state": state,
            "error": self.failed.get(model["id"]),
            "memory": instance.memory if instance else 0,
            "need": self.launcher.need(model),
            "gpu": self.launcher.on_gpu(model),
            "context": self.launcher.context(model),
            "load_time": instance.load_time if instance else None,
            "speed": getattr(instance, "speed", None),
            "idle": time.monotonic() - instance.last if instance and not instance.users else 0,
            "waiting": any(w[2] == model["id"] for w in self.scheduler.waiters),
        }

    def _state(self) -> dict:
        memory, ram = self.gpu.last, system_memory()
        return {
            "gpu": {
                "vendor": self.gpu.vendor,
                "name": self.gpu.name,
                "total": memory.total,
                "free": memory.free,
                "load": memory.load,
            },
            "ram": {"total": ram.total, "free": ram.free},
            "disk": self.library.disk(),
            "defaults": DEFAULTS,
            "models": [self._view(m) for m in self.library.models.values()],
            "downloads": [
                {k: v for k, v in d.items() if k not in ("task", "model")} for d in self.library.downloads.values()
            ],
            "engines": self.engines.progress,
            "page": PAGE,
            "recordings": self.library.recordings.names(),
            "host": os.environ.get("HOSTNAME", ""),
        }

    async def state(self, request):
        return web.json_response(self._state())

    async def events(self, request):
        """The state, again after every change."""
        response = web.StreamResponse(
            headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )
        await response.prepare(request)
        with self.changes.listen() as changed:
            with contextlib.suppress(ConnectionError, aiohttp.ClientError):
                while True:
                    await response.write(f"data: {json.dumps(self._state())}\n\n".encode())
                    await asyncio.sleep(0.4)  # many changes at once
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(changed.wait(), 5)
                    changed.clear()
        return response

    async def search(self, request):
        q = request.query
        found = await self.library.hub.search(
            q.get("kind", "llm"), q.get("text", ""), q.get("sort", "recommended"), q.get("language", "")
        )
        installed = {m["repo"] for m in self.library.models.values()} | set(self.library.models)
        for item in found:
            item["installed"] = (
                (item.get("voice") or "").lower() in installed or not item.get("voice") and item["repo"] in installed
            )
        return web.json_response(found)

    async def details(self, request):
        q = request.query
        found = await self.library.hub.details(q["repo"], q.get("kind", "llm"), self.gpu.last.total)
        extra = (found["encoder"] or {}).get("size", 0)
        for variant in found["variants"]:
            variant["fit"] = self.library.fit(variant["size"] + extra)
            del variant["files"]
        found["encoder"], found["draft"] = bool(found["encoder"]), found["draft"] and found["draft"]["type"]
        found["installed"] = [m["id"] for m in self.library.models.values() if m["repo"] == found["repo"]]
        return web.json_response(found)

    async def add(self, request):
        data = await request.json()
        return web.json_response(
            {
                "id": await self.library.add(
                    str(data.get("repo", "")),
                    str(data["kind"]),
                    str(data.get("variant") or ""),
                    str(data.get("voice") or ""),
                    str(data.get("language") or ""),
                )
            }
        )

    async def settings(self, request):
        model_id = request.match_info["id"]
        self.library.configure(model_id, await request.json())
        self.failed.pop(model_id, None)
        return web.json_response({})

    async def action(self, request):
        model_id, action = request.match_info["id"], request.match_info["action"]
        self.failed.pop(model_id, None)
        if action == "cancel":
            self.library.cancel(model_id)
        elif action == "retry":
            self.library.retry(model_id)
        elif action == "load":
            try:
                async with self.scheduler.use(self.library.models[model_id]):
                    pass
            except EngineError as err:
                self.failed[model_id] = str(err)
                raise
        elif action == "unload":
            if not await self.scheduler.unload(model_id):
                raise HubError("The model is working. Try again in a moment.")
        else:
            if not await self.scheduler.unload(model_id):
                raise HubError("The model is working. Try again in a moment.")
            self.library.remove(model_id)
        self.changes()
        return web.json_response({})

    async def log(self, request):
        instance = self.scheduler.loaded.get(request.match_info["id"])
        return web.Response(text="\n".join(instance.log) if instance else "")

    async def listen(self, request):
        """Speak a sentence, also with a voice that is not saved yet."""
        data = await request.json()
        sound, rate = bytearray(), RATE
        async for found, part in self.speech.speak(
            self.library.models[request.match_info["id"]],
            str(data.get("text", ""))[:500],
            voice=str(data.get("voice") or ""),
            language=str(data.get("language") or ""),
        ):
            sound, rate = sound + part, found
        return web.Response(body=wav_header(rate, len(sound)) + sound, content_type="audio/wav")

    async def record(self, request):
        samples = await decode(await request.read(), RATE)
        await asyncio.to_thread(self.library.recordings.add, request.match_info["name"], samples)
        self.changes()
        return web.json_response({})

    async def forget(self, request):
        self.library.recordings.remove(request.match_info["name"])
        self.changes()
        return web.json_response({})
