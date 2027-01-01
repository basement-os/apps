# SPDX-License-Identifier: Apache-2.0
import io
import json
import wave

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import modelhub.hub
import modelhub.voices
from modelhub.engines import EngineError, Launcher
from modelhub.gguf import GIB
from modelhub.gpu import Gpu
from modelhub.hub import Hub, HubError, recommend, variants
from modelhub.library import DEFAULTS, Library
from modelhub.panel import Panel
from modelhub.scheduler import Scheduler
from modelhub.speech import Speech
from modelhub.spoken import write_out

LFM, ORPHEUS = "ggml-org/LFM3-Omni-2B-GGUF", "TheVisitorX/Kartoffel_Orpheus-3B_german_natural-v0.1-Q5_K_M-GGUF"


@pytest.mark.parametrize(
    ("text", "language", "wanted"),
    [
        ("Es sind 21,5 °C.", "de", "Es sind einundzwanzig Komma fünf Grad."),
        ("Das kostet 12,50 €.", "de", "Das kostet zwölf Euro fünfzig."),
        ("Am 3. Januar um 7:05 Uhr", "de-DE", "Am dritten Januar um sieben Uhr fünf"),
        ("1 kWh, 2 kWh und 1 Lampe", "de", "eine Kilowattstunde, zwei Kilowattstunden und ein Lampe"),
        ("1.250 W", "de", "zwölfhundertfünfzig Watt"),
        ("It is 1 °C or 21.5 °C.", "en", "It is one degree or twenty-one point five degrees."),
        ("IP 10.1.2.3, 21 °C", "fr", "IP 10.1.2.3, 21 °C"),
    ],
)
def test_written_out(text, language, wanted):
    assert write_out(text, language) == wanted


def test_several_models_in_one_repository():
    """Every file has its own name, and none is recommended."""
    names = [f"{lang}/m-{v}-Q4_K_M.gguf" for lang in ("de", "en", "fr") for v in ("v9", "v36")]
    found = variants([{"path": n, "size": GIB} for n in names])["variants"]
    assert sorted(v["name"] for v in found) == sorted(n[:-5] for n in names)
    assert recommend(found, 24 * GIB) is None


class FakeHub:
    """Hugging Face with a few repositories."""

    def __init__(self):
        self.queries, self.resolved = [], []

    async def handle(self, request):
        path = request.path
        if path == "/api/models":
            self.queries.append(dict(request.query))
            common = {"downloads": 1, "likes": 1, "tags": []}
            return web.json_response(
                [
                    {**common, "id": "max/home-GGUF"},  # its author did not fill in what it is for
                    {**common, "id": "max/picture-GGUF", "pipeline_tag": "text-to-image"},
                    {**common, "id": "max/addition-GGUF", "tags": ["base_model:adapter:max/home"]},
                    {**common, "id": "mkenfenheuer/evora-GGUF", "pipeline_tag": "text-generation"},
                    {**common, "id": "max/whisper", "pipeline_tag": "automatic-speech-recognition"},
                    {
                        **common,
                        "id": "max/whisper-de",
                        "pipeline_tag": "automatic-speech-recognition",
                        "siblings": [{"rfilename": "model.bin"}],
                    },
                ]
            )
        if path.startswith("/api/models/"):
            repo = path.removeprefix("/api/models/")
            entry = modelhub.voices.CATALOG.get(repo)
            names = [entry["main"], entry.get("encoder")] if entry else ["onnx/decoder_model.onnx"]
            files = [{"rfilename": n, "size": 4} for n in names if n]
            return web.json_response({"id": repo, "sha": f"rev-{len(repo)}", "siblings": files, "tags": []})
        self.resolved.append(path)
        return web.Response(body=b"data")


@pytest.fixture
async def hub(monkeypatch):
    fake = FakeHub()
    app = web.Application()
    app.router.add_get("/{path:.*}", fake.handle)
    async with TestServer(app) as server, aiohttp.ClientSession() as session:
        monkeypatch.setattr(modelhub.hub, "HUB", str(server.make_url("")).rstrip("/"))
        fake.hub, fake.session = Hub(session), session
        yield fake


async def test_search_finds_every_author(hub):
    found = await hub.hub.search("llm", " max ", "recommended")
    assert [m["repo"] for m in found] == ["max/home-GGUF", "mkenfenheuer/evora-GGUF"]
    assert len(hub.queries) == 1 and "pipeline_tag" not in hub.queries[0] and "author" not in hub.queries[0]
    assert [m["repo"] for m in await hub.hub.search("stt", "max", "recommended")] == ["max/whisper-de"]
    hub.queries.clear()
    found = await hub.hub.search("llm", "", "recommended")
    assert [m["repo"] for m in found if "evora" in m["repo"]] == []
    assert "mkenfenheuer" in {q.get("author") for q in hub.queries}


async def install(hub, folder, repo, language):
    library = Library(folder, hub.hub, Gpu(None, "CPU"))
    name = await library.add(repo, "tts", language=language)
    await library.downloads[name]["task"]
    return library, library.models[name]


async def test_install_from_two_repositories(hub, tmp_path):
    library, model = await install(hub, tmp_path, ORPHEUS, "fr")
    assert model["id"] == "orpheus-3b-deutsch" and model["settings"]["language"] == "de"
    snac = f"/{modelhub.voices.SNAC}/resolve/rev-{len(modelhub.voices.SNAC)}/onnx/decoder_model.onnx"
    assert snac in hub.resolved and len(hub.resolved) == 2
    assert all((library.files / model["folder"] / f["path"]).exists() for f in model["files"])
    with pytest.raises(HubError):
        await library.add("somebody/else", "tts")


class Instance:
    alive, users, last, memory = True, 0, 0.0, 0

    def __init__(self, model, url):
        self.model, self.url = model, url

    async def stop(self):
        pass


async def test_voices_and_recordings(hub, tmp_path):
    """Install, record a voice, listen to it and see what Home Assistant is offered."""
    library, model = await install(hub, tmp_path, "ggml-org/chatterbox-GGUF", "de")
    asked = []

    async def tts(request):
        asked.append(await request.json())
        response = web.StreamResponse(headers={"Content-Type": "audio/pcm;rate=24000;channels=1"})
        await response.prepare(request)
        for part in (b"\1", b"\2\3", b"\4"):  # samples can be torn apart
            await response.write(part)
        return response

    engine = web.Application()
    engine.router.add_post("/tts", tts)
    async with TestServer(engine) as server:
        url = str(server.make_url("")).rstrip("/")

        async def start(wanted):
            return Instance(wanted, url)

        async def free():
            return 0

        gpu = library.gpu
        scheduler = Scheduler(start, free, lambda m: 0, models=library.models)
        speech = Speech(library, scheduler, hub.session)

        class Engines:
            progress = {}

        launcher = Launcher(Engines(), gpu, library.files, hub.session, library.save)
        changes = []
        panel = Panel(library, scheduler, launcher, Engines(), gpu, lambda: changes.append(1), {}, speech)
        sound = io.BytesIO()
        with wave.open(sound, "wb") as out:
            out.setparams((2, 2, 48000, 0, "NONE", ""))
            out.writeframes(bytes(48000 * 4 * 5))
        async with TestClient(TestServer(panel.application())) as client:
            assert (await client.post("/api/recordings/Max", data=b"no sound")).status == 400
            assert (await client.post("/api/recordings/..%2Fx", data=sound.getvalue())).status in (400, 404)
            assert (await client.post("/api/recordings/Max", data=sound.getvalue())).status == 200
            state = await (await client.get("/api/state")).json()
            assert state["recordings"] == ["Max"] and changes
            with wave.open(str(tmp_path / "recordings/Max.wav")) as stored:
                assert (stored.getframerate(), stored.getnchannels()) == (24000, 1)
                assert abs(stored.getnframes() - 5 * 24000) < 100
            body = {"text": "Es sind 21 °C. **Gute** Nacht!", "voice": "Max", "language": "en"}
            answer = await client.post(f"/api/models/{model['id']}/listen", json=body)
            data = await answer.read()
            assert answer.status == 200 and data[44:] == b"\1\2\3\4" * 2 and int.from_bytes(data[40:44], "little") == 8
            assert [a["input"] for a in asked] == ["Es sind twenty-one degrees.", "Gute Nacht!"]
            assert asked[0]["lang"] == "en" and asked[0]["speaker_ref_b64"] and "voice" not in asked[0]

            names = {v.name: v.languages for v in speech.info().tts[0].voices}
            assert names[f"{model['id']}@default@de"] == ["de"] and f"{model['id']}@Max@fr" in names
            assert speech.resolve(f"{model['id']}@Max@fr") == (model, "Max", "fr")
            asked.clear()
            # An unknown voice and language fall back to the settings
            assert [p async for p in speech.speak(model, "Hallo", voice="alloy", language="xx")]
            assert asked == [{"input": "Hallo", "lang": "de", "stream": True, "response_format": "pcm16"}]
            await client.delete("/api/recordings/Max")
            assert speech.voices(model) == ["default"]
        model["meta"]["voices"] = []
        with pytest.raises(EngineError, match="recording"):
            _ = [p async for p in speech.speak(model, "Hallo")]


async def test_orpheus(monkeypatch):
    """The codes of each position have their own range. Everything else is skipped and the sound has no gap."""
    decoded = []
    monkeypatch.setattr(
        modelhub.voices, "decode_frames", lambda path, codes, first, last: decoded.append((first, last)) or b"\0\0"
    )
    seen = {}

    async def tokenize(request):
        seen["text"] = (await request.json())["content"]
        return web.json_response({"tokens": [1, 2]})

    async def completion(request):
        seen["prompt"] = (await request.json())["prompt"]
        response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await response.prepare(request)
        tokens = [5, *(modelhub.voices.FIRST_CODE + 7 + i % 7 * 4096 for i in range(7 * 20))]
        for token in tokens:
            await response.write(f"data: {json.dumps({'tokens': [token]})}\n\n".encode())
        return response

    engine = web.Application()
    engine.router.add_post("/tokenize", tokenize)
    engine.router.add_post("/completion", completion)
    async with TestServer(engine) as server, aiohttp.ClientSession() as session:
        url = str(server.make_url("")).rstrip("/")
        _ = [p async for p in modelhub.voices.ask_orpheus(session, url, "Hallo", "Jan", None, None)]
    assert seen == {"text": "Jan: Hallo", "prompt": [128259, 128000, 1, 2, 128009, 128260, 128261, 128257]}
    assert decoded[0][0] == 0 and decoded[-1][1] == 20
    assert all(a[1] == b[0] for a, b in zip(decoded, decoded[1:], strict=False))


def test_where_voices_run(tmp_path):
    gpu = Gpu("nvidia", "GPU")
    launcher = Launcher(None, gpu, tmp_path, None, None)
    piper = {"kind": "tts", "meta": {}, "settings": dict(DEFAULTS), "size": GIB}
    speaker = {**piper, "meta": {"engine": "llama"}}
    assert not launcher.on_gpu(piper) and launcher.need(piper) == 0
    assert launcher.on_gpu(speaker) and GIB < launcher.need(speaker) < 2 * GIB
    assert not launcher.on_gpu({**speaker, "settings": {**DEFAULTS, "device": "cpu"}})
