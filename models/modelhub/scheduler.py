# SPDX-License-Identifier: Apache-2.0
"""Decide which models are in memory.

- A request loads its model. If the GPU is full, idle models leave first: low priority before high, then the one that has
  waited longest. Models that are working or pinned stay.
- If several requests wait for memory, the one with the highest priority goes first. New requests to less important
  models then wait as well, otherwise a busy model would never leave.
- A model that does not fit even on an empty GPU keeps some layers on the processor. The engine takes care of that.
"""

import asyncio
import contextlib
import itertools
import logging
import time
from collections.abc import Awaitable, Callable

LOG = logging.getLogger(__name__)


# A model has to start again when one of these changes. Everything else applies at once.
STARTUP = ("device", "threads", "context", "parallel", "cache_type", "draft", "compute", "beam_size")


class Busy(Exception):
    """No memory became free in time."""


class Scheduler:
    def __init__(
        self,
        start: Callable[[dict], Awaitable],
        free: Callable[[], Awaitable[int]],
        need: Callable[[dict], int],
        notify: Callable[[], None] = lambda: None,
        timeout: float = 180,
        models: dict[str, dict] | None = None,
    ):
        self.models = models if models is not None else {}  # with the present settings
        self.start, self.free, self.need, self.notify, self.timeout = start, free, need, notify, timeout
        self.loaded: dict = {}  # id -> instance with users, last, model, memory, alive, stop()
        self.loading: str | None = None
        self.waiters: list[tuple[int, int, str]] = []
        self._changed = asyncio.Condition()
        self._sequence = itertools.count()

    @contextlib.asynccontextmanager
    async def use(self, model: dict):
        instance = await self._acquire(model)
        try:
            yield instance
        finally:
            instance.users -= 1
            instance.last = time.monotonic()
            async with self._changed:
                self._changed.notify_all()
            self.notify()

    def _current(self, model: dict):
        """A running instance with the present settings."""
        instance = self.loaded.get(model["id"])
        if not instance or not instance.alive:
            return None
        same = all(instance.model["settings"][k] == model["settings"][k] for k in STARTUP)
        return instance if same else None

    def _settings(self, instance) -> dict:
        return self.models.get(instance.model["id"], instance.model)["settings"]

    def ready(self, model: dict) -> bool:
        return self._current(model) is not None

    def _must_wait(self, model: dict) -> bool:
        return any(-w[0] > model["settings"]["priority"] and w[2] not in self.loaded for w in self.waiters)

    def _take(self, model: dict):
        instance = self._current(model)
        if instance and not self._must_wait(model):
            instance.users += 1
            instance.last = time.monotonic()
            return instance
        return None

    async def _acquire(self, model: dict):
        end = time.monotonic() + self.timeout
        waiter = (-model["settings"]["priority"], next(self._sequence), model["id"])
        async with self._changed:
            if instance := self._take(model):
                return instance
            self.waiters.append(waiter)
            try:
                while True:
                    if instance := self._take(model):
                        return instance
                    if (
                        not self.loading
                        and min(self.waiters) == waiter
                        and not self._current(model)
                        and await self._make_room(model)
                    ):
                        self.loading = model["id"]
                        break
                    left = end - time.monotonic()
                    if left <= 0:
                        raise Busy("Other models use the GPU. Try again later or lower their priority.")
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(self._changed.wait(), min(left, 5))
            finally:
                self.waiters.remove(waiter)
                self._changed.notify_all()
        self.notify()
        try:
            instance = await self.start(model)
            instance.users, instance.last = 1, time.monotonic()
            self.loaded[model["id"]] = instance
            return instance
        finally:
            async with self._changed:
                self.loading = None
                self._changed.notify_all()
            self.notify()

    async def _make_room(self, model: dict) -> bool:
        """Unload what has to leave. False: wait until a working model is done."""
        if old := self.loaded.get(model["id"]):  # crashed or started with other settings
            if old.alive and old.users:
                return False
            await self._stop(old)
        need = self.need(model)
        if not need or (free := await self.free()) >= need:
            return True
        others = [i for i in self.loaded.values() if i.memory and not self._settings(i)["pinned"]]
        idle = sorted((i for i in others if not i.users), key=lambda i: (self._settings(i)["priority"], i.last))
        # Do not unload anything as long as it would not be enough anyway.
        if any(i.users for i in others) and free + sum(i.memory for i in idle) < need:
            return False
        for instance in self._choose(idle, need - free):
            LOG.info("%s makes room for %s", instance.model["id"], model["id"])
            await self._stop(instance)
            idle.remove(instance)
        while True:
            for _ in range(20):  # the driver needs a moment to return the memory
                if await self.free() >= need:
                    return True
                await asyncio.sleep(0.1)
            if not idle:
                return True  # the engine leaves the rest to the processor
            LOG.info("%s makes room for %s as well", idle[0].model["id"], model["id"])
            await self._stop(idle.pop(0))

    @staticmethod
    def _choose(idle: list, missing: int) -> list:
        """The first ones in the order that are enough, without those that turn out to be unnecessary."""
        chosen = []
        for instance in idle:
            if missing <= 0:
                break
            chosen.append(instance)
            missing -= instance.memory
        for instance in reversed(chosen[:]):
            if missing + instance.memory <= 0:
                chosen.remove(instance)
                missing += instance.memory
        return chosen

    async def _stop(self, instance) -> None:
        self.loaded.pop(instance.model["id"], None)
        await instance.stop()
        self.notify()

    async def unload(self, model_id: str) -> bool:
        async with self._changed:
            instance = self.loaded.get(model_id)
            if not instance or instance.users and instance.alive:
                return not instance
            await self._stop(instance)
            self._changed.notify_all()
            return True

    async def clean(self) -> None:
        """Remove crashed models and those that nobody has used for a while."""
        now = time.monotonic()
        async with self._changed:
            for instance in list(self.loaded.values()):
                settings = self._settings(instance)
                keep = settings["keep_alive"]
                expired = keep >= 0 and not settings["pinned"] and now - instance.last > keep * 60
                if not instance.alive or (not instance.users and expired):
                    await self._stop(instance)
                    self._changed.notify_all()
