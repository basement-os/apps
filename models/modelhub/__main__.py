# SPDX-License-Identifier: Apache-2.0
"""Start everything."""

import asyncio
import contextlib
import functools
import json
import logging
import os
import signal
from pathlib import Path

import aiohttp
from aiohttp import web
from wyoming.server import AsyncTcpServer

from . import gpu as gpus
from .engines import EngineError, Engines, Launcher
from .hub import Hub
from .inference import Inference
from .library import Library
from .panel import Panel
from .scheduler import Busy, Scheduler
from .speech import Handler, Speech

LOG = logging.getLogger("models")
PANEL_PORT, API_PORT, WYOMING_PORT = 8099, 11435, 10310


class Changes:
    """Wakes up everybody who shows or announces the state."""

    def __init__(self):
        self._events: set[asyncio.Event] = set()

    def __call__(self) -> None:
        for event in self._events:
            event.set()

    @contextlib.contextmanager
    def listen(self):
        event = asyncio.Event()
        self._events.add(event)
        try:
            yield event
        finally:
            self._events.discard(event)


async def preload(library: Library, scheduler: Scheduler, failed: dict[str, str]) -> None:
    """Pinned models are always ready."""
    wanted = [m for m in library.models.values() if m["settings"]["pinned"] and m["id"] not in failed]
    for model in sorted(wanted, key=lambda m: -m["settings"]["priority"]):
        if scheduler.ready(model):
            continue
        try:
            async with scheduler.use(model):
                pass
        except (EngineError, Busy) as err:
            LOG.error("%s does not start: %s", model["id"], err)
            failed[model["id"]] = str(err)


async def announce(library: Library, speech: Speech, changes: Changes, session: aiohttp.ClientSession, api_key: str) -> None:
    """Tell Home Assistant which models exist, again after every change."""
    token, host = os.environ.get("SUPERVISOR_TOKEN"), os.environ.get("HOSTNAME", "localhost")
    if not token:
        return
    sent: dict[str, dict] = {}
    with changes.listen() as changed:
        while True:
            models = [m for m in library.models.values() if m["settings"]["exposed"]]
            chat = [m for m in models if m["kind"] in ("llm", "vision")]
            wanted = {
                "ollama": {
                    "url": f"http://{host}:{API_PORT}",
                    **({"api_key": api_key} if api_key else {}),
                    "models": [
                        {
                            "model": m["id"],
                            "title": m["title"],
                            "vision": m["kind"] == "vision",
                            "tools": bool(m["meta"].get("tools")),
                        }
                        for m in sorted(chat, key=lambda m: -m["settings"]["priority"])
                    ],
                }
            }
            if talking := [
                "/".join(map(str, (m["id"], m["settings"]["priority"], m["settings"]["language"], *speech.voices(m))))
                for m in models
                if m["kind"] in ("stt", "tts")
            ]:
                wanted["wyoming"] = {"uri": f"tcp://{host}:{WYOMING_PORT}", "models": sorted(talking)}
            for service, config in wanted.items():
                if sent.get(service) == config:
                    continue
                try:
                    async with session.post(
                        "http://supervisor/discovery",
                        json={"service": service, "config": config},
                        headers={"Authorization": f"Bearer {token}"},
                    ) as response:
                        if response.status < 400:
                            sent[service] = config
                        else:  # Home Assistant OS does not know every service
                            LOG.warning("Could not announce %s: %s", service, await response.text())
                            sent[service] = config
                except (aiohttp.ClientError, TimeoutError) as err:
                    LOG.warning("Could not announce %s: %s", service, err)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(changed.wait(), 60)
            changed.clear()


async def run() -> None:
    stopped = asyncio.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(name, stopped.set)
    folder = Path(os.environ.get("MODELS_DATA", "/data"))
    options = json.loads((folder / "options.json").read_text()) if (folder / "options.json").exists() else {}
    api_key = options.get("api_key") or ""
    changes = Changes()
    gpu = await gpus.detect()
    memory = await gpu.memory()
    LOG.info("Running on %s with %.1f GiB", gpu.name, memory.total / 2**30)
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=0)) as session:
        library = Library(folder, Hub(session, options.get("huggingface_token") or ""), gpu, changes)
        library.restore()
        engines = Engines(folder / "engines", session, changes)
        launcher = Launcher(engines, gpu, library.files, session, library.save)
        scheduler = Scheduler(launcher.start, gpu.free, launcher.need, changes, models=library.models)
        speech = Speech(library, scheduler, session)
        failed: dict[str, str] = {}
        panel = Panel(library, scheduler, launcher, engines, gpu, changes, failed, speech)
        api = Inference(library, scheduler, speech, session, api_key)
        runners = []
        for app, port in ((api.application(), API_PORT), (panel.application(), PANEL_PORT)):
            runner = web.AppRunner(app, access_log=None, handler_cancellation=True, shutdown_timeout=2)
            await runner.setup()
            await web.TCPSite(runner, "0.0.0.0", port).start()
            runners.append(runner)
        wyoming = AsyncTcpServer("0.0.0.0", WYOMING_PORT)
        await wyoming.start(functools.partial(Handler, speech))

        async def maintain() -> None:
            while True:
                try:
                    await gpu.memory()
                    await scheduler.clean()
                    await preload(library, scheduler, failed)
                except Exception:
                    LOG.exception("Error while looking after the models")
                await asyncio.sleep(5)

        tasks = [asyncio.create_task(maintain()), asyncio.create_task(announce(library, speech, changes, session, api_key))]
        LOG.info("Ready")
        await stopped.wait()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await wyoming.stop()
        await asyncio.gather(*(i.stop() for i in scheduler.loaded.values()))
        for runner in runners:
            await runner.cleanup()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    asyncio.run(run())
