# SPDX-License-Identifier: Apache-2.0
"""Process for one speech-to-text model. Arguments: port, folder, device, compute type, beam size, threads."""

import asyncio
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy
from aiohttp import web
from faster_whisper import WhisperModel

RATE = 16000


def main() -> None:
    port, folder, device, compute, beam, threads = sys.argv[1:]
    model = WhisperModel(folder, device=device, compute_type=compute, cpu_threads=int(threads), local_files_only=True)
    pool = ThreadPoolExecutor(1)

    def transcribe(audio: numpy.ndarray, language: str | None, prompt: str | None) -> dict:
        begin = time.monotonic()
        segments, info = model.transcribe(
            audio,
            language=language,
            beam_size=int(beam),
            initial_prompt=prompt,
            vad_filter=True,
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        text = "".join(s.text for s in segments).strip()
        return {"text": text, "language": info.language, "duration": info.duration, "time": time.monotonic() - begin}

    async def run(audio, language=None, prompt=None):
        return await asyncio.get_running_loop().run_in_executor(pool, transcribe, audio, language, prompt)

    async def handle(request: web.Request) -> web.Response:
        """Body: 16-bit mono samples at 16 kHz."""
        audio = numpy.frombuffer(await request.read(), dtype="<i2").astype(numpy.float32) / 32768
        language = request.query.get("language") or None
        if language and (not model.model.is_multilingual or language not in model.supported_languages):
            language = None
        return web.json_response(await run(audio, language, request.query.get("prompt") or None))

    async def prepare(app: web.Application) -> None:
        # The first run is slow because the driver translates its programs. Do that before somebody speaks.
        noise = numpy.random.default_rng(0).normal(0, 0.01, RATE).astype(numpy.float32)
        await asyncio.get_running_loop().run_in_executor(
            pool, lambda: list(model.transcribe(noise, language="en", beam_size=int(beam), vad_filter=False)[0])
        )

    app = web.Application(client_max_size=1 << 30)
    app.on_startup.append(prepare)
    app.router.add_get("/health", lambda request: web.Response())
    app.router.add_post("/transcribe", handle)
    web.run_app(app, host="127.0.0.1", port=int(port), print=None, access_log=None)


if __name__ == "__main__":
    main()
