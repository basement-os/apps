# SPDX-License-Identifier: Apache-2.0
"""Language models that speak: which ones there are and how they are used.

LFM3-Omni, Qwen3-TTS and Chatterbox run completely in llama-server. Orpheus is a Llama model that writes codes for the
decoder SNAC, which turns them into sound.
"""

import asyncio
import base64
import functools
import json
import re
from collections.abc import AsyncIterator
from pathlib import Path

import aiohttp

from .hub import HubError

SNAC = "onnx-community/snac_24khz-ONNX"
CATALOG = {
    "ggml-org/LFM3-Omni-2B-GGUF": {
        "name": "LFM3-Omni 2B",
        "engine": "llama",
        "main": "LFM3-Omni-2B-Q4_K_M.gguf",
        "encoder": "mmproj-LFM3-Omni-2B-Q8_0.gguf",
        "languages": "de en fr es it nl pl pt sv da fi el tr ar he ja ko zh",
        "voices": ["female", "male"],
        "note": "Fastest answers, also without a GPU.",
    },
    "ggml-org/chatterbox-GGUF": {
        "name": "Chatterbox Multilingual",
        "engine": "llama",
        "main": "chatterbox-Q8_0.gguf",
        "encoder": "mmproj-chatterbox-F16.gguf",
        "languages": "de en fr es it nl pl pt sv da fi no el tr ru ar he hi ja ko ms sw zh",
        "voices": ["default"],
        "clone": True,
    },
    "ggml-org/chatterbox-turbo-GGUF": {
        "name": "Chatterbox Turbo",
        "engine": "llama",
        "main": "chatterbox-turbo-Q8_0.gguf",
        "encoder": "mmproj-chatterbox-turbo-F16.gguf",
        "languages": "en",
        "voices": ["default"],
        "clone": True,
    },
    "ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF": {
        "name": "Qwen3-TTS 1.7B",
        "engine": "llama",
        "main": "Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf",
        "encoder": "mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf",
        "languages": "de en fr es it pt ru ja ko zh",
        "voices": [],
        "clone": True,
        "note": "Needs a recording of a voice.",
    },
    "TheVisitorX/Kartoffel_Orpheus-3B_german_natural-v0.1-Q5_K_M-GGUF": {
        "name": "Orpheus 3B Deutsch",
        "engine": "orpheus",
        "main": "kartoffel_orpheus-3b_german_natural-v0.1-q5_k_m.gguf",
        "languages": "de",
        "voices": "Sophie Marie Mia Maria Sophia Lina Lea Julian Jakob Anton Jan Alexander Emil Ben Elias Felix Jonas Noah "
        "Maximilian".split(),
    },
    "unsloth/orpheus-3b-0.1-ft-GGUF": {
        "name": "Orpheus 3B English",
        "engine": "orpheus",
        "main": "orpheus-3b-0.1-ft-Q4_K_M.gguf",
        "languages": "en",
        "voices": "tara leah jess leo dan mia zac zoe".split(),
    },
}
RATE = 24000
RE_RECORDING = re.compile(r"^[\w][\w -]{0,39}$")
MAX_SECONDS = 30


def matches(entry: dict, text: str, language: str) -> bool:
    line = f"{entry['name']} {entry['main']}".lower()
    return (not language or language in entry["languages"].split()) and all(w in line for w in text.lower().split())


class Recordings:
    """Voices that the user recorded, for models that can imitate one."""

    def __init__(self, folder: Path):
        self.folder = folder

    def names(self) -> list[str]:
        return sorted(p.stem for p in self.folder.glob("*.wav"))

    def path(self, name: str) -> Path:
        if not RE_RECORDING.match(name):
            raise HubError("A name has up to 40 letters, digits and spaces.")
        return self.folder / f"{name}.wav"

    def add(self, name: str, samples: bytes) -> None:
        """16-bit mono samples with 24 kHz."""
        import wave

        path = self.path(name)
        if len(samples) < 3 * RATE * 2:
            raise HubError("The recording is too short. 5 to 15 seconds are best.")
        self.folder.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(samples[: MAX_SECONDS * RATE * 2])

    def remove(self, name: str) -> None:
        self.path(name).unlink(missing_ok=True)


def voices(model: dict, recordings: list[str]) -> list[str]:
    """Names of all voices of a model. Piper voices have none."""
    meta = model["meta"]
    return [*meta.get("voices", []), *(recordings if meta.get("clone") else [])]


async def ask_llama(session, url: str, text: str, language: str, voice: str, recordings: Recordings, timeout):
    """Speak with a model that llama-server knows."""
    data = {"input": text, "lang": language, "stream": True, "response_format": "pcm16"}
    if voice in recordings.names():
        data["speaker_ref_b64"] = base64.b64encode(await asyncio.to_thread(recordings.path(voice).read_bytes)).decode()
    elif voice and voice != "default":
        data["voice"] = voice
    # The server closes the connection after a streamed answer.
    async with session.post(f"{url}/tts", json=data, headers={"Connection": "close"}, timeout=timeout) as response:
        if response.status != 200:
            raise aiohttp.ClientError((await response.text())[:300])
        rate = re.search(r"rate=(\d+)", response.headers.get("Content-Type", ""))
        async for part in response.content.iter_any():
            yield int(rate[1]) if rate else RATE, part


# Orpheus: seven codes make one frame of 2048 samples. Each position has its own range of 4096 tokens.
START, BEGIN, END, STOP, FIRST_CODE = [128259], [128000], [128009, 128260, 128261, 128257], 128258, 128266
FRAME = 2048


@functools.lru_cache(maxsize=1)
def decoder(path: str):
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4
    return onnxruntime.InferenceSession(path, options, providers=["CPUExecutionProvider"])


def decode_frames(path: Path, codes: list[int], first: int, last: int) -> bytes:
    """Sound of the frames first to last. The neighbours on both sides avoid clicks at the seams."""
    import numpy

    begin, end = max(0, first - 2), min(len(codes) // 7, last + 1)
    frames = numpy.array(codes[begin * 7 : end * 7], dtype=numpy.int64).reshape(-1, 7)
    layers = (frames[:, [0]], frames[:, [1, 4]], frames[:, [2, 3, 5, 6]])
    session = decoder(str(path))
    found = session.run(None, {i.name: layer.reshape(1, -1) for i, layer in zip(session.get_inputs(), layers, strict=True)})
    samples = found[0].reshape(-1)[(first - begin) * FRAME : (last - begin) * FRAME]
    return (samples.clip(-1, 1) * 32767).astype("<i2").tobytes()


async def ask_orpheus(session, url: str, text: str, voice: str, snac: Path, timeout) -> AsyncIterator[tuple[int, bytes]]:
    async with session.post(
        f"{url}/tokenize", json={"content": f"{voice}: {text}", "add_special": False}, timeout=timeout
    ) as response:
        words = json.loads(await response.read())["tokens"]
    request = {
        "prompt": START + BEGIN + words + END,
        "stream": True,
        "return_tokens": True,
        "n_predict": 200 + 15 * len(text),
        "temperature": 0.6,
        "top_p": 0.9,
        "repeat_penalty": 1.1,
        "cache_prompt": False,
    }
    codes: list[int] = []
    done = 0
    async with session.post(f"{url}/completion", json=request, timeout=timeout) as response:
        if response.status != 200:
            raise aiohttp.ClientError((await response.text())[:300])
        async for line in response.content:
            if not line.startswith(b"data: {"):
                continue
            for token in json.loads(line[6:]).get("tokens") or []:
                code = token - FIRST_CODE - len(codes) % 7 * 4096
                if 0 <= code < 4096:  # anything else breaks the order of a frame and is left out
                    codes.append(code)
            # A frame can be played when the next one is there. Small steps at the start, larger ones later.
            ready = len(codes) // 7 - 1
            if ready - done >= (2 if done < 4 else 6):
                yield RATE, await asyncio.to_thread(decode_frames, snac, codes, done, ready)
                done = ready
    if len(codes) // 7 > done:
        yield RATE, await asyncio.to_thread(decode_frames, snac, codes, done, len(codes) // 7)
