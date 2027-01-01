# SPDX-License-Identifier: Apache-2.0
"""The installed models: download, settings, removal."""

import asyncio
import json
import logging
import re
import shutil
from pathlib import Path

from .gguf import GIB, llm_memory, read_metadata, summary
from .hub import PIPER, Hub, HubError
from .voices import Recordings

LOG = logging.getLogger(__name__)
DEFAULTS = {
    "priority": 3,
    "pinned": False,
    "keep_alive": 30,
    "device": "auto",
    "threads": 0,
    "exposed": True,
    # Language models. None: the model's own default
    "context": 0,
    "parallel": 2,
    "cache_type": "f16",
    "draft": True,
    "thinking": "auto",
    "temperature": None,
    "top_p": None,
    "top_k": None,
    "min_p": None,
    "repeat_penalty": None,
    "max_tokens": None,
    # Speech
    "compute": "auto",
    "beam_size": 0,
    "language": "",
    "speed": 1.0,
    "speaker": None,
    "voice": "",
}
LIMITS = {
    "priority": (1, 5),
    "keep_alive": (-1, 10080),
    "threads": (0, 256),
    "context": (0, 1 << 21),
    "parallel": (1, 16),
    "temperature": (0, 2),
    "top_p": (0, 1),
    "top_k": (0, 1000),
    "min_p": (0, 1),
    "repeat_penalty": (0.5, 2),
    "max_tokens": (1, 1 << 20),
    "beam_size": (0, 10),
    "speed": (0.25, 4),
    "speaker": (0, 10000),
}
CHOICES = {
    "device": ("auto", "cpu"),
    "cache_type": ("f16", "q8_0"),
    "thinking": ("auto", "on", "off"),
    "compute": ("auto", "float16", "int8_float16", "int8"),
}
NULLABLE = {k for k, v in DEFAULTS.items() if v is None}


def check_settings(data: dict) -> dict:
    """Only known settings with valid values."""
    result = {}
    for name, value in data.items():
        if name not in DEFAULTS:
            continue
        if name in NULLABLE and value in (None, ""):
            result[name] = None
        elif name in LIMITS:
            low, high = LIMITS[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise HubError(f"{name} must be between {low} and {high}")
            whole = isinstance(DEFAULTS[name], int) or name in ("top_k", "max_tokens", "speaker")
            result[name] = int(value) if whole else float(value)
        elif name in CHOICES:
            if value not in CHOICES[name]:
                raise HubError(f"Invalid value for {name}")
            result[name] = value
        elif isinstance(DEFAULTS[name], bool):
            result[name] = bool(value)
        elif name == "language":
            if not re.fullmatch(r"([a-z]{2,3})?", str(value)):
                raise HubError("Invalid language")
            result[name] = str(value)
        elif name == "voice":
            result[name] = str(value)[:40]
    return result


class Library:
    def __init__(self, folder: Path, hub: Hub, gpu, notify=lambda: None):
        self.folder, self.hub, self.gpu, self.notify = folder, hub, gpu, notify
        self.files = folder / "models"
        self._path = folder / "models.json"
        self.models: dict[str, dict] = json.loads(self._path.read_text()) if self._path.exists() else {}
        for model in self.models.values():  # settings of a newer version
            model["settings"] = {**DEFAULTS, **model["settings"]}
        self.downloads: dict[str, dict] = {}
        self.recordings = Recordings(folder / "recordings")

    def restore(self) -> None:
        """Continue interrupted downloads and load missing files again. Backups contain the list, not the files."""
        for model in list(self.models.values()):
            folder = self.files / model["folder"]
            if model["id"] in self.downloads or all((folder / f["path"]).exists() for f in model["files"]):
                continue
            del self.models[model["id"]]
            self._start(model)

    def _start(self, model: dict) -> None:
        entry = {
            "id": model["id"],
            "kind": model["kind"],
            "title": model["title"],
            "done": 0,
            "total": sum(f["size"] for f in model["files"]),
            "error": None,
            "model": model,
            "cancelled": False,
        }
        entry["task"] = asyncio.create_task(self._download(model, entry))
        self.downloads[model["id"]] = entry
        self.notify()

    def save(self) -> None:
        temporary = self._path.with_suffix(".tmp")
        everything = {k: d["model"] for k, d in self.downloads.items() if not d["cancelled"]} | self.models
        temporary.write_text(json.dumps(everything, indent=1, ensure_ascii=False))
        temporary.replace(self._path)

    def find(self, name: str, *kinds: str) -> dict | None:
        """Find by name as Ollama clients write it: 'model', 'model:tag' or ':latest'."""
        ready = [m for m in self.models.values() if not kinds or m["kind"] in kinds]
        name = name.lower()
        for wanted in (name, name.removesuffix(":latest")):
            if found := next((m for m in ready if wanted in (m["id"], m["id"].split(":")[0])), None):
                return found
        return None

    def default(self, *kinds: str) -> dict | None:
        """The most important model of a kind."""
        ready = [m for m in self.models.values() if m["kind"] in kinds]
        return max(ready, key=lambda m: (m["settings"]["priority"], m["settings"]["pinned"]), default=None)

    async def add(self, repo: str, kind: str, variant: str = "", voice: str = "", language: str = "") -> str:
        """Start a download and return the id of the model."""
        if kind == "tts" and not voice:
            found = await self.hub.speaker(repo)
            files = {f["path"]: f for f in found["files"]}
            model_id = re.sub(r"[^a-z0-9.]+", "-", found["name"].lower())
            model = {
                "repo": repo,
                "revision": found["files"][0]["revision"],
                "folder": repo.replace("/", "--"),
                "files": found["files"],
                "size": found["size"],
                "main": found["main"],
                "title": found["name"],
                "meta": {
                    "engine": found["engine"],
                    "languages": found["languages"].split(),
                    "voices": found["voices"],
                    "clone": bool(found.get("clone")),
                },
                "encoder": files.get(found.get("encoder")),
                "draft": None,
            }
        elif kind == "tts":
            found = await self.hub.voice(voice)
            model_id = voice.lower()
            model = {
                "repo": PIPER,
                "revision": "main",
                "folder": "voices",
                "files": found["files"],
                "size": found["size"],
                "main": next(f["path"] for f in found["files"] if f["path"].endswith(".onnx")),
                "title": f"{found['name']} ({found['language']}, {found['quality']})",
                "meta": {"languages": [found["language"]], "speakers": found["speakers"]},
                "encoder": None,
                "draft": None,
            }
        else:
            details = await self.hub.details(repo, kind, self.gpu.last.total, language)
            name = variant or details["recommended"]
            found = next((v for v in details["variants"] if v["name"] == name), None)
            if not found:
                raise HubError("This version does not exist.")
            kind = details["kind"]
            base = re.sub(r"[-_.]?gguf$", "", repo.split("/")[1], flags=re.IGNORECASE)
            tag = re.sub(r"[^a-z0-9._-]+", "-", name.lower())
            model_id = re.sub(r"[^a-z0-9._-]+", "-", base.lower()) + ("" if kind == "stt" else f":{tag}")
            # The same name from another author
            if (other := self.models.get(model_id)) and other["repo"] != repo:
                model_id = f"{repo.split('/')[0].lower()}-{model_id}"
            encoder, draft = (
                details["encoder"] if kind == "vision" else None,
                details["draft"] if kind != "embedding" else None,
            )
            model = {
                "repo": repo,
                "revision": details["revision"],
                "folder": repo.replace("/", "--"),
                "files": [*found["files"], *(f for f in (encoder, draft) if f)],
                "size": found["size"],
                "main": found["files"][0]["path"],
                "title": base + ("" if kind == "stt" else f" {name}"),
                "meta": {"languages": details["languages"]},
                "encoder": encoder,
                "draft": draft,
            }
        if model_id in self.models:
            raise HubError("This model is already installed.")
        if self.downloads.get(model_id, {}).get("error") is None and model_id in self.downloads:
            raise HubError("This model is already being loaded.")
        model |= {"id": model_id, "kind": kind, "settings": dict(DEFAULTS), "measured": {}}
        if "engine" in model["meta"]:  # Home Assistant does not always say which language a text has
            known = model["meta"]["languages"]
            model["settings"]["language"] = language if language in known else known[0]
        self._start(model)
        self.save()
        return model_id

    async def _download(self, model: dict, entry: dict) -> None:
        target = self.files / model["folder"]

        def progress(done: int, total: int) -> None:
            if done - entry["done"] > total // 200 or done == total:
                entry["done"] = done
                self.notify()

        try:
            await self.hub.download(model["repo"], model["revision"], model["files"], target, progress)
            if model["kind"] in ("llm", "vision", "embedding"):
                model["meta"] |= summary(await asyncio.to_thread(read_metadata, target / model["main"]))
            self.models[model["id"]] = model
            del self.downloads[model["id"]]
            self.save()
        except (HubError, OSError, ValueError) as err:
            LOG.warning("Download of %s failed: %s", model["id"], err)
            entry["error"] = str(err)
        except asyncio.CancelledError:
            if entry["cancelled"]:  # otherwise the app stops and continues after the next start
                self.downloads.pop(model["id"], None)
                self._delete_files(model)
            raise
        finally:
            self.notify()

    def cancel(self, model_id: str) -> None:
        if entry := self.downloads.get(model_id):
            entry["cancelled"] = True
            if entry["task"].done():
                del self.downloads[model_id]
                self._delete_files(entry["model"])
            entry["task"].cancel()
            self.save()
            self.notify()

    def retry(self, model_id: str) -> None:
        if self.downloads[model_id]["error"]:
            self._start(self.downloads[model_id]["model"])

    def configure(self, model_id: str, data: dict) -> dict:
        model = self.models[model_id]
        # A new dictionary: running instances compare it with the one they were started with.
        model["settings"] = {**model["settings"], **check_settings(data)}
        self.save()
        self.notify()
        return model

    def remove(self, model_id: str) -> None:
        model = self.models.pop(model_id)
        self.save()
        self._delete_files(model)
        self.notify()

    def _delete_files(self, model: dict) -> None:
        """Delete what no other model uses, such as a shared image encoder."""
        folder = self.files / model["folder"]
        used = {f["path"] for m in self.models.values() if m["folder"] == model["folder"] for f in m["files"]}
        for file in model["files"]:
            if file["path"] not in used:
                for suffix in ("", ".part", ".state"):
                    (folder / f"{file['path']}{suffix}").unlink(missing_ok=True)
        for path in sorted(folder.rglob("*"), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    def fit(self, size: int, meta: dict | None = None) -> str:
        """'gpu': completely on the GPU, 'partly': slower with the processor's help, 'no': too large."""
        from .gpu import system_memory

        need = llm_memory(size, meta or {}, 8192) + (0 if meta else GIB)
        if need <= self.gpu.last.total:
            return "gpu"
        return "partly" if need <= self.gpu.last.total + system_memory().total * 0.7 else "no"

    def disk(self) -> dict:
        usage = shutil.disk_usage(self.folder)
        return {"free": usage.free, "total": usage.total}
