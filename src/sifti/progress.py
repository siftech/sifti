"""A log of a long task's progress: its steps, their durations, and how much
of the whole is done.

    log = ProgressLog(on_change=show)  # show(state), after each change
    log.step("Loading 12,345 documents")
    cluster(vectors, progress=log.part(0.2, 0.6))  # a sub-task: 20% to 60%
    scoring = log.counting("Scoring {total} pairs", 0.6, 0.9)  # counting clients
    client.score(texts, claims, progress=scoring)
    log.finish("Done: 42 clusters")

No UI here: sifti.mantine shows a log as a timeline and a progress bar (see
progress_log), and the same log works in scripts and notebooks.

Fractions are absolute, from 0.0 to 1.0 of the whole, and never move
backwards, so a repeated or late report can't throw the total off.
Notifications are throttled: a new step or the finish is sent at once, but
updates within a step at most every `interval` seconds (each one may be a
round trip to a browser).
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

# progress(message, fraction): what's happening, and the fraction of all work
# done (0.0 to 1.0). The protocol of sifti's long tasks, and of what's built on sifti.
Stage = Callable[[str, float], Any]


@dataclass(frozen=True)
class Step:
    """One step: its message, when it started, and when it ended (None while
    it's running)."""

    message: str
    started: datetime
    ended: datetime | None = None

    @property
    def seconds(self) -> float | None:
        """How long it took, once it's ended."""
        if self.ended is None:
            return None
        return (self.ended - self.started).total_seconds()


@dataclass(frozen=True)
class ProgressState:
    """A moment of a log: its steps, the fraction done, and whether it's
    finished."""

    steps: tuple[Step, ...]
    fraction: float
    finished: bool
    # The log this state is from, unique per log (a run of a task): a display
    # keys its items by it, so a new run's are never taken for an old run's.
    run: str = ""

    @property
    def active(self) -> int | None:
        """The running step's position, or None (nothing running)."""
        if self.finished or not self.steps or self.steps[-1].ended is not None:
            return None
        return len(self.steps) - 1

    @property
    def percent(self) -> int:
        return round(100 * self.fraction)


class ProgressLog:
    """Steps of a long task, and the fraction of it done.

    on_change(state) is told of changes (throttled, see the module notes).
    Calling the log itself, log(message, fraction), is the progress protocol:
    a new message starts a step, the same message moves the fraction.
    """

    def __init__(
        self,
        on_change: Callable[[ProgressState], Any] | None = None,
        *,
        interval: float = 0.25,
    ) -> None:
        self.on_change = on_change
        self.interval = interval
        self._steps: list[Step] = []
        self.run = uuid.uuid4().hex  # this log's run, for keying displays
        self._fraction = 0.0
        self._finished = False
        self._lock = threading.Lock()  # sub-tasks may report from threads
        self._last_sent = float("-inf")
        # Injectable for tests: the time of day, and a steady timer.
        self._now: Callable[[], datetime] = datetime.now
        self._timer: Callable[[], float] = time.monotonic

    @property
    def state(self) -> ProgressState:
        with self._lock:
            return self._state()

    def step(self, message: str, fraction: float | None = None) -> None:
        """Start a step (ending the one before), optionally moving the
        fraction done."""
        with self._lock:
            self._start(message)
            if fraction is not None:
                self._advance(fraction)
            state = self._state()
        self._send(state, urgent=True)

    def update(self, fraction: float) -> None:
        """Move the fraction done, within the current step."""
        with self._lock:
            if not self._advance(fraction):
                return  # nothing new to show
            state = self._state()
        self._send(state, urgent=False)

    def __call__(self, message: str, fraction: float) -> None:
        # Deciding whether the message is new and acting on it, as one action:
        # threads reporting a new message at once (a client's workers) would
        # otherwise each start the step, the first ended at once by the next.
        with self._lock:
            current = self._steps[-1].message if self._steps else None
            starting = bool(message) and message != current
            if starting:
                self._start(message)
                self._advance(fraction)
            elif not self._advance(fraction):
                return  # nothing new to show
            state = self._state()
        self._send(state, urgent=starting)

    def part(self, start: float, end: float) -> Stage:
        """A progress callable for a sub-task, mapping its 0.0 to 1.0 onto
        `start` to `end` of the whole; its messages become steps here."""
        if not 0.0 <= start <= end <= 1.0:
            raise ValueError(f"a part runs within 0 to 1; got {start} to {end}")

        def report(message: str, fraction: float) -> None:
            self(message, start + (end - start) * _clamp(fraction))

        return report

    def counting(
        self,
        message: str,
        start: float = 0.0,
        end: float = 1.0,
    ) -> Callable[[int, int], None]:
        """A progress(done, total) callable, for batch clients that count
        (a common convention for service clients' batches),
        mapped onto `start` to `end` of the whole as one step. `{total}` in
        the message becomes the count, once known:

            client.score(texts, claims,
                         progress=log.counting("Scoring {total} pairs", 0.2, 0.6))
        """
        part = self.part(start, end)

        def report(done: int, total: int) -> None:
            # The message stays the same for a given total, so the whole run
            # is one step: only its fraction moves.
            part(_with_total(message, total), done / total if total else 1.0)

        return report

    def finish(self, message: str | None = None) -> None:
        """End the running step, add a final message (if any) as an ended
        step, and mark the whole done."""
        with self._lock:
            now = self._now()
            self._end_running(now)
            if message:
                self._steps.append(Step(message, now, now))
            self._fraction = 1.0
            self._finished = True
            state = self._state()
        self._send(state, urgent=True)

    # ----------------------------------------------------------- internals

    def _state(self) -> ProgressState:
        return ProgressState(
            tuple(self._steps),
            self._fraction,
            self._finished,
            self.run,
        )

    def _start(self, message: str) -> None:
        now = self._now()
        self._end_running(now)
        self._steps.append(Step(message, now))

    def _end_running(self, now: datetime) -> None:
        if self._steps and self._steps[-1].ended is None:
            last = self._steps[-1]
            self._steps[-1] = Step(last.message, last.started, now)

    def _advance(self, fraction: float) -> bool:
        """Move the fraction forward (never back); whether it moved."""
        fraction = _clamp(fraction)
        if fraction <= self._fraction:
            return False
        self._fraction = fraction
        return True

    def _send(self, state: ProgressState, *, urgent: bool) -> None:
        if self.on_change is None:
            return
        moment = self._timer()
        if not urgent and moment - self._last_sent < self.interval:
            return  # soon enough after the last: the next one carries this
        self._last_sent = moment
        self.on_change(state)


def _with_total(message: str, total: int) -> str:
    """The message with {total} as a formatted count (other braces untouched)."""
    from .i18n import format_number

    return message.replace("{total}", format_number(total))


def _clamp(fraction: float) -> float:
    return min(1.0, max(0.0, float(fraction)))
