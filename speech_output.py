import queue
import threading

import pyttsx3


class SpeechOutput:
    def __init__(
        self,
        speaking_event: threading.Event,
        settings: dict | None = None,
    ):
        self._speaking_event = speaking_event
        self._settings = settings or {}
        self._requests = queue.Queue()
        self._ready = threading.Event()
        self._startup_error = None
        self._voices = []
        self._default_voice_id = None
        self._closed = False
        self._close_lock = threading.Lock()

        self._worker = threading.Thread(
            target=self._run_worker,
            daemon=True,
            name="CleoSpeechOutput",
        )
        self._worker.start()
        self._ready.wait()

        if self._startup_error:
            raise RuntimeError("Could not start speech output.") from self._startup_error

    def _run_worker(self):
        try:
            engine = pyttsx3.init()
            voices = engine.getProperty("voices") or []
            self._voices = [
                {
                    "id": voice.id,
                    "name": voice.name or "Windows voice",
                    "gender": getattr(voice, "gender", None),
                    "languages": [
                        language.decode("utf-8", errors="ignore")
                        if isinstance(language, bytes)
                        else str(language)
                        for language in (getattr(voice, "languages", []) or [])
                    ],
                }
                for voice in voices
            ]
            self._default_voice_id = engine.getProperty("voice")

            selected_voice = self._settings.get("voice_id")
            available_ids = {voice["id"] for voice in self._voices}
            if selected_voice and selected_voice in available_ids:
                engine.setProperty("voice", selected_voice)
            elif selected_voice:
                print(
                    "Saved voice is no longer available; using the Windows default."
                )

            self._ready.set()
        except Exception as error:
            self._startup_error = error
            self._ready.set()
            return

        while True:
            request = self._requests.get()
            if request is None:
                break

            operation, payload, finished, errors = request
            try:
                if operation == "speak":
                    self._speaking_event.set()
                    try:
                        engine.say(payload)
                        engine.runAndWait()
                    finally:
                        self._speaking_event.clear()
                elif operation == "set_voice":
                    voice_id = payload or self._default_voice_id
                    engine.setProperty("voice", voice_id)
            except Exception as error:
                errors.append(error)
            finally:
                finished.set()

        try:
            engine.stop()
        except Exception:
            pass

    def available_voices(self) -> list[dict]:
        return [dict(voice) for voice in self._voices]

    def _submit(self, operation: str, payload=None) -> None:
        with self._close_lock:
            if self._closed:
                raise RuntimeError("Speech output has already been stopped.")

            finished = threading.Event()
            errors = []
            self._requests.put((operation, payload, finished, errors))

        finished.wait()
        if errors:
            raise RuntimeError("Speech output request failed.") from errors[0]

    def speak(self, text: str) -> None:
        if text.strip():
            self._submit("speak", text)

    def set_voice(self, voice_id: str | None) -> None:
        available_ids = {voice["id"] for voice in self._voices}
        if voice_id and voice_id not in available_ids:
            raise ValueError("That Windows speech voice is not available.")
        self._submit("set_voice", voice_id)

    def close(self) -> None:
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
            self._requests.put(None)

        if threading.current_thread() is not self._worker:
            self._worker.join()
