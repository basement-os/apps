# SPDX-License-Identifier: Apache-2.0
"""Read the header of GGUF files and estimate how much memory a language model needs."""

import struct
from pathlib import Path

GIB = 1024**3
MIB = 1024**2
SCALARS = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
STRING, ARRAY = 8, 9
# Longer lists are vocabularies, which are of no use here.
MAX_LIST = 4096


def read_metadata(path: Path) -> dict:
    """All key-value pairs without long lists."""
    with path.open("rb") as file:

        def scalar(fmt: str):
            return struct.unpack(fmt, file.read(struct.calcsize(fmt)))[0]

        def text() -> str:
            length = scalar("<Q")
            if length > 64 * MIB:
                raise ValueError("damaged GGUF file")
            return file.read(length).decode("utf-8", "replace")

        def value(kind: int):
            if kind in SCALARS:
                return scalar(SCALARS[kind])
            if kind == STRING:
                return text()
            if kind != ARRAY:
                raise ValueError(f"unknown GGUF type {kind}")
            inner, count = scalar("<I"), scalar("<Q")
            if inner in SCALARS and count > MAX_LIST:
                file.seek(struct.calcsize(SCALARS[inner]) * count, 1)
                return None
            items = [value(inner) for _ in range(count)]
            return items if count <= MAX_LIST else None

        if file.read(4) != b"GGUF":
            raise ValueError("not a GGUF file")
        if scalar("<I") < 2:
            raise ValueError("GGUF version 1 is not supported")
        scalar("<Q")  # number of tensors
        return {text(): value(scalar("<I")) for _ in range(scalar("<Q"))}


def summary(metadata: dict) -> dict:
    """The few values that matter for memory and features."""
    arch = metadata.get("general.architecture", "")

    def get(key: str, default=None):
        return metadata.get(f"{arch}.{key}", default)

    layers = get("block_count", 0) or 0
    heads = get("attention.head_count", 0) or 0
    heads = max(heads) if isinstance(heads, list) else heads
    kv_heads = get("attention.head_count_kv", heads)
    kv_heads = kv_heads if isinstance(kv_heads, list) else [kv_heads] * layers
    size = (get("embedding_length", 0) or 0) // heads if heads else 0
    template = metadata.get("tokenizer.chat_template") or ""
    return {
        "architecture": arch,
        "context_train": get("context_length", 0) or 0,
        "layers": layers,
        # Bytes that one token occupies in the cache with 16-bit values
        "kv_bytes": sum(h or 0 for h in kv_heads)
        * ((get("attention.key_length") or size) + (get("attention.value_length") or size))
        * 2,
        "tools": "tools" in template,
        "thinking": any(w in template for w in ("enable_thinking", "<think>", "reasoning")),
        "mtp": bool(get("nextn_predict_layers")),
    }


def llm_memory(weights: int, meta: dict, context: int, cache_type: str = "f16", extra: int = 0) -> int:
    """Estimated bytes on the GPU. extra: image encoder and draft model."""
    cache = meta.get("kv_bytes", 0) * context * (0.53 if cache_type == "q8_0" else 1)
    return int(weights + extra * 1.1 + cache + 700 * MIB)


def auto_context(weights: int, meta: dict, budget: int, cache_type: str = "f16", extra: int = 0) -> int:
    """The largest useful context that still leaves the whole model on the GPU."""
    limit = meta.get("context_train") or 8192
    for context in (32768, 24576, 16384, 12288, 8192):
        if context <= limit and llm_memory(weights, meta, context, cache_type, extra) <= budget * 0.92:
            return context
    return min(8192, limit)
