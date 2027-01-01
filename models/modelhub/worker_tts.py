# SPDX-License-Identifier: Apache-2.0
"""Process for one Piper voice. Arguments: port, voice file."""

import asyncio
import sys

from aiohttp import web
from piper_tts import PiperVoice
from piper_tts.config import SynthesisConfig


def main() -> None:
    voice = PiperVoice.load(sys.argv[2])
    lock = asyncio.Lock()

    async def handle(request: web.Request) -> web.StreamResponse:
        """Send each sentence as soon as it is ready: 16-bit mono samples."""
        data = await request.json()
        config = SynthesisConfig(speaker_id=data.get("speaker"), length_scale=1 / max(0.25, min(4, data.get("speed") or 1)))
        response = web.StreamResponse(headers={"X-Rate": str(voice.config.sample_rate)})
        await response.prepare(request)
        chunks = iter(voice.synthesize(data["text"], syn_config=config))
        async with lock:
            while chunk := await asyncio.to_thread(next, chunks, None):
                await response.write(chunk.audio_int16_bytes)
        await response.write_eof()
        return response

    async def prepare(app: web.Application) -> None:
        await asyncio.to_thread(lambda: list(voice.synthesize("Hallo.")))

    app = web.Application()
    app.on_startup.append(prepare)
    app.router.add_get("/health", lambda request: web.Response())
    app.router.add_post("/speak", handle)
    web.run_app(app, host="127.0.0.1", port=int(sys.argv[1]), print=None, access_log=None)


if __name__ == "__main__":
    main()
