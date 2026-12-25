"""Run one removal or restore at a time in the background."""

from __future__ import annotations

import secrets
import threading
from dataclasses import asdict
from typing import Callable

from ..engine import Event, RunResult, Target
from ..errors import DebloatError


class JobBusyError(DebloatError):
    """A job is already running in this window."""


class Job:
    def __init__(self, kind: str, target: Target, run: Callable[..., RunResult]):
        self.job_id = secrets.token_urlsafe(8)
        self.kind = kind
        self.target = target
        self.running = True
        self.stop = threading.Event()
        self.failure: BaseException | None = None
        self.started = threading.Event()  # set by the first event, or by the end of the run
        self.has_begun = False
        self._events: list[dict] = []
        self._result: RunResult | None = None
        # Not a daemon thread: closing the program must not cut off a removal.
        self.thread = threading.Thread(target=self._main, args=(run,), name="debloat-job")

    def _on_event(self, event: Event) -> None:
        self._events.append(asdict(event))
        self.has_begun = True
        self.started.set()

    def _main(self, run: Callable[..., RunResult]) -> None:
        try:
            self._result = run(self._on_event, self.stop.is_set)
        except BaseException as exc:  # reported to the page; nothing else would show it
            self.failure = exc
            self._result = getattr(exc, "result", None)
        finally:
            self.running = False
            self.started.set()

    def snapshot(self, after: int) -> dict:
        # Read "running" first: once it is False, no more events can arrive.
        running = self.running
        events = list(self._events)
        error = ""
        if not running and self.failure is not None:
            expected = isinstance(self.failure, DebloatError)
            error = str(self.failure) if expected else f"Unexpected error: {self.failure}"
        return {
            "job_id": self.job_id,
            "kind": self.kind,
            "target": asdict(self.target),
            "running": running,
            "stopping": running and self.stop.is_set(),
            "total": events[0]["total"] if events else 0,
            "events": events[after:],
            "next": len(events),
            "stopped": self._result.stopped if not running and self._result else "",
            "not_attempted": self._result.not_attempted if not running and self._result else [],
            "error": error,
        }


class Jobs:
    def __init__(self):
        self._lock = threading.Lock()
        self.current: Job | None = None

    @property
    def busy(self) -> bool:
        return self.current is not None and self.current.running

    def start(self, kind: str, target: Target, run: Callable[..., RunResult]) -> Job:
        """Start a job and wait until it begins. Raises its error if it never does."""
        with self._lock:
            if self.busy:
                raise JobBusyError("A removal or restore is already running.")
            previous, job = self.current, Job(kind, target, run)
            self.current = job
            job.thread.start()
        job.started.wait()
        if not job.has_begun and job.failure is not None:
            job.thread.join()
            with self._lock:
                if self.current is job:
                    self.current = previous
            raise job.failure
        return job
