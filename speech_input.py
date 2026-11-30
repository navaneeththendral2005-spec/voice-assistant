import tempfile
import threading
import wave
from pathlib import Path

import sounddevice as sd
from faster_whisper import WhisperModel


class SpeechInput:
    def __init__(
        self,
        model_settings: dict,
        speaking_event: threading.Event,
    ):
        self._speaking_event = speaking_event
        self._model = WhisperModel(
            model_settings["name"],
            device=model_settings["device"],
            compute_type=model_settings["compute_type"],
        )

    def listen_once(self) -> str:
        device = sd.query_devices(kind="input")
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
        ):
            input()

        if not audio_chunks:
            return ""

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
            audio_path = Path(temp_file.name)

        try:
            with wave.open(str(audio_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(b"".join(audio_chunks))

            segments, _ = self._model.transcribe(
                str(audio_path),
                language="en",
                vad_filter=True,
            )

            return " ".join(
                segment.text.strip() for segment in segments
            ).strip()
        finally:
            audio_path.unlink(missing_ok=True)