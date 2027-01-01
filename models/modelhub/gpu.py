# SPDX-License-Identifier: Apache-2.0
"""Which GPU does this container have, and how much of its memory is free?"""

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path

from .gguf import GIB, MIB

MARGIN = 400 * MIB  # for the desktop, the driver and other apps


@dataclass
class Memory:
    total: int = 0
    free: int = 0
    load: float | None = None


class Gpu:
    def __init__(self, vendor: str | None, name: str, path: Path | None = None):
        self.vendor, self.name, self._path = vendor, name, path
        self.last = Memory()

    async def memory(self) -> Memory:
        if self.vendor == "nvidia":
            row = (await query("memory.total,memory.free,utilization.gpu"))[0]
            total, free, load = (float(v) if re.fullmatch(r"[\d.]+", v) else 0 for v in row)
            self.last = Memory(int(total * MIB), int(free * MIB), load)
        elif self.vendor and self._path and (total := number(self._path / "mem_info_vram_total")):
            used = number(self._path / "mem_info_vram_used") or 0
            self.last = Memory(total, total - used, number(self._path / "gpu_busy_percent"))
        elif self.vendor:  # a GPU in the processor shares the memory of the computer
            ram = system_memory()
            total = int(ram.total * 0.6)
            self.last = Memory(total, min(total, max(0, ram.free - 2 * GIB)))
        return self.last

    async def free(self) -> int:
        return max(0, (await self.memory()).free - MARGIN)


def system_memory() -> Memory:
    values = dict(re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.MULTILINE))
    return Memory(int(values["MemTotal"]) * 1024, int(values["MemAvailable"]) * 1024)


def number(path: Path) -> int | None:
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return None


async def query(fields: str) -> list[list[str]]:
    process = await asyncio.create_subprocess_exec(
        "nvidia-smi",
        f"--query-gpu={fields}",
        "--format=csv,noheader,nounits",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    out, _ = await asyncio.wait_for(process.communicate(), 15)
    if process.returncode:
        raise OSError("nvidia-smi failed")
    return [[v.strip() for v in line.split(",")] for line in out.decode().strip().splitlines()]


async def detect() -> Gpu:
    try:
        return Gpu("nvidia", (await query("name"))[0][0])
    except (OSError, IndexError, TimeoutError):
        pass
    for node in sorted(Path("/dev/dri").glob("renderD*")):
        device = Path("/sys/class/drm") / node.name / "device"
        try:
            vendor = {"0x1002": "amd", "0x8086": "intel"}.get((device / "vendor").read_text().strip())
            with node.open("rb"):  # visible, but only usable if this app was given the GPU
                pass
        except OSError:
            continue
        if vendor:
            return Gpu(vendor, {"amd": "AMD GPU", "intel": "Intel GPU"}[vendor], device)
    return Gpu(None, "CPU")
