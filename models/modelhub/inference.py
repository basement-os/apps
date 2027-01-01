# SPDX-License-Identifier: Apache-2.0
"""HTTP interfaces for other programs: the protocol of Ollama and that of OpenAI."""

import asyncio
import json
import time
from datetime import UTC, datetime

import aiohttp
from aiohttp import web

from .engines import EngineError
from .scheduler import Busy

CHAT = ("llm", "vision")
VERSION = "0.40.0"  # of the Ollama interface
SAMPLING = ("temperature", "top_p", "top_k", "min_p", "repeat_penalty", "max_tokens")
TIMEOUT = aiohttp.ClientTimeout(total=None, sock_read=600)


class Failure(Exception):
    def __init__(self, text: str, status: int = 500):
        super().__init__(text)
        self.status = status


def now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def defaults(model: dict, body: dict) -> dict:
    """Settings of the app apply where the request says nothing."""
    settings = model["settings"]
    for name in SAMPLING:
        if settings[name] is not None:
            body.setdefault(name, settings[name])
    return body


def thinking(model: dict, requested) -> dict:
    """Arguments for the chat template. The setting of the app wins, because Home Assistant always sends a value."""
    choice = {"on": True, "off": False}.get(model["settings"]["thinking"], requested)
    if choice is None or not model["meta"].get("thinking"):
        return {}
    return {"chat_template_kwargs": {"enable_thinking": bool(choice)}}


def image_url(data: str) -> str:
    kinds = {"iVBOR": "png", "R0lGO": "gif", "UklGR": "webp"}
    return f"data:image/{next((v for k, v in kinds.items() if data.startswith(k)), 'jpeg')};base64,{data}"


def to_openai(messages: list[dict]) -> list[dict]:
    """Ollama has no ids for tool calls and answers, so number them in their order."""
    result, open_calls, counter = [], [], 0
    for message in messages:
        role, content = message.get("role"), message.get("content") or ""
        if role == "tool":
            result.append(
                {"role": "tool", "content": content, "tool_call_id": open_calls.pop(0) if open_calls else "call_0"}
            )
            continue
        entry: dict = {"role": role, "content": content}
        if images := message.get("images"):
            entry["content"] = [
                {"type": "text", "text": content},
                *({"type": "image_url", "image_url": {"url": image_url(i)}} for i in images),
            ]
        if calls := message.get("tool_calls"):
            open_calls, entry["tool_calls"] = [], []
            for call in calls:
                counter += 1
                open_calls.append(f"call_{counter}")
                arguments = call["function"].get("arguments") or {}
                entry["tool_calls"].append(
                    {
                        "id": open_calls[-1],
                        "type": "function",
                        "function": {
                            "name": call["function"]["name"],
                            "arguments": arguments if isinstance(arguments, str) else json.dumps(arguments),
                        },
                    }
                )
        if message.get("thinking"):
            entry["reasoning_content"] = message["thinking"]
        result.append(entry)
    return result


class Inference:
    def __init__(self, library, scheduler, speech, session: aiohttp.ClientSession, api_key: str = ""):
        self.library, self.scheduler, self.speech, self.session, self.api_key = library, scheduler, speech, session, api_key

    def application(self) -> web.Application:
        app = web.Application(middlewares=[self._errors], client_max_size=256 * 1024**2)
        get, post = app.router.add_get, app.router.add_post
        get("/", lambda r: web.Response(text="Ollama is running"))
        get("/api/version", lambda r: web.json_response({"version": VERSION}))
        get("/api/tags", self.tags)
        get("/api/ps", self.ps)
        post("/api/show", self.show)
        post("/api/pull", self.pull)
        post("/api/chat", self.chat)
        post("/api/generate", self.generate)
        post("/api/embed", self.embed)
        get("/v1/models", self.v1_models)
        for path in ("chat/completions", "completions", "embeddings", "responses"):
            post(f"/v1/{path}", self.v1_proxy)
        post("/v1/audio/transcriptions", self.v1_transcribe)
        post("/v1/audio/speech", self.v1_speak)
        return app

    @web.middleware
    async def _errors(self, request: web.Request, handler):
        if self.api_key and request.path != "/":
            import hmac

            if not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {self.api_key}"):
                return web.json_response({"error": "unauthorized"}, status=401)
        try:
            return await handler(request)
        except (Failure, Busy, EngineError, json.JSONDecodeError, KeyError, aiohttp.ClientError) as err:
            status = {Busy: 503, json.JSONDecodeError: 400, KeyError: 400}.get(type(err), getattr(err, "status", 500))
            text = f"missing value {err}" if isinstance(err, KeyError) else str(err)
            openai = request.path.startswith("/v1/")
            return web.json_response({"error": {"message": text} if openai else text}, status=int(status) or 500)

    def _model(self, name: str, *kinds: str) -> dict:
        model = self.library.find(name or "", *kinds) or (None if name else self.library.default(*kinds))
        if not model:
            raise Failure(f"model '{name}' not found", 404)
        return model

    # Overview
    def _tag(self, model: dict) -> dict:
        return {
            "name": model["id"],
            "model": model["id"],
            "modified_at": "2026-01-01T00:00:00Z",
            "size": model["size"],
            "digest": model["revision"],
            "details": {
                "format": "gguf",
                "family": model["meta"].get("architecture", ""),
                "families": None,
                "parameter_size": "",
                "quantization_level": model["id"].partition(":")[2].upper(),
                "parent_model": "",
            },
        }

    async def tags(self, request):
        return web.json_response(
            {
                "models": [
                    self._tag(m)
                    for m in self.library.models.values()
                    if m["kind"] in (*CHAT, "embedding") and m["settings"]["exposed"]
                ]
            }
        )

    async def ps(self, request):
        return web.json_response(
            {
                "models": [
                    {**self._tag(i.model), "size_vram": i.memory, "context_length": i.context, "expires_at": now()}
                    for i in self.scheduler.loaded.values()
                    if i.context
                ]
            }
        )

    async def show(self, request):
        data = await request.json()
        model = self._model(data.get("model") or data.get("name"), *CHAT, "embedding")
        meta = model["meta"]
        able = ["embedding"] if model["kind"] == "embedding" else ["completion"]
        able += [
            n
            for n, ok in (
                ("tools", meta.get("tools")),
                ("vision", model["kind"] == "vision"),
                ("thinking", meta.get("thinking")),
            )
            if ok
        ]
        arch = meta.get("architecture", "")
        return web.json_response(
            {
                **self._tag(model),
                "capabilities": able,
                "modelfile": "",
                "template": "",
                "parameters": "",
                "model_info": {"general.architecture": arch, f"{arch}.context_length": meta.get("context_train")},
            }
        )

    async def pull(self, request):
        data = await request.json()
        self._model(data.get("model") or data.get("name"))  # other models are added in the interface of the app
        return web.json_response({"status": "success"})

    # Ollama
    def _convert(self, model: dict, data: dict, messages: list[dict]) -> dict:
        options = data.get("options") or {}
        body = {"messages": to_openai(messages), "stream": True, "stream_options": {"include_usage": True}}
        names = {
            "num_predict": "max_tokens",
            "repeat_penalty": "repeat_penalty",
            "stop": "stop",
            "seed": "seed",
            **{n: n for n in ("temperature", "top_p", "top_k", "min_p")},
        }
        # num_ctx and keep_alive are ignored on purpose: the app manages both.
        body |= {ours: options[theirs] for theirs, ours in names.items() if options.get(theirs) is not None}
        if body.get("max_tokens", 1) < 0:
            del body["max_tokens"]
        if data.get("tools"):
            body["tools"] = data["tools"]
        if (wanted := data.get("format")) == "json":
            body["response_format"] = {"type": "json_object"}
        elif isinstance(wanted, dict):
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": wanted}}
        return defaults(model, body) | thinking(model, data.get("think"))

    async def _events(self, model: dict, body: dict):
        """Pieces of the answer in the words of Ollama: content, thinking, tool_calls; at the end the numbers."""
        begin = time.monotonic()
        async with self.scheduler.use(model) as instance:
            loaded = time.monotonic()
            calls: dict[int, dict] = {}
            reason, usage, timings, first = "stop", {}, {}, None
            async with self.session.post(f"{instance.url}/v1/chat/completions", json=body, timeout=TIMEOUT) as response:
                if response.status != 200:
                    raise Failure(await error_text(response), response.status)
                async for line in response.content:
                    if not line.startswith(b"data: ") or line.startswith(b"data: [DONE]"):
                        continue
                    event = json.loads(line[6:])
                    if "error" in event:
                        raise Failure(str(event["error"].get("message", event["error"])))
                    usage, timings = event.get("usage") or usage, event.get("timings") or timings
                    for choice in event.get("choices") or []:
                        delta = choice.get("delta") or {}
                        first = first or time.monotonic()
                        piece = {
                            k: v
                            for k, v in (("content", delta.get("content")), ("thinking", delta.get("reasoning_content")))
                            if v
                        }
                        if piece:
                            yield piece
                        for call in delta.get("tool_calls") or []:
                            known = calls.setdefault(call.get("index", 0), {"name": "", "arguments": ""})
                            known["name"] += call["function"].get("name") or ""
                            known["arguments"] += call["function"].get("arguments") or ""
                        reason = choice.get("finish_reason") or reason
            if calls:
                yield {
                    "tool_calls": [
                        {"function": {"name": c["name"], "arguments": parse(c["arguments"])}}
                        for _, c in sorted(calls.items())
                    ]
                }
            end = time.monotonic()
            instance.speed = timings.get("predicted_per_second") or getattr(instance, "speed", None)
            yield {
                "done": {
                    "done_reason": "length" if reason == "length" else "stop",
                    "total_duration": int((end - begin) * 1e9),
                    "load_duration": int((loaded - begin) * 1e9),
                    "prompt_eval_count": usage.get("prompt_tokens", 0),
                    "prompt_eval_duration": int(((first or end) - loaded) * 1e9),
                    "eval_count": usage.get("completion_tokens", 0),
                    "eval_duration": int((end - (first or end)) * 1e9),
                }
            }

    async def _answer(self, request, data: dict, messages: list[dict], wrap):
        model = self._model(data.get("model", ""), *CHAT)
        if not messages:  # clients load a model this way
            async with self.scheduler.use(model):
                pass
            return web.json_response(
                {"model": model["id"], "created_at": now(), **wrap({}), "done": True, "done_reason": "load"}
            )
        events = self._events(model, self._convert(model, data, messages))
        common = {"model": data.get("model") or model["id"]}
        if data.get("stream", True) is False:
            total: dict = {"content": ""}
            numbers: dict = {}
            async for event in events:
                numbers = event.pop("done", numbers)
                for key, value in event.items():
                    total[key] = total[key] + value if key in total else value
            return web.json_response({**common, "created_at": now(), **wrap(total), "done": True, **numbers})
        event = await anext(events)  # errors before the first word still get a proper status
        response = web.StreamResponse(headers={"Content-Type": "application/x-ndjson"})
        await response.prepare(request)
        try:
            while True:
                numbers = event.pop("done", None)
                line = {**common, "created_at": now(), **wrap({"content": "", **event}), "done": numbers is not None}
                await response.write(json.dumps({**line, **(numbers or {})}).encode() + b"\n")
                event = await anext(events)
        except StopAsyncIteration:
            pass
        except (Failure, aiohttp.ClientError) as err:
            await response.write(json.dumps({"error": str(err)}).encode() + b"\n")
        finally:
            await events.aclose()
        return response

    async def chat(self, request):
        data = await request.json()
        return await self._answer(
            request, data, data.get("messages") or [], lambda part: {"message": {"role": "assistant", "content": "", **part}}
        )

    async def generate(self, request):
        data = await request.json()
        messages = []
        if data.get("prompt"):
            messages = [{"role": "user", "content": data["prompt"], "images": data.get("images")}]
            if data.get("system"):
                messages.insert(0, {"role": "system", "content": data["system"]})
        return await self._answer(
            request,
            data,
            messages,
            lambda part: {
                "response": part.get("content", ""),
                **({"thinking": part["thinking"]} if part.get("thinking") else {}),
            },
        )

    async def embed(self, request):
        data = await request.json()
        model = self._model(data.get("model", ""), "embedding")
        async with (
            self.scheduler.use(model) as instance,
            self.session.post(f"{instance.url}/v1/embeddings", json={"input": data["input"]}, timeout=TIMEOUT) as response,
        ):
            if response.status != 200:
                raise Failure(await error_text(response), response.status)
            found = json.loads(await response.read())
        return web.json_response({"model": model["id"], "embeddings": [d["embedding"] for d in found["data"]]})

    # OpenAI
    async def v1_models(self, request):
        return web.json_response(
            {
                "object": "list",
                "data": [
                    {"id": m["id"], "object": "model", "created": 0, "owned_by": m["repo"].split("/")[0]}
                    for m in self.library.models.values()
                    if m["settings"]["exposed"]
                ],
            }
        )

    async def v1_proxy(self, request):
        """llama-server speaks this protocol itself."""
        data = await request.json()
        model = self._model(data.get("model", ""), *(("embedding",) if request.path.endswith("embeddings") else CHAT))
        if model["kind"] != "embedding":
            if "max_completion_tokens" in data:
                data.setdefault("max_tokens", data.pop("max_completion_tokens"))
            data = thinking(model, None) | defaults(model, data)
        async with (
            self.scheduler.use(model) as instance,
            self.session.post(f"{instance.url}{request.path}", json=data, timeout=TIMEOUT) as source,
        ):
            response = web.StreamResponse(status=source.status, headers={"Content-Type": source.headers["Content-Type"]})
            await response.prepare(request)
            async for part in source.content.iter_any():
                await response.write(part)
            await response.write_eof()
            return response

    async def v1_transcribe(self, request):
        form = await request.post()
        model = self._model(str(form.get("model") or ""), "stt")
        audio = await decode(form["file"].file.read())
        found = await self.speech.transcribe(model, audio, str(form.get("language") or ""), str(form.get("prompt") or ""))
        if form.get("response_format") == "text":
            return web.Response(text=found["text"])
        return web.json_response(found)

    async def v1_speak(self, request):
        data = await request.json()
        wanted = str(data.get("voice") or "")
        model, voice, language = self.speech.resolve(wanted)
        if not model:  # the name of a voice alone
            model, voice = self.library.find(str(data.get("model") or ""), "tts") or self._model("", "tts"), wanted
        language = language or str(data.get("language") or "")
        kind = data.get("response_format", "wav")
        if kind not in ("wav", "pcm"):
            raise Failure("response_format must be wav or pcm", 400)
        response = None
        async for rate, part in self.speech.speak(model, data["input"], data.get("speed"), voice=voice, language=language):
            if response is None:
                response = web.StreamResponse(headers={"Content-Type": "audio/wav" if kind == "wav" else "audio/pcm"})
                await response.prepare(request)
                if kind == "wav":
                    await response.write(wav_header(rate))
            await response.write(part)
        if response is None:
            raise Failure("input contains nothing to say", 400)
        await response.write_eof()
        return response


def parse(arguments: str) -> dict:
    try:
        value = json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


async def error_text(response: aiohttp.ClientResponse) -> str:
    text = await response.text()
    try:
        return json.loads(text)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return text[:500]


def wav_header(rate: int, size: int = 0x7FFFFFFF - 36) -> bytes:
    """The length is unknown while speaking, so it is set to the maximum."""
    import struct

    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        size + 36,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        rate,
        rate * 2,
        2,
        16,
        b"data",
        size,
    )


async def decode(data: bytes, rate: int = 16000) -> bytes:
    """Any audio file to 16-bit mono."""

    def convert() -> bytes:
        import io

        import av

        try:
            with av.open(io.BytesIO(data)) as container:
                resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
                frames = [f for frame in container.decode(audio=0) for f in resampler.resample(frame)]
                frames += resampler.resample(None)
                return b"".join(f.to_ndarray().tobytes() for f in frames)
        except (av.error.FFmpegError, IndexError, ValueError) as err:
            raise Failure("This audio file cannot be read.", 400) from err

    return await asyncio.to_thread(convert)
