import threading
import traceback
from collections.abc import Callable

from main import main as run_assistant


class AssistantController:
    def __init__(self):
        self._lock = threading.RLock()
        self._thread = None
        self._stop_event = None
        self._pause_event = None
        self._speaker = None
        self._voices = []
        self._speaker_ready_event = threading.Event()
        self._status = "Stopped"
        self._ready_event = threading.Event()
        self.on_status_change: Callable[[str], None] | None = None

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return bool(self._pause_event and self._pause_event.is_set())

    @property
    def is_running(self) -> bool:
        with self._lock:
            return bool(self._thread and self._thread.is_alive())

    def _publish_status(self, status: str) -> None:
        with self._lock:
            self._status = status
            callback = self.on_status_change
            if status != "Starting":
                self._ready_event.set()
        if callback:
            callback(status)

    def _set_speaker(self, speaker) -> None:
        with self._lock:
            self._speaker = speaker
            if speaker:
                self._voices = speaker.available_voices()
                self._speaker_ready_event.set()
            else:
                self._speaker_ready_event.clear()

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return

            self._stop_event = threading.Event()
            self._pause_event = threading.Event()
            self._speaker_ready_event.clear()
            self._ready_event.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="CleoAssistant",
                daemon=True,
            )
            thread = self._thread

        self._publish_status("Starting")
        thread.start()

    def _run(self) -> None:
        with self._lock:
            stop_event = self._stop_event
            pause_event = self._pause_event

        try:
            run_assistant(
                stop_event=stop_event,
                pause_event=pause_event,
                status_callback=self._publish_status,
                speaker_callback=self._set_speaker,
            )
        except Exception as error:
            self._publish_status(f"Error: {error}")
            print(traceback.format_exc())
        finally:
            with self._lock:
                speaker = self._speaker
            self._set_speaker(None)
            if speaker:
                try:
                    speaker.close()
                except Exception:
                    print(traceback.format_exc())
            if stop_event and stop_event.is_set():
                self._publish_status("Stopped")

    def request_stop(self) -> None:
        with self._lock:
            stop_event = self._stop_event
        if stop_event:
            stop_event.set()

    def stop(self, timeout: float = 30) -> None:
        with self._lock:
            thread = self._thread
        if not thread:
            return

        self.request_stop()
        if threading.current_thread() is not thread:
            thread.join(timeout)
        if thread.is_alive():
            raise TimeoutError("Cleo is still finishing its current operation.")

    def restart(self) -> None:
        self.stop()
        self.start()
        if not self._ready_event.wait(90):
            raise TimeoutError("Cleo did not finish restarting within 90 seconds.")
        if self.status.startswith("Error:"):
            raise RuntimeError(self.status)

    def toggle_pause(self) -> None:
        if not self.is_running:
            self.start()
            return

        with self._lock:
            pause_event = self._pause_event
        if not pause_event:
            return

        if pause_event.is_set():
            pause_event.clear()
            self._publish_status("Resuming")
        else:
            pause_event.set()
            self._publish_status("Paused")

    def available_voices(self) -> list[dict]:
        with self._lock:
            return list(self._voices)

    def set_voice(self, voice_id: str | None) -> None:
        if not self.is_running:
            self.start()
        if not self._speaker_ready_event.wait(60):
            raise TimeoutError("Cleo's speech engine did not finish starting.")

        with self._lock:
            speaker = self._speaker
        if not speaker:
            raise RuntimeError("Cleo's speech engine is still starting.")
        speaker.set_voice(voice_id)

    def preview_voice(self, voice_id: str | None) -> None:
        self.set_voice(voice_id)
        with self._lock:
            speaker = self._speaker
        if not speaker:
            raise RuntimeError("Cleo's speech engine is still starting.")
        speaker.speak("Hello, this is Cleo. This is a preview of the selected voice.")
