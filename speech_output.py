import asyncio
import queue
import threading

import pyttsx3
import sounddevice as sd

from app_paths import resource_path


class SpeechOutput:
    def __init__(
        self,
        speaking_event: threading.Event,
        settings: dict | None = None,
    ):
        self._speaking_event = speaking_event
        self._settings = settings or {}
        self._backend = self._settings.get("engine", "kokoro")
        self._requests = queue.Queue()
        self._ready = threading.Event()
        self._startup_error = None
        self._voices = []
        self._default_voice_id = None
        self._active_voice_id = None
        self._prepared_audio = {}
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
            if self._backend == "kokoro":
                from kokoro_onnx import Kokoro

                model_path = resource_path("models", "kokoro", "kokoro-v1.0.onnx")
                voices_path = resource_path("models", "kokoro", "voices-v1.0.bin")
                if not model_path.is_file() or not voices_path.is_file():
                    raise FileNotFoundError(
                        "Kokoro model files are missing. Expected them in models/kokoro."
                    )

                engine = Kokoro(str(model_path), str(voices_path))
                self._voices = [
                    {"id": "af_heart", "name": "Kokoro Heart (American English)"}
                ]
                self._default_voice_id = "af_heart"
                self._active_voice_id = self._settings.get("voice_id") or "af_heart"
                if self._active_voice_id != "af_heart":
                    print("Unknown Kokoro voice; using af_heart.")
                    self._active_voice_id = "af_heart"
            elif self._backend == "windows":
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
            else:
                raise ValueError(f"Unsupported speech output engine: {self._backend}")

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
                if operation == "prime" and self._backend == "kokoro":
                    self._prepared_audio[payload] = engine.create(
                        payload,
                        voice=self._active_voice_id,
                        speed=float(self._settings.get("speed", 1.0)),
                        lang="en-us",
                    )
                elif operation == "speak":
                    self._speaking_event.set()
                    try:
                        if self._backend == "kokoro":
                            prepared = self._prepared_audio.get(payload)
                            if prepared is not None:
                                audio, sample_rate = prepared
                                sd.play(audio, sample_rate)
                                sd.wait()
                            else:
                                asyncio.run(self._play_stream(engine, payload))
                        else:
                            engine.say(payload)
                            engine.runAndWait()
                    finally:
                        self._speaking_event.clear()
                elif operation == "set_voice":
                    voice_id = payload or self._default_voice_id
                    if self._backend == "kokoro":
                        self._active_voice_id = voice_id
                        self._prepared_audio.clear()
                    else:
                        engine.setProperty("voice", voice_id)
            except Exception as error:
                errors.append(error)
            finally:
                finished.set()

        if self._backend == "windows":
            try:
                engine.stop()
            except Exception:
                pass

    async def _play_stream(self, engine, text: str) -> None:
        async for audio, sample_rate in engine.create_stream(
            text,
            voice=self._active_voice_id,
            speed=float(self._settings.get("speed", 1.0)),
            lang="en-us",
        ):
            await asyncio.to_thread(self._play_audio, audio, sample_rate)

    @staticmethod
    def _play_audio(audio, sample_rate: int) -> None:
        sd.play(audio, sample_rate)
        sd.wait()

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

    def prime(self, texts: list[str]) -> None:
        if self._backend != "kokoro":
            return

        for text in dict.fromkeys(text.strip() for text in texts if text.strip()):
            self._submit("prime", text)

    def speak(self, text: str) -> None:
        if text.strip():
            self._submit("speak", text)

    def set_voice(self, voice_id: str | None) -> None:
        available_ids = {voice["id"] for voice in self._voices}
        if voice_id and voice_id not in available_ids:
            engine_name = "Kokoro" if self._backend == "kokoro" else "Windows"
            raise ValueError(f"That {engine_name} speech voice is not available.")
        self._submit("set_voice", voice_id)

    def close(self) -> None:
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
            self._requests.put(None)

        if threading.current_thread() is not self._worker:
            self._worker.join()
