# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
import struct

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import modelhub.hub
from modelhub.gguf import GIB, auto_context, llm_memory, read_metadata, summary
from modelhub.gpu import Gpu
from modelhub.hub import Hub, HubError, check_path, check_repo, recommend, variants
from modelhub.inference import Inference, to_openai
from modelhub.library import DEFAULTS, Library, check_settings
from modelhub.scheduler import Busy, Scheduler
from modelhub.speech import Sentences


def gguf(path, values):
    def text(value):
        return struct.pack("<Q", len(value.encode())) + value.encode()

    def pack(value):
        if isinstance(value, str):
            return struct.pack("<I", 8) + text(value)
        if isinstance(value, list):
            if isinstance(value[0], str):
                return struct.pack("<IIQ", 9, 8, len(value)) + b"".join(map(text, value))
            return struct.pack("<IIQ", 9, 4, len(value)) + struct.pack(f"<{len(value)}I", *value)
        return struct.pack("<II", 4, value)

    path.write_bytes(
        b"GGUF" + struct.pack("<IQQ", 3, 0, len(values)) + b"".join(text(k) + pack(v) for k, v in values.items())
    )


def test_gguf(tmp_path):
    path = tmp_path / "a.gguf"
    gguf(
        path,
        {
            "general.architecture": "llama",
            "tokenizer.ggml.tokens": ["a"] * 5000,
            "tokenizer.ggml.types": list(range(5000)),
            "llama.block_count": 2,
            "llama.context_length": 131072,
            "llama.embedding_length": 512,
            "llama.attention.head_count": 8,
            "llama.attention.head_count_kv": [4, 2],
            "tokenizer.chat_template": "{% if tools %}<think>",
        },
    )
    meta = summary(read_metadata(path))
    assert meta["kv_bytes"] == (4 + 2) * (64 + 64) * 2
    assert meta["tools"] and meta["thinking"] and meta["context_train"] == 131072
    path.write_bytes(b"GGUFxx")
    with pytest.raises((ValueError, struct.error)):
        read_metadata(path)


def test_context_fits_the_gpu():
    meta = {"kv_bytes": 200_000, "context_train": 131072}
    assert auto_context(5 * GIB, meta, 24 * GIB) == 32768
    small = auto_context(5 * GIB, meta, 8 * GIB)
    assert 8192 <= small < 32768
    assert llm_memory(5 * GIB, meta, small) < 8 * GIB
    assert auto_context(5 * GIB, {**meta, "context_train": 4096}, 24 * GIB) == 4096


def test_variants():
    names = {
        "m-Q4_K_M.gguf": 5,
        "m-Q8_0.gguf": 9,
        "UD-Q2_K/m-UD-Q2_K-00001-of-00002.gguf": 2,
        "UD-Q2_K/m-UD-Q2_K-00002-of-00002.gguf": 1,
        "BF16/m-BF16-00001-of-00003.gguf": 20,
        "mmproj-BF16.gguf": 1,
        "mmproj-F16.gguf": 1,
        "imatrix.gguf": 1,
        "MTP/mtp-m-Q8_0.gguf": 1,
        "MTP/dflash-m-Q4_K_M.gguf": 1,
        "MTP/dflash-m-Q8_0.gguf": 2,
        "README.md": 1,
    }
    found = variants([{"path": k, "size": v * GIB} for k, v in names.items()])
    assert [(v["name"], v["size"] // GIB, len(v["files"])) for v in found["variants"]] == [
        ("Q4_K_M", 5, 1),
        ("Q8_0", 9, 1),
        ("UD-Q2_K", 3, 2),
    ]
    assert found["encoder"]["path"] == "mmproj-F16.gguf"
    assert (found["draft"]["path"], found["draft"]["type"]) == ("MTP/dflash-m-Q8_0.gguf", "draft-dflash")
    assert recommend(found["variants"], 24 * GIB) == "Q4_K_M"
    assert recommend(found["variants"], 5 * GIB) == "UD-Q2_K"
    assert recommend(found["variants"], 1 * GIB) == "UD-Q2_K"


@pytest.mark.parametrize("name", ["../a", "a/../b", "a", "a/b/c", "a b/c", "/a/b"])
def test_invalid_repo(name):
    with pytest.raises(HubError):
        check_repo(name)


def test_invalid_path():
    for path in ("../x", "/etc/x", "a/../../x", "a//b"):
        with pytest.raises(HubError):
            check_path(path)


def test_settings():
    assert check_settings({"priority": 5, "temperature": None, "unknown": 1, "speed": 1, "top_k": 40.0}) == {
        "priority": 5,
        "temperature": None,
        "speed": 1.0,
        "top_k": 40,
    }
    for bad in ({"priority": 9}, {"device": "x"}, {"language": "../"}, {"context": "1"}, {"temperature": True}):
        with pytest.raises(HubError):
            check_settings(bad)


def test_messages():
    result = to_openai(
        [
            {"role": "user", "content": "x", "images": ["iVBORabc"]},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"function": {"name": "a", "arguments": {"b": 1}}},
                    {"function": {"name": "c", "arguments": {}}},
                ],
            },
            {"role": "tool", "content": "1"},
            {"role": "tool", "content": "2"},
        ]
    )
    assert result[0]["content"][1]["image_url"]["url"] == "data:image/png;base64,iVBORabc"
    assert json.loads(result[1]["tool_calls"][0]["function"]["arguments"]) == {"b": 1}
    assert [m["tool_call_id"] for m in result[2:]] == [c["id"] for c in result[1]["tool_calls"]]


def test_sentences():
    sentences = Sentences()
    found = [
        s for part in ("Es sind 21. ", "Grad. Dr. Meier", " kommt z. B. um 8. Gut", "! Ja") for s in sentences.add(part)
    ]
    assert found == ["Es sind 21. Grad.", "Dr. Meier kommt z. B. um 8. Gut!"]
    assert sentences.finish() == ["Ja"]


class Fake:
    """A GPU with 10 units of memory."""

    def __init__(self):
        self.log, self.active = [], {}
        self.scheduler = Scheduler(self.start, self.free, lambda m: m["size"], timeout=2)

    async def free(self):
        return 10 - sum(self.active.values())

    async def start(self, model):
        await asyncio.sleep(0.01)
        self.log.append(f"+{model['id']}")
        self.active[model["id"]] = model["size"]
        fake = self

        class Instance:
            alive, users, last, memory = True, 0, 0.0, model["size"]

            async def stop(self):
                fake.log.append(f"-{model['id']}")
                del fake.active[model["id"]]

        instance = Instance()
        instance.model = model
        return instance

    async def once(self, model, seconds=0.0):
        async with self.scheduler.use(model):
            self.log.append(model["id"])
            await asyncio.sleep(seconds)


def model(name, size, priority=3, **settings):
    return {"id": name, "size": size, "settings": {**DEFAULTS, "priority": priority, **settings}}


async def test_low_priority_leaves_first():
    gpu = Fake()
    high, low, new = model("high", 4, 5), model("low", 4, 1), model("new", 4)
    await gpu.once(high)
    await gpu.once(low)
    await gpu.once(high)
    await gpu.once(new)
    assert gpu.log[-3:] == ["-low", "+new", "new"]
    assert set(gpu.active) == {"high", "new"}


async def test_oldest_leaves_first_and_pinned_stays():
    gpu = Fake()
    await gpu.once(model("pinned", 3, 1, pinned=True))
    await gpu.once(model("a", 3))
    await gpu.once(model("b", 3))
    await gpu.once(model("c", 3))
    assert set(gpu.active) == {"pinned", "b", "c"}


async def test_only_what_is_necessary_leaves():
    """Seen on a real GPU: small models left although the large one had to go anyway."""
    gpu = Fake()
    small, large, speech = model("small", 1), model("large", 7), model("speech", 1)
    gpu.scheduler.models = {"speech": {**speech, "settings": {**speech["settings"], "priority": 5}}}  # changed while loaded
    for m in (speech, small, large):
        await gpu.once(m)
    await gpu.once(model("new", 8))
    assert set(gpu.active) == {"speech", "small", "new"}
    await gpu.once(model("huge", 9))
    assert set(gpu.active) == {"speech", "huge"}


async def test_working_model_is_not_interrupted():
    gpu = Fake()
    slow = asyncio.create_task(gpu.once(model("slow", 8), 0.2))
    await asyncio.sleep(0.05)
    await gpu.once(model("next", 8))
    await slow
    assert gpu.log == ["+slow", "slow", "-slow", "+next", "next"]


async def test_important_request_goes_first():
    gpu = Fake()
    busy, low, high = model("busy", 8), model("low", 8, 1), model("high", 8, 5)
    tasks = [asyncio.create_task(gpu.once(busy, 0.2))]
    await asyncio.sleep(0.05)
    tasks.append(asyncio.create_task(gpu.once(low)))
    await asyncio.sleep(0.01)
    tasks.append(asyncio.create_task(gpu.once(high)))
    await asyncio.sleep(0.01)
    tasks.append(asyncio.create_task(gpu.once(busy)))  # must not keep the busy model in memory
    await asyncio.gather(*tasks)
    assert [e for e in gpu.log if e[0] == "+"][:2] == ["+busy", "+high"]


async def test_shared_model_loads_once_and_timeout():
    gpu = Fake()
    shared = model("shared", 8)
    await asyncio.gather(*(gpu.once(shared, 0.05) for _ in range(5)))
    assert gpu.log.count("+shared") == 1
    gpu.scheduler.timeout = 0.1
    task = asyncio.create_task(gpu.once(shared, 0.5))
    await asyncio.sleep(0.02)
    with pytest.raises(Busy):
        await gpu.once(model("other", 8))
    await task
    assert gpu.scheduler.waiters == []


async def test_new_settings_and_idle_time():
    gpu = Fake()
    await gpu.once(model("a", 4))
    await gpu.once(model("a", 4, context=4096))
    assert gpu.log == ["+a", "a", "-a", "+a", "a"]
    gpu.scheduler.loaded["a"].last -= 31 * 60
    await gpu.scheduler.clean()
    assert not gpu.active


async def test_failed_start_does_not_block():
    gpu = Fake()

    async def fail(model):
        raise OSError

    gpu.scheduler.start = fail
    with pytest.raises(OSError):
        await gpu.once(model("a", 4))
    gpu.scheduler.start = gpu.start
    await gpu.once(model("a", 4))


class FakeHub:
    """Hugging Face with one small voice."""

    def __init__(self):
        self.data = {"v.onnx": bytes(range(256)) * 300_000, "v.onnx.json": b"{}"}
        self.broken, self.slow, self.ranges = 0, False, []

    async def handle(self, request):
        if request.path.endswith("voices.json"):
            lang = {"family": "de", "code": "de_DE", "name_english": "German", "name_native": "Deutsch"}
            voice = {"language": {**lang, "country_english": "Germany"}, "name": "v", "quality": "low", "num_speakers": 1}
            return web.json_response({"v": {**voice, "files": {k: {"size_bytes": len(v)} for k, v in self.data.items()}}})
        data = self.data[request.path.rsplit("/", 1)[1]]
        if self.slow:
            await asyncio.sleep(10)
        if self.broken:
            self.broken -= 1
            return web.Response(status=500)
        part = request.http_range
        self.ranges.append(part.start)
        return web.Response(status=206, body=data[part.start : part.stop])


@pytest.fixture
async def hub(monkeypatch):
    fake = FakeHub()
    app = web.Application()
    app.router.add_get("/{path:.*}", fake.handle)
    async with TestServer(app) as server:
        monkeypatch.setattr(modelhub.hub, "HUB", str(server.make_url("")).rstrip("/"))
        async with aiohttp.ClientSession() as session:
            fake.hub = Hub(session)
            yield fake


async def finish(library):
    await asyncio.gather(*(d["task"] for d in library.downloads.values()), return_exceptions=True)


async def test_download(hub, tmp_path):
    hub.broken = 1
    library = Library(tmp_path, hub.hub, Gpu(None, "CPU"))
    assert await library.add("", "tts", voice="v") == "v"
    await finish(library)
    assert (tmp_path / "models/voices/v.onnx").read_bytes() == hub.data["v.onnx"]
    assert len(hub.ranges) == 4 and library.models["v"]["meta"]["languages"] == ["de_DE"]
    with pytest.raises(HubError):
        await library.add("", "tts", voice="v")

    # A restored backup has the list but no files
    (tmp_path / "models/voices/v.onnx").unlink()
    library = Library(tmp_path, hub.hub, Gpu(None, "CPU"))
    library.configure("v", {"priority": 5})
    library.restore()
    assert not library.models and json.loads((tmp_path / "models.json").read_text())["v"]
    await finish(library)
    assert library.models["v"]["settings"]["priority"] == 5
    library.remove("v")
    assert not (tmp_path / "models/voices").exists() and library.find("v") is None


async def test_interrupted_and_cancelled_download(hub, tmp_path):
    hub.slow = True
    library = Library(tmp_path, hub.hub, Gpu(None, "CPU"))
    await library.add("", "tts", voice="v")
    await asyncio.sleep(0.05)
    library.downloads["v"]["task"].cancel()  # the app stops
    await finish(library)
    library = Library(tmp_path, hub.hub, Gpu(None, "CPU"))
    library.restore()
    assert list(library.downloads) == ["v"]
    await asyncio.sleep(0.05)
    library.cancel("v")
    await asyncio.sleep(0.05)
    assert not library.downloads and not list((tmp_path / "models").rglob("*.part"))
    assert json.loads((tmp_path / "models.json").read_text()) == {}


async def test_ollama_interface(tmp_path):
    """The protocol as Home Assistant uses it, with a fake llama-server behind it."""
    seen = []

    async def completions(request):
        seen.append(await request.json())
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await response.prepare(request)
        call = {"index": 0, "function": {"name": "HassTurnOn", "arguments": '{"na'}}
        for delta in (
            {"content": "Hel"},
            {"content": "lo"},
            {"tool_calls": [call]},
            {"tool_calls": [{"index": 0, "function": {"arguments": 'me": "x"}'}}]},
        ):
            await response.write(f"data: {json.dumps({'choices': [{'delta': delta}]})}\n\n".encode())
        end = {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}, "timings": {"predicted_per_second": 50}}
        await response.write(f"data: {json.dumps(end)}\n\ndata: [DONE]\n\n".encode())
        return response

    engine = web.Application()
    engine.router.add_post("/v1/chat/completions", completions)
    gpu = Fake()
    library = Library(tmp_path, None, Gpu(None, "CPU"))
    chat = {**model("a:q4", 4, temperature=0.5, thinking="off"), "kind": "llm", "title": "A", "repo": "x/a", "revision": "1"}
    library.models["a:q4"] = {**chat, "meta": {"tools": True, "thinking": True}}
    async with TestServer(engine) as server, aiohttp.ClientSession() as session:
        start = gpu.start

        async def begin(model):
            instance = await start(model)
            instance.url, instance.context = str(server.make_url("")).rstrip("/"), 8192
            return instance

        gpu.scheduler.start = begin
        api = Inference(library, gpu.scheduler, None, session, "secret")
        async with TestClient(TestServer(api.application())) as client:
            assert (await client.get("/api/tags")).status == 401
            client.session.headers["Authorization"] = "Bearer secret"
            tags = await (await client.get("/api/tags")).json()
            assert [m["model"] for m in tags["models"]] == ["a:q4"]
            body = {
                "model": "a:q4",
                "think": True,
                "options": {"num_ctx": 1},
                "messages": [{"role": "user", "content": "x"}],
            }
            lines = [json.loads(x) for x in (await (await client.post("/api/chat", json=body)).text()).splitlines()]
            assert "".join(x["message"]["content"] for x in lines) == "Hello"
            assert lines[-2]["message"]["tool_calls"] == [{"function": {"name": "HassTurnOn", "arguments": {"name": "x"}}}]
            assert lines[-1]["done"] and lines[-1]["eval_count"] == 3 and not lines[0]["done"]
            assert seen[0]["temperature"] == 0.5 and seen[0]["chat_template_kwargs"] == {"enable_thinking": False}
            whole = await (await client.post("/api/chat", json={**body, "stream": False})).json()
            assert whole["message"]["content"] == "Hello" and whole["message"]["tool_calls"]
            missing = await client.post("/api/chat", json={**body, "model": "b"})
            assert missing.status == 404
            assert gpu.scheduler.loaded["a:q4"].speed == 50 and gpu.scheduler.loaded["a:q4"].users == 0
