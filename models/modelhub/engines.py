# SPDX-License-Identifier: Apache-2.0
"""Install the programs that run models, and start one process per model.

A process per model returns all its memory when it ends, and a crash only affects one model.
"""

import asyncio
import collections
import contextlib
import json
import logging
import os
import shutil
import socket
import sys
import tarfile
import time
import zipfile
from pathlib import Path

import aiohttp

from .gguf import MIB, auto_context, llm_memory
from .hub import HubError, sha256

LOG = logging.getLogger(__name__)
LLAMA = "b13882"
RELEASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA}"
# Fixed versions with checksums. NVIDIA's libraries are large, so only computers that need them load them.
PACKAGES = {
    "llama-cuda": [
        (
            f"{RELEASE}/llama-{LLAMA}-bin-ubuntu-cuda-12.8-x64.tar.gz",
            "0cce0df1d1c2481bb070938c76e41c959a59f6fd9099183965c950f2b9db8fca",
            245446694,
        ),
        (
            f"{RELEASE}/cudart-llama-{LLAMA}-bin-ubuntu-cuda-12.8-x64.tar.gz",
            "2d7d86d48effabdf062b15607da57a52d54774613ae88efa7d40795db1a77b9f",
            594373330,
        ),
    ],
    "llama-vulkan": [
        (
            f"{RELEASE}/llama-{LLAMA}-bin-ubuntu-vulkan-x64.tar.gz",
            "d7ae566fe86d74d9e80e238874319aa5146cf295b2394adfa83939d2d9b26f95",
            33154233,
        ),
    ],
    "cudnn": [
        (
            "https://files.pythonhosted.org/packages/b0/d4/61e0dbc4673928440c8be78293ae2eb8c485889d29e71b09cc3041934c59/"
            "nvidia_cudnn_cu12-9.29.0.40-py3-none-manylinux_2_27_x86_64.whl",
            "d9b9184290e7f9997bcd7ccaef4e992f7f736e0717755bbd6002afac611e97aa",
            722408951,
        ),
    ],
}


class EngineError(Exception):
    """A model did not start."""


class Engines:
    """Downloads the programs on first use and keeps them in the data folder."""

    def __init__(self, folder: Path, session: aiohttp.ClientSession, notify=lambda: None):
        self.folder, self.session, self.notify = folder, session, notify
        self.progress: dict[str, int] = {}
        self._locks: dict[str, asyncio.Lock] = collections.defaultdict(asyncio.Lock)

    def path(self, name: str) -> Path:
        return self.folder / (f"{name}-{LLAMA}" if name.startswith("llama") else f"{name}-9.29")

    async def install(self, name: str) -> Path:
        target = self.path(name)
        async with self._locks[name]:
            if target.exists():
                return target
            temporary = self.folder / f".{name}"
            shutil.rmtree(temporary, ignore_errors=True)
            temporary.mkdir(parents=True)
            total, done = sum(p[2] for p in PACKAGES[name]), 0
            try:
                for url, digest, _size in PACKAGES[name]:
                    archive = temporary / "archive"
                    async with self.session.get(url, timeout=aiohttp.ClientTimeout(total=None, sock_read=60)) as response:
                        response.raise_for_status()
                        with archive.open("wb") as out:
                            async for data in response.content.iter_chunked(1 << 20):
                                out.write(data)
                                done += len(data)
                                self._report(name, done * 100 // total)
                    if await asyncio.to_thread(sha256, archive) != digest:
                        raise EngineError("The downloaded program is damaged.")
                    await asyncio.to_thread(unpack, archive, temporary)
                    archive.unlink()
                temporary.rename(target)
            except (aiohttp.ClientError, TimeoutError, OSError) as err:
                raise EngineError(f"The program for this kind of model could not be loaded: {err}") from err
            finally:
                shutil.rmtree(temporary, ignore_errors=True)
                self.progress.pop(name, None)
                self.notify()
            for old in self.folder.glob(f"{name}-*"):
                if old != target:
                    shutil.rmtree(old, ignore_errors=True)
            return target

    def _report(self, name: str, percent: int) -> None:
        if self.progress.get(name) != percent:
            self.progress[name] = percent
            self.notify()


def unpack(archive: Path, target: Path) -> None:
    """Put all programs and libraries into one folder."""
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as package:
            for name in package.namelist():
                if ".so" in name:
                    with package.open(name) as source, (target / Path(name).name).open("wb") as out:
                        shutil.copyfileobj(source, out)
        return
    with tarfile.open(archive) as package:
        for member in package.getmembers():
            if member.isfile() or member.issym():
                member.name = Path(member.name).name
                package.extract(member, target, filter="data")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Instance:
    """A running model."""

    def __init__(self, model: dict, memory: int):
        self.model = json.loads(json.dumps(model))  # the settings it was started with
        self.memory, self.users, self.last = memory, 0, time.monotonic()
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.context = 0
        self.load_time = 0.0
        self.log: collections.deque[str] = collections.deque(maxlen=200)
        self._process: asyncio.subprocess.Process | None = None
        self._reader: asyncio.Task | None = None

    @property
    def alive(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def run(self, command: list[str], libraries: list[Path], session: aiohttp.ClientSession, timeout: float = 600):
        env = {**os.environ, "LD_LIBRARY_PATH": ":".join(map(str, libraries))}
        LOG.info("Starting %s: %s", self.model["id"], " ".join(command))
        begin = time.monotonic()
        self._process = await asyncio.create_subprocess_exec(
            *command,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            limit=1 << 20,
        )
        self._reader = asyncio.create_task(self._read())
        try:
            while time.monotonic() - begin < timeout:
                if not self.alive:
                    await asyncio.wait({self._reader}, timeout=1)
                    raise EngineError(self.reason())
                with contextlib.suppress(aiohttp.ClientError, TimeoutError):
                    async with session.get(f"{self.url}/health", timeout=aiohttp.ClientTimeout(total=5)) as response:
                        if response.status == 200:
                            self.load_time = time.monotonic() - begin
                            return
                await asyncio.sleep(0.1)
            raise EngineError("The model took too long to start.")
        except BaseException:
            await self.stop()
            raise

    async def _read(self) -> None:
        while line := await self._process.stdout.readline():
            self.log.append(line.decode(errors="replace").rstrip())

    def reason(self) -> str:
        words = ("error", "failed", "unknown", "unsupported", "exception", "out of memory")
        lines = [line for line in self.log if any(w in line.lower() for w in words)]
        return "\n".join((lines or list(self.log))[-4:])[-600:] or "The program ended without a message."

    async def stop(self) -> None:
        if self.alive:
            self._process.terminate()
            try:
                await asyncio.wait_for(self._process.wait(), 8)
            except TimeoutError:
                self._process.kill()
                await self._process.wait()
        if self._reader:
            self._reader.cancel()


class Launcher:
    """Builds the command for each kind of model."""

    def __init__(self, engines: Engines, gpu, folder: Path, session: aiohttp.ClientSession, save):
        self.engines, self.gpu, self.folder, self.session, self.save = engines, gpu, folder, session, save

    def file(self, model: dict, path: str) -> Path:
        return self.folder / model["folder"] / path

    def on_gpu(self, model: dict) -> bool:
        if not self.gpu.vendor or model["settings"]["device"] == "cpu":
            return False
        if model["kind"] == "tts":
            return "engine" in model["meta"]  # Piper is fast enough on the processor
        return model["kind"] != "stt" or self.gpu.vendor == "nvidia"

    def context(self, model: dict) -> int:
        if model["kind"] not in ("llm", "vision", "embedding"):
            return 0
        meta, settings = model["meta"], model["settings"]
        limit = meta.get("context_train") or 1 << 20
        if settings["context"]:
            return min(settings["context"], limit)
        if model["kind"] == "embedding":
            return min(8192, limit)
        if not self.on_gpu(model):
            return min(8192, limit)
        return auto_context(model["size"], meta, self.gpu.last.total, settings["cache_type"], self._extra(model))

    def _extra(self, model: dict) -> int:
        draft = model.get("draft") if model["settings"]["draft"] else None
        return sum(f["size"] for f in (model.get("encoder"), draft) if f)

    def _key(self, model: dict) -> str:
        s = model["settings"]
        return f"{self.context(model)}/{s['parallel']}/{s['cache_type']}/{s['draft']}/{s['compute']}"

    def need(self, model: dict) -> int:
        """Bytes on the GPU: measured at an earlier start or estimated."""
        if not self.on_gpu(model):
            return 0
        if measured := model.get("measured", {}).get(self._key(model)):
            return measured
        if model["kind"] == "stt":
            return int(model["size"] * (0.6 if "int8" in self._compute(model) else 1.1)) + 900 * MIB
        if model["kind"] == "tts":
            return model["size"] + 900 * MIB
        estimate = llm_memory(
            model["size"], model["meta"], self.context(model), model["settings"]["cache_type"], self._extra(model)
        )
        # A model larger than the GPU gets all of it, the rest stays with the processor.
        return min(estimate, int(self.gpu.last.total * 0.94))

    def _compute(self, model: dict) -> str:
        if model["settings"]["compute"] != "auto":
            return model["settings"]["compute"]
        return "float16" if self.on_gpu(model) else "int8"

    async def start(self, model: dict) -> Instance:
        gpu = self.on_gpu(model)
        before = await self.gpu.free() if gpu else 0
        try:
            instance = await self._start(model, gpu, model["settings"]["draft"])
        except EngineError:
            if not (model.get("draft") and model["settings"]["draft"]):
                raise
            # Draft models are young: many engines do not know them. The model itself works without.
            LOG.warning("%s does not start with its draft model, trying without", model["id"])
            instance = await self._start(model, gpu, False)
        if gpu:
            used = before - await self.gpu.free()
            if used > 100 * MIB:
                instance.memory = used
                model.setdefault("measured", {})[self._key(model)] = int(used * 1.02)
                self.save()
        return instance

    async def _start(self, model: dict, gpu: bool, draft: bool) -> Instance:
        instance = Instance(model, self.need(model))
        if model["kind"] in ("llm", "vision", "embedding"):
            folder = await self.engines.install("llama-cuda" if self.gpu.vendor == "nvidia" else "llama-vulkan")
            instance.context = self.context(model)
            await instance.run(self._llama(model, instance, folder, gpu, draft), [folder], self.session)
        elif model["kind"] == "stt":
            libraries = [await self.engines.install(n) for n in ("llama-cuda", "cudnn")] if gpu else []
            s = model["settings"]
            await instance.run(
                [
                    sys.executable,
                    "-m",
                    "modelhub.worker_stt",
                    str(instance.port),
                    str(self.folder / model["folder"]),
                    "cuda" if gpu else "cpu",
                    self._compute(model),
                    str(s["beam_size"] or 1),
                    str(s["threads"] or threads()),
                ],
                libraries,
                self.session,
            )
        elif "engine" in model["meta"]:
            folder = await self.engines.install("llama-cuda" if self.gpu.vendor == "nvidia" else "llama-vulkan")
            await instance.run(self._speaker(model, instance, folder, gpu), [folder], self.session)
        else:
            await instance.run(
                [sys.executable, "-m", "modelhub.worker_tts", str(instance.port), str(self.file(model, model["main"]))],
                [],
                self.session,
            )
        return instance

    def _speaker(self, model: dict, instance: Instance, folder: Path, gpu: bool) -> list[str]:
        """A language model that speaks. It reads one sentence at a time, so it needs little context."""
        command = [*self._server(model, instance, folder), "-c", "4096", "-np", "1"]
        if model.get("encoder"):
            command += ["--mmproj", str(self.file(model, model["encoder"]["path"]))]
        return [*command, *(["-fit", "on", "-fitt", "256"] if gpu else ["-ngl", "0", "--device", "none"])]

    def _server(self, model: dict, instance: Instance, folder: Path) -> list[str]:
        return [
            str(folder / "llama-server"),
            "--host",
            "127.0.0.1",
            "--port",
            str(instance.port),
            "--offline",
            "--no-ui",
            "-m",
            str(self.file(model, model["main"])),
            "--alias",
            model["id"],
            "-t",
            str(model["settings"]["threads"] or threads()),
        ]

    def _llama(self, model: dict, instance: Instance, folder: Path, gpu: bool, draft: bool) -> list[str]:
        s = model["settings"]
        command = [*self._server(model, instance, folder), "-c", str(instance.context)]
        if gpu:
            # Everything on the GPU if it fits, otherwise as many layers as possible. Large batches read prompts faster.
            command += ["-fit", "on", "-fitt", "256", "-b", "2048", "-ub", "1024"]
            if model["size"] < self.gpu.last.total * 0.9:
                # Seven times faster than mapping the file when it is still in the cache of the system.
                command += ["-lm", "none"]
        else:
            command += ["-ngl", "0", "--device", "none"]
        if model["kind"] == "embedding":
            return [*command, "--embedding", "-np", "4"]
        command += [
            "-np",
            str(s["parallel"]),
            "--kv-unified",
            "-fa",
            "auto",
            "-ctk",
            s["cache_type"],
            "-ctv",
            s["cache_type"],
            # Home Assistant sends nearly the same long prompt every time. Only what changed is read again.
            "--cache-reuse",
            "256",
            "-cram",
            "4096",
        ]
        if model.get("encoder"):
            command += ["--mmproj", str(self.file(model, model["encoder"]["path"]))]
        if draft and model.get("draft"):
            command += ["--spec-type", model["draft"]["type"], "-md", str(self.file(model, model["draft"]["path"]))]
        elif s["draft"] and model["meta"].get("mtp"):
            command += ["--spec-type", "draft-mtp"]
        elif s["draft"]:
            # Guesses the next words from the text so far. Needs no memory and helps with lists and repeated names.
            command += ["--spec-type", "ngram-mod"]
        return command


def threads() -> int:
    """Physical cores are faster than all threads."""
    cores = set()
    with contextlib.suppress(OSError):
        for path in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/topology/thread_siblings_list"):
            cores.add(path.read_text())
    return max(1, len(cores) or (os.cpu_count() or 2) // 2)


__all__ = ["EngineError", "Engines", "HubError", "Instance", "Launcher"]
