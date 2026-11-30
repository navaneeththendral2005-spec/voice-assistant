from dataclasses import dataclass
from math import ceil
from threading import Event, Lock, Thread
from time import monotonic
from typing import Callable


@dataclass
class _TimerState:
    duration_seconds: float
    warning_before_seconds: float
    started_at: float
    cancelled: Event


class TimerManager:
    def __init__(
        self,
        on_warning: Callable[[int], None],
        on_finished: Callable[[], None],
    ):
        self._on_warning = on_warning
        self._on_finished = on_finished
        self._lock = Lock()
        self._active_timer = None

    def start(
        self,
        duration_seconds: float,
        warning_before_seconds: float = 120,
    ) -> bool:
        if duration_seconds <= 0:
            raise ValueError("Timer duration must be greater than zero.")

        if warning_before_seconds < 0:
            raise ValueError("Warning time cannot be negative.")

        with self._lock:
            if self._active_timer is not None:
                return False

            state = _TimerState(
                duration_seconds=duration_seconds,
                warning_before_seconds=warning_before_seconds,
                started_at=monotonic(),
                cancelled=Event(),
            )
            self._active_timer = state

        Thread(target=self._run_timer, args=(state,), daemon=True).start()
        return True

    def remaining_seconds(self):
        with self._lock:
            state = self._active_timer

            if state is None:
                return None

            elapsed = monotonic() - state.started_at
            remaining = max(0, state.duration_seconds - elapsed)
            return ceil(remaining)

    def cancel(self) -> bool:
        with self._lock:
            state = self._active_timer

            if state is None:
                return False

            state.cancelled.set()
            self._active_timer = None
            return True

    def _run_timer(self, state: _TimerState) -> None:
        warning_time = state.warning_before_seconds

        if state.duration_seconds > warning_time and warning_time > 0:
            warning_delay = state.duration_seconds - warning_time

            if state.cancelled.wait(warning_delay):
                return

            self._on_warning(ceil(warning_time))

            if state.cancelled.wait(warning_time):
                return
        else:
            if state.cancelled.wait(state.duration_seconds):
                return

        with self._lock:
            if self._active_timer is state:
                self._active_timer = None

        self._on_finished()