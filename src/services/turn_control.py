"""Coordinate a streaming HTTP request with its worker's separate event loop."""
import asyncio
import threading


class Stopped(Exception):
    pass


class TurnControl:
    def __init__(self):
        self._lock = threading.Lock()
        self._task = None
        self._status = "preparing"
        self.closed = threading.Event()

    def check(self):
        with self._lock:
            if self._status in ("prevented", "interrupted"):
                raise Stopped()

    def stop(self):
        with self._lock:
            if self._status == "preparing":
                self._status = "prevented"
                self.closed.set()
            elif self._status == "generating":
                if self._task.done():
                    return "finished"
                self._status = "interrupted"
                self._task.get_loop().call_soon_threadsafe(self._task.cancel)
            return self._status

    async def generate(self, invoke):
        with self._lock:
            if self._status != "preparing":
                raise Stopped()
            self._status = "generating"
            task = self._task = asyncio.create_task(invoke())
        try:
            return await task
        except asyncio.CancelledError:
            self.check()
            raise
        finally:
            with self._lock:
                self._task = None
                if self._status == "generating":
                    self._status = "finished"
                self.closed.set()
