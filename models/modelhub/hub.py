# SPDX-License-Identifier: Apache-2.0
"""Search Hugging Face and download models."""

import asyncio
import hashlib
import itertools
import json
import os
import re
import shutil
import time
from pathlib import Path
from urllib.parse import quote

import aiohttp

from .gguf import GIB

HUB = os.environ.get("HF_ENDPOINT", "https://huggingface.co")
PIPER = "rhasspy/piper-voices"
SEARCHES = {
    "llm": ({"filter": "gguf", "pipeline_tag": "text-generation"},),
    "vision": ({"filter": "gguf", "pipeline_tag": "image-text-to-text"},),
    "embedding": (
        {"filter": "gguf", "pipeline_tag": "feature-extraction"},
        {"filter": "gguf", "pipeline_tag": "sentence-similarity"},
    ),
    "stt": ({"pipeline_tag": "automatic-speech-recognition"},),
}
# The trend of Hugging Face is full of experiments. These publishers convert or make the well-known models.
PUBLISHERS = {
    "llm": ("unsloth", "ggml-org", "bartowski", "mkenfenheuer"),
    "vision": ("unsloth", "ggml-org", "mkenfenheuer"),
    "embedding": ("ggml-org", "unsloth", "nomic-ai"),
    "stt": ("Systran", "deepdml", "distil-whisper", "mkenfenheuer"),
}
SORTS = {"trending": "trendingScore", "downloads": "downloads", "likes": "likes", "new": "createdAt"}
RE_REPO = re.compile(r"^[\w][\w.-]{0,95}/[\w][\w.-]{0,95}$")
RE_SPLIT = re.compile(r"-(\d{5})-of-(\d{5})\.gguf$")
RE_QUANT = re.compile(r"(?:^|[-_.])((?:UD-)?(?:I?Q\d[\w]*|BF16|F16|F32|FP16|TQ\d\w*|MXFP4\w*))$", re.IGNORECASE)
RE_DRAFT = re.compile(r"(?:^|[/_.-])(dflash|mtp|eagle3)(?:[/_.-]|$)", re.IGNORECASE)
# Not every repository with this format carries the tag for it.
RE_CT2 = re.compile(r"(?:^|[-_.])(ct2|ctranslate2)(?:[-_.]|$)|faster-(?:distil-)?whisper", re.IGNORECASE)
RE_SKIP = re.compile(r"imatrix|vocab|(?:^|/)lora", re.IGNORECASE)
# 4 bits are the best compromise between speed and quality.
PREFERRED = ("Q4_K_M", "UD-Q4_K_XL", "UD-Q4_K_M", "Q4_K_S", "MXFP4", "Q4_0", "IQ4_XS", "UD-IQ4_XS", "Q5_K_M", "Q5_K_S")
CHUNK = 32 * 1024**2
CONNECTIONS = 8


class HubError(Exception):
    """A message for the user."""


def check_repo(repo: str) -> str:
    if not RE_REPO.match(repo) or ".." in repo:
        raise HubError("Invalid repository name")
    return repo


def check_path(path: str) -> str:
    if path.startswith("/") or "\\" in path or any(p in ("", ".", "..") for p in path.split("/")):
        raise HubError("Invalid file name")
    return path


def variants(files: list[dict]) -> dict:
    """Sort the GGUF files of a repository: versions of the model, image encoder and draft model."""
    groups: dict[str, list[dict]] = {}
    encoders, drafts = [], []
    for file in files:
        name = file["path"]
        if not name.lower().endswith(".gguf") or RE_SKIP.search(name):
            continue
        base = name.rsplit("/", 1)[-1]
        if "mmproj" in base.lower():
            encoders.append(file)
        elif match := RE_DRAFT.search(base) or RE_DRAFT.search(name):
            drafts.append({**file, "type": f"draft-{match[1].lower()}"})
        else:
            groups.setdefault(RE_SPLIT.sub(".gguf", name), []).append(file)
    result = []
    for name, parts in groups.items():
        parts.sort(key=lambda f: f["path"])
        split = RE_SPLIT.search(parts[0]["path"])
        if split and len(parts) != int(split[2]):
            continue  # incomplete upload
        stem = name.rsplit("/", 1)[-1][:-5]
        quant = RE_QUANT.search(stem)
        result.append(
            {
                "name": quant[1].upper() if quant else stem,
                "quant": quant[1].upper() if quant else "",
                "path": name,
                "files": parts,
                "size": sum(f["size"] for f in parts),
            }
        )
    # Some repositories hold several models, for example one per language. Then the file name tells them apart.
    names = [v["name"] for v in result]
    for variant in result:
        if names.count(variant["name"]) > 1:
            variant["name"] = variant["path"][:-5]
    result.sort(key=lambda v: (v["size"], v["path"]))

    def wanted(file: dict, *order: str) -> tuple:
        name = file["path"].upper()
        return next((i for i, q in enumerate(order) if q in name), len(order)), file["size"]

    encoder = min(encoders, key=lambda f: (("BF16" in f["path"].upper()), *wanted(f, "F16", "Q8")), default=None)
    draft = min(drafts, key=lambda f: (f["type"] != "draft-dflash", *wanted(f, "Q8_0", "Q4_K")), default=None)
    return {"variants": result, "encoder": encoder, "draft": draft}


def version(variant: dict) -> list:
    """Order file names by the numbers in them: v9 before v36."""
    return [(int(p), "") if p.isdigit() else (-1, p) for p in re.split(r"(\d+)", variant["path"].rsplit("/", 1)[-1])]


def recommend(found: list[dict], budget: int, extra: int = 0, language: str = "") -> str | None:
    """A 4-bit version if it fits with room for the context, otherwise the largest that does."""
    for folder in (language, "en"):  # a folder per language
        if own := [v for v in found if folder and v["path"].split("/")[0].lower() == folder]:
            found = own
            break
    fitting = [v for v in found if v["size"] + extra + 1.5 * GIB <= budget]
    for name in PREFERRED:
        if same := [v for v in fitting if v["quant"] == name]:
            return max(same, key=version)["name"]
    if fitting:
        return fitting[-1]["name"]
    return found[0]["name"] if found else None


class Hub:
    def __init__(self, session: aiohttp.ClientSession, token: str = ""):
        self.session = session
        self.headers = {"User-Agent": "basement-models", **({"Authorization": f"Bearer {token}"} if token else {})}
        self._voices: tuple[float, dict] | None = None
        self._speakers: dict[str, dict] = {}

    async def _json(self, path: str, params=None):
        try:
            async with self.session.get(
                HUB + path, params=params, headers=self.headers, timeout=aiohttp.ClientTimeout(total=30)
            ) as response:
                if response.status in (401, 403):
                    raise HubError("This model needs a Hugging Face token whose account accepted its terms.")
                if response.status == 404:
                    raise HubError("Hugging Face does not know this model.")
                if response.status >= 400:
                    raise HubError(f"Hugging Face answers with error {response.status}.")
                return json.loads(await response.read())
        except (aiohttp.ClientError, TimeoutError) as err:
            raise HubError("Hugging Face does not answer. Check the internet connection.") from err

    async def search(
        self, kind: str, text: str = "", sort: str = "recommended", language: str = "", limit: int = 30
    ) -> list[dict]:
        if kind == "tts":
            return [*await self._search_speakers(text, language), *await self._search_voices(text, language)]
        if kind not in SEARCHES:
            raise HubError("Unknown kind of model")
        found: dict[str, dict] = {}
        queries = SEARCHES[kind]
        text = text.strip()
        if text:  # everybody, and also repositories whose author did not fill in the kind of model
            queries = [{k: v for k, v in q.items() if k != "pipeline_tag" or kind == "stt"} for q in queries[:1]]
            sort = "trending" if sort == "recommended" else sort
        elif sort == "recommended":
            queries = [{**q, "author": a} for q in queries for a in PUBLISHERS[kind]]
            sort, limit = "trending" if kind != "stt" else "downloads", 12 if kind != "stt" else 40

        async def ask(query: dict) -> list[dict]:
            params = [*query.items(), ("sort", SORTS.get(sort, "trendingScore")), ("limit", str(limit))]
            params += [
                ("expand[]", e) for e in ("downloads", "likes", "gated", "pipeline_tag", "tags", "lastModified", "gguf")
            ]
            if text:
                params.append(("search", text))
            return await self._json("/api/models", params)

        # One by one from each answer, so that every publisher is near the top.
        answers = await asyncio.gather(*(ask(query) for query in queries))
        for row in itertools.zip_longest(*answers):
            for item in filter(None, row):
                tags, tagged = item.get("tags", []), item.get("pipeline_tag")
                if kind == "stt" and not ("ctranslate2" in tags or RE_CT2.search(item["id"])):
                    continue
                if text and tagged and tagged not in {q.get("pipeline_tag") for q in SEARCHES[kind]}:
                    continue
                if re.search(r"(?:^|[-_])lora(?:[-_]|$)", item["id"].split("/")[1], re.IGNORECASE):
                    continue  # an addition to a model, not a model
                gguf = item.get("gguf") or {}
                found[item["id"]] = {
                    "repo": item["id"],
                    "downloads": item.get("downloads", 0),
                    "likes": item.get("likes", 0),
                    "gated": bool(item.get("gated")),
                    "updated": item.get("lastModified"),
                    "context": gguf.get("context_length"),
                    "architecture": gguf.get("architecture"),
                    "tools": "tools" in (gguf.get("chat_template") or ""),
                    "license": next((t[8:] for t in item.get("tags", []) if t.startswith("license:")), None),
                }
        return list(found.values())

    async def details(self, repo: str, kind: str, budget: int, language: str = "") -> dict:
        data = await self._json(f"/api/models/{check_repo(repo)}", {"blobs": "true"})
        files = [
            {"path": s["rfilename"], "size": s.get("size") or 0, "sha256": (s.get("lfs") or {}).get("sha256")}
            for s in data.get("siblings", [])
        ]
        result = {
            "repo": repo,
            "revision": data["sha"],
            "gated": bool(data.get("gated")),
            "kind": kind,
            "encoder": None,
            "draft": None,
            "url": f"{HUB}/{repo}",
            "license": (data.get("cardData") or {}).get("license"),
            "languages": languages(data.get("tags", [])),
        }
        if kind == "stt":
            if not any(f["path"] == "model.bin" for f in files):
                raise HubError(
                    "This model has no CTranslate2 format. Look for repositories with 'faster-whisper' in the name."
                )
            files = [f for f in files if re.fullmatch(r"(model\.bin|[\w.-]+\.(json|txt))", f["path"])]
            result["variants"] = [{"name": "default", "path": "", "files": files, "size": sum(f["size"] for f in files)}]
            result["recommended"] = "default"
            return result
        result |= variants(files)
        if kind != "embedding" and result["encoder"]:
            result["kind"] = "vision"
        if not result["variants"]:
            raise HubError("This repository contains no model in the GGUF format.")
        result["recommended"] = recommend(result["variants"], budget, (result["encoder"] or {}).get("size", 0), language)
        return result

    async def speaker(self, repo: str) -> dict:
        """Files of a language model that speaks."""
        from .voices import CATALOG, SNAC

        if repo not in CATALOG:
            raise HubError("Unknown voice")
        if repo not in self._speakers:
            entry, files = CATALOG[repo], []
            wanted = [(repo, entry["main"]), (repo, entry.get("encoder"))]
            if entry["engine"] == "orpheus":
                wanted.append((SNAC, "onnx/decoder_model.onnx"))
            for source, path in wanted:
                if path:
                    data = await self._json(f"/api/models/{source}", {"blobs": "true"})
                    found = next((s for s in data["siblings"] if s["rfilename"] == path), None)
                    if not found:
                        raise HubError("Hugging Face does not know this model.")
                    checksum = (found.get("lfs") or {}).get("sha256")
                    files.append(
                        {"path": path, "size": found["size"], "sha256": checksum, "repo": source, "revision": data["sha"]}
                    )
            license_ = (data.get("cardData") or {}).get("license") if entry["engine"] == "llama" else None
            self._speakers[repo] = {**entry, "files": files, "size": sum(f["size"] for f in files), "license": license_}
        return self._speakers[repo]

    async def _search_speakers(self, text: str, language: str) -> list[dict]:
        from .voices import CATALOG, matches

        async def describe(repo: str) -> dict | None:
            try:
                found = await self.speaker(repo)
            except HubError:
                return None  # one missing model must not hide the others
            keys = ("name", "size", "license", "engine")
            return {
                "repo": repo,
                "speaker": True,
                **{k: found[k] for k in keys},
                "languages": found["languages"].split(),
                "voices": len(found["voices"]),
                "clone": bool(found.get("clone")),
                "note": found.get("note"),
            }

        repos = [repo for repo, entry in CATALOG.items() if matches(entry, text, language)]
        return [item for item in await asyncio.gather(*map(describe, repos)) if item]

    async def _search_voices(self, text: str, language: str) -> list[dict]:
        if not self._voices or self._voices[0] < time.monotonic() - 3600:
            self._voices = (time.monotonic(), await self._json(f"/{PIPER}/resolve/main/voices.json"))
        words = text.lower().split()
        result = []
        for key, voice in self._voices[1].items():
            lang = voice["language"]
            line = f"{key} {lang['name_english']} {lang['name_native']} {lang['country_english']}".lower()
            if language and lang["family"] != language or not all(w in line for w in words):
                continue
            files = [
                {"path": p, "size": f["size_bytes"], "sha256": None}
                for p, f in voice["files"].items()
                if p.endswith((".onnx", ".onnx.json"))
            ]
            result.append(
                {
                    "repo": PIPER,
                    "voice": key,
                    "name": voice["name"],
                    "quality": voice["quality"],
                    "language": lang["code"],
                    "language_name": f"{lang['name_native']} ({lang['country_english']})",
                    "speakers": voice["num_speakers"],
                    "files": files,
                    "size": sum(f["size"] for f in files),
                }
            )
        order = {"high": 0, "medium": 1, "low": 2, "x_low": 3}
        return sorted(result, key=lambda v: (v["language"], order.get(v["quality"], 4), v["name"]))

    async def voice(self, key: str) -> dict:
        found = next((v for v in await self._search_voices("", "") if v["voice"] == key), None)
        if not found:
            raise HubError("Unknown voice")
        return found

    async def download(self, repo: str, revision: str, files: list[dict], target: Path, progress) -> None:
        """Load files in parallel pieces. A second attempt continues where the first one stopped."""
        check_repo(repo)
        total = sum(f["size"] for f in files)
        target.mkdir(parents=True, exist_ok=True)
        missing = sum(f["size"] for f in files if not (target / check_path(f["path"])).exists())
        if shutil.disk_usage(target).free < missing + 2 * GIB:
            raise HubError("There is not enough free disk space for this model.")
        done = 0
        for file in files:
            path = target / file["path"]
            if path.exists() and (not file["size"] or path.stat().st_size == file["size"]):
                done += file["size"]
                progress(done, total)
                continue
            base = done

            def report(loaded: int, base: int = base) -> None:
                progress(base + loaded, total)

            path.parent.mkdir(parents=True, exist_ok=True)
            source = f"{HUB}/{check_repo(file.get('repo', repo))}/resolve/{quote(file.get('revision', revision))}"
            await self._download_file(f"{source}/{quote(file['path'])}", path, file, report)
            done += file["size"]

    async def _download_file(self, url: str, path: Path, file: dict, report) -> None:
        part, state_path = path.with_name(path.name + ".part"), path.with_name(path.name + ".state")
        size = file["size"]
        finished: set[int] = set()
        if part.exists() and state_path.exists():
            finished = set(json.loads(state_path.read_text()))
        else:
            with part.open("wb") as out:
                out.truncate(size)
        loaded = sum(min(CHUNK, size - i * CHUNK) for i in finished)
        pending = [i for i in range((size + CHUNK - 1) // CHUNK) if i not in finished]
        handle = os.open(part, os.O_WRONLY)

        async def worker() -> None:
            nonlocal loaded
            while pending:
                index = pending.pop(0)
                for attempt in range(6):
                    got = 0
                    start, end = index * CHUNK, min(size, (index + 1) * CHUNK)
                    try:
                        async with self.session.get(
                            url,
                            headers={**self.headers, "Range": f"bytes={start}-{end - 1}"},
                            timeout=aiohttp.ClientTimeout(total=None, connect=20, sock_read=60),
                        ) as response:
                            if response.status in (401, 403):
                                raise HubError("This model needs a Hugging Face token whose account accepted its terms.")
                            if response.status != 206 and not (response.status == 200 and end - start == size):
                                raise aiohttp.ClientError(f"status {response.status}")
                            async for data in response.content.iter_chunked(1 << 20):
                                await asyncio.to_thread(os.pwrite, handle, data, start + got)
                                got += len(data)
                                loaded += len(data)
                                report(loaded)
                            if got != end - start:
                                raise aiohttp.ClientError("connection closed early")
                        break
                    except (aiohttp.ClientError, TimeoutError) as err:
                        loaded -= got
                        if attempt == 5:
                            raise HubError(f"The download stopped: {err}. Start it again to continue.") from err
                        await asyncio.sleep(2**attempt)
                finished.add(index)
                state_path.write_text(json.dumps(sorted(finished)))

        try:
            async with asyncio.TaskGroup() as group:
                for _ in range(min(CONNECTIONS, len(pending))):
                    group.create_task(worker())
        except* HubError as errors:
            raise errors.exceptions[0] from None
        finally:
            os.close(handle)
        if file.get("sha256") and await asyncio.to_thread(sha256, part) != file["sha256"]:
            part.unlink()
            state_path.unlink(missing_ok=True)
            raise HubError("The downloaded file is damaged. Start the download again.")
        part.rename(path)
        state_path.unlink(missing_ok=True)


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def languages(tags: list[str]) -> list[str]:
    return [t for t in tags if re.fullmatch(r"[a-z]{2}", t)]
