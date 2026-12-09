import math
import queue
import tempfile
import threading
import time
import wave
from pathlib import Path

import sounddevice as sd
from faster_whisper import WhisperModel

from audio_devices import get_input_device_info, resolve_input_device


class SpeechInput:
    def __init__(
        self,
        model_settings: dict,
        speaking_event: threading.Event,
        audio_settings: dict | None = None,
    ):
        self._speaking_event = speaking_event
        audio_settings = audio_settings or {}
        self._device_id = resolve_input_device(
            audio_settings.get("input_device")
        )
        self._model = WhisperModel(
            model_settings["name"],
            device=model_settings["device"],
            compute_type=model_settings["compute_type"],
        )

    def listen_once(self) -> str:
        device = get_input_device_info(self._device_id)
        sample_rate = int(device["default_samplerate"])
        audio_chunks = []

        def capture_audio(audio_data, frame_count, time_info, status):
            if status:
                print(f"Microphone notice: {status}")

            if not self._speaking_event.is_set():
                audio_chunks.append(bytes(audio_data))

        print("Recording. Speak, then press Enter to finish.")

        with sd.RawInputStream(
            samplerate=sample_rate,
            blocksize=8000,
            dtype="int16",
            channels=1,
            callback=capture_audio,
            device=self._device_id,
        ):
            input()

        return self.transcribe_audio(
            b"".join(audio_chunks),
            sample_rate,
        )

    def listen_until_silence(
        self,
        settings: dict,
        stop_event: threading.Event | None = None,
        pause_event: threading.Event | None = None,
    ) -> str:
        device = get_input_device_info(self._device_id)
        sample_rate = int(device["default_samplerate"])
        block_duration_ms = int(settings["block_duration_ms"])
        block_size = max(
            1,
            int(sample_rate * block_duration_ms / 1000),
        )
        silence_seconds = min(0.9, max(0.35, float(settings["silence_seconds"])))
        start_timeout_seconds = float(settings["start_timeout_seconds"])
        energy_threshold = float(settings["energy_threshold"])

        queue_size = max(2, int(2000 / block_duration_ms))
        audio_queue = queue.Queue(maxsize=queue_size)
        audio_chunks = []

        def capture_audio(audio_data, frame_count, time_info, status):
            if status:
                print(f"Microphone notice: {status}")

            if self._speaking_event.is_set():
                return

            try:
                audio_queue.put_nowait(bytes(audio_data))
            except queue.Full:
                pass

        print("Listening. Speak your request, then pause.")

        recording_started_at = time.monotonic()
        speech_started = False
        last_voice_at = None
        interrupted = False

        with sd.RawInputStream(
            samplerate=sample_rate,
            blocksize=block_size,
            dtype="int16",
            channels=1,
            callback=capture_audio,
            device=self._device_id,
        ):
            while True:
                if (
                    (stop_event and stop_event.is_set())
                    or (pause_event and pause_event.is_set())
                ):
                    interrupted = True
                    break

                try:
                    audio_data = audio_queue.get(
                        timeout=block_duration_ms / 1000
                    )
                except queue.Empty:
                    if (
                        not speech_started
                        and time.monotonic() - recording_started_at
                        >= start_timeout_seconds
                    ):
                        return ""
                    continue

                audio_chunks.append(audio_data)
                now = time.monotonic()
                samples = memoryview(audio_data).cast("h")

                if samples:
                    rms = math.sqrt(
                        sum(sample * sample for sample in samples)
                        / len(samples)
                    )
                else:
                    rms = 0

                if rms >= energy_threshold:
                    speech_started = True
                    last_voice_at = now
                elif (
                    speech_started
                    and last_voice_at is not None
                    and now - last_voice_at >= silence_seconds
                ):
                    break

        if interrupted:
            return ""

        return self.transcribe_audio(
            b"".join(audio_chunks),
            sample_rate,
        )

    def transcribe_audio(self, audio_data: bytes, sample_rate: int) -> str:
        if not audio_data:
            return ""

        with tempfile.NamedTemporaryFile(
            suffix=".wav",
            delete=False,
        ) as temp_file:
            audio_path = Path(temp_file.name)

        try:
            with wave.open(str(audio_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data)

            segments, _ = self._model.transcribe(
                str(audio_path),
                language="en",
                beam_size=1,
                condition_on_previous_text=False,
                initial_prompt=(
                    "Cleo, browser, code editor, VS Code, File Explorer, "
                    "Apple Music, ChatGPT, Claude, Discord, Brave, "
                    "Microsoft Edge, Settings, Calculator, Notepad, "
                    "timer, seconds, minutes, hours."
                ),
                vad_filter=True,
            )

            return " ".join(
                segment.text.strip() for segment in segments
            ).strip()
        finally:
            audio_path.unlink(missing_ok=True)
