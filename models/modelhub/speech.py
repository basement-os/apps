# SPDX-License-Identifier: Apache-2.0
"""Speech for Home Assistant (Wyoming protocol) and for the HTTP interfaces."""

import json
import logging
import re
import time
from collections.abc import AsyncIterator

import aiohttp
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioChunkConverter, AudioStart, AudioStop
from wyoming.error import Error
from wyoming.event import Event
from wyoming.info import AsrModel, AsrProgram, Attribution, Describe, Info, TtsProgram, TtsVoice
from wyoming.server import AsyncEventHandler
from wyoming.tts import Synthesize, SynthesizeChunk, SynthesizeStart, SynthesizeStop, SynthesizeStopped

from .engines import EngineError
from .scheduler import Busy

LOG = logging.getLogger(__name__)
# Languages of Whisper that Home Assistant offers
WHISPER = (
    "af ar az be bg bn bs ca cs cy da de el en es et eu fa fi fr gl gu he hi hr hu hy id is it ja ka kk km kn ko lb lo lt "
    "lv mk ml mn mr ms my ne nl nn no pa pl pt ro ru si sk sl sq sr sv sw ta te th tl tr uk ur uz vi yo zh"
).split()
SENTENCE = re.compile(r"(?<=[.!?:;…。！？])[\"'”»)]*\s+|\n+")
ABBREVIATION = re.compile(
    r"(?:^|\s)(?:\d+|[A-Za-zÄÖÜäöü]|z\.\s?B|d\.\s?h|u\.\s?a|ca|bzw|usw|Dr|Prof|Nr|Str|Mr|Mrs|Ms|St|vs|etc)\.$"
)
MARKUP = re.compile(r"[*_`#]+|\[([^\]]*)\]\([^)]*\)")
TIMEOUT = aiohttp.ClientTimeout(total=None, sock_read=300)


class Sentences:
    """Cut a growing text into sentences, so that speaking starts before the language model is done."""

    def __init__(self):
        self._rest = ""

    def add(self, text: str) -> list[str]:
        self._rest += text
        result, start = [], 0
        for match in SENTENCE.finditer(self._rest):
            part = self._rest[start : match.start()].strip()
            if "\n" not in match[0] and ABBREVIATION.search(part):
                continue
            if part:
                result.append(part)
            start = match.end()
        self._rest = self._rest[start:]
        return result

    def finish(self) -> list[str]:
        rest, self._rest = self._rest.strip(), ""
        return [rest] if rest else []


class Speech:
    def __init__(self, library, scheduler, session: aiohttp.ClientSession):
        self.library, self.scheduler, self.session = library, scheduler, session

    async def transcribe(self, model: dict, audio: bytes, language: str = "", prompt: str = "") -> dict:
        params = {
            "language": model["settings"]["language"] or language.split("-")[0].split("_")[0].lower(),
            "prompt": prompt,
        }
        begin = time.monotonic()
        async with (
            self.scheduler.use(model) as instance,
            self.session.post(f"{instance.url}/transcribe", params=params, data=audio, timeout=TIMEOUT) as response,
        ):
            if response.status != 200:
                raise EngineError("The speech could not be recognized.")
            result = json.loads(await response.read())
            instance.speed = result["duration"] / max(0.001, result["time"])
        LOG.info("%s: %.1f s of speech in %.2f s", model["id"], result["duration"], time.monotonic() - begin)
        return result

    async def speak(
        self, model: dict, text: str, speed: float | None = None, speaker: str | None = None
    ) -> AsyncIterator[tuple[int, bytes]]:
        text = MARKUP.sub(lambda m: m[1] or "", text).strip()
        if not text:
            return
        settings = model["settings"]
        number = int(speaker) if speaker and speaker.isdigit() else settings["speaker"]
        async with (
            self.scheduler.use(model) as instance,
            self.session.post(
                f"{instance.url}/speak",
                json={"text": text, "speed": speed or settings["speed"], "speaker": number},
                timeout=TIMEOUT,
            ) as response,
        ):
            if response.status != 200:
                raise EngineError("The text could not be spoken.")
            rate, rest = int(response.headers["X-Rate"]), b""
            async for part in response.content.iter_any():
                part = rest + part
                rest = part[len(part) // 2 * 2 :]  # a sample has two bytes
                if part := part[: len(part) // 2 * 2]:
                    yield rate, part

    def info(self) -> Info:
        def common(model: dict) -> dict:
            owner = model["repo"].split("/")[0]
            return {
                "name": model["id"],
                "description": model["title"],
                "installed": True,
                "version": None,
                "attribution": Attribution(owner, f"https://huggingface.co/{model['repo']}"),
            }

        program = {
            "name": "Basement Models",
            "description": "Models from Hugging Face",
            "installed": True,
            "version": "1",
            "attribution": Attribution("Basement OS", "https://github.com/basement-os/apps"),
        }
        # Home Assistant takes the first model, so the most important one comes first.
        ready = sorted(
            (m for m in self.library.models.values() if m["settings"]["exposed"]), key=lambda m: -m["settings"]["priority"]
        )
        listeners = [
            AsrModel(
                **common(m),
                languages=[m["settings"]["language"]]
                if m["settings"]["language"]
                else [x for x in m["meta"].get("languages", []) if x in WHISPER] or WHISPER,
            )
            for m in ready
            if m["kind"] == "stt"
        ]
        voices = [TtsVoice(**common(m), languages=m["meta"]["languages"]) for m in ready if m["kind"] == "tts"]
        return Info(
            asr=[AsrProgram(**program, models=listeners)] if listeners else [],
            tts=[TtsProgram(**program, voices=voices, supports_synthesize_streaming=True)] if voices else [],
        )


class Handler(AsyncEventHandler):
    """One connection of Home Assistant."""

    def __init__(self, speech: Speech, *args):
        super().__init__(*args)
        self.speech = speech
        self._request = Transcribe()
        self._audio = bytearray()
        self._converter = AudioChunkConverter(rate=16000, width=2, channels=1)
        self._sentences: Sentences | None = None
        self._voice = None
        self._started = False

    async def handle_event(self, event: Event) -> bool:
        try:
            return await self._handle(event)
        except (EngineError, Busy, aiohttp.ClientError) as err:
            LOG.error("%s", err)
            await self.write_event(Error(text=str(err), code=type(err).__name__).event())
            return False

    async def _handle(self, event: Event) -> bool:
        if Describe.is_type(event.type):
            await self.write_event(self.speech.info().event())
        elif Transcribe.is_type(event.type):
            self._request = Transcribe.from_event(event)
            self._preload()
        elif AudioStart.is_type(event.type):
            self._audio.clear()
        elif AudioChunk.is_type(event.type):
            self._audio += self._converter.convert(AudioChunk.from_event(event)).audio
        elif AudioStop.is_type(event.type):
            model = self._listener()
            # Names of rooms and devices help with words that Whisper does not know.
            words = [
                *(getattr(self._request, "transcript_names", None) or []),
                *(getattr(self._request, "transcript_terms", None) or []),
            ]
            result = await self.speech.transcribe(
                model, bytes(self._audio), self._request.language or "", ", ".join(words)[:600]
            )
            await self.write_event(Transcript(text=result["text"], language=result["language"]).event())
            return False
        elif SynthesizeStart.is_type(event.type):
            self._sentences, self._voice, self._started = Sentences(), SynthesizeStart.from_event(event).voice, False
        elif SynthesizeChunk.is_type(event.type) and self._sentences:
            for sentence in self._sentences.add(SynthesizeChunk.from_event(event).text):
                await self._say(sentence)
        elif SynthesizeStop.is_type(event.type) and self._sentences:
            for sentence in self._sentences.finish():
                await self._say(sentence)
            if self._started:
                await self.write_event(AudioStop().event())
            await self.write_event(SynthesizeStopped().event())
            self._sentences = None
        elif Synthesize.is_type(event.type) and not self._sentences:  # repeats the text for older servers
            request = Synthesize.from_event(event)
            self._voice, self._started = request.voice, False
            await self._say(request.text)
            await self.write_event(AudioStop().event())
        return True

    def _listener(self) -> dict:
        model = self.speech.library.find(self._request.name or "", "stt") or self.speech.library.default("stt")
        if not model:
            raise EngineError("No model for speech recognition is installed.")
        return model

    def _preload(self) -> None:
        """Load the model while the user is still speaking."""
        import asyncio
        import contextlib

        async def load(model: dict) -> None:
            with contextlib.suppress(EngineError, Busy):
                async with self.speech.scheduler.use(model):
                    pass

        self._loading = asyncio.create_task(load(self._listener()))

    async def _say(self, text: str) -> None:
        library, voice = self.speech.library, self._voice
        model = library.find(voice.name, "tts") if voice and voice.name else None
        if not model and voice and voice.language:
            wanted = voice.language.replace("-", "_").lower()
            model = next(
                (
                    m
                    for m in library.models.values()
                    if m["kind"] == "tts" and m["meta"]["languages"][0].lower().startswith(wanted[:2])
                ),
                None,
            )
        model = model or library.default("tts")
        if not model:
            raise EngineError("No voice is installed.")
        async for rate, part in self.speech.speak(model, text, speaker=voice.speaker if voice else None):
            if not self._started:
                self._started = True
                await self.write_event(AudioStart(rate=rate, width=2, channels=1).event())
            await self.write_event(AudioChunk(rate=rate, width=2, channels=1, audio=part).event())
