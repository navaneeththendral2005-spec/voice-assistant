import ctypes
import json
import queue
import re
import threading
from collections import deque
from math import ceil
from pathlib import Path
from time import monotonic

import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel

from audio_devices import resolve_input_device
from app_paths import resource_path


class WakeWordListener:
    def __init__(
        self,
        settings: dict,
        speaking_event: threading.Event,
        keyboard_settings: dict | None = None,
        audio_settings: dict | None = None,
    ):
        self._phrases = [
            self._normalize(phrase)
            for phrase in settings.get("phrases", [settings["phrase"]])
        ]
        self._phrases = [phrase for phrase in self._phrases if phrase]

        if not self._phrases:
            raise ValueError("At least one wake phrase must be configured.")

        self._phrase = self._phrases[0]
        self._sample_rate = int(settings["sample_rate"])
        self._block_duration_ms = int(settings["block_duration_ms"])
        self._pre_roll_seconds = float(settings["pre_roll_seconds"])
        self._speaking_event = speaking_event
        audio_settings = audio_settings or {}
        self._device_id = resolve_input_device(
            audio_settings.get("input_device")
        )

        keyboard_settings = keyboard_settings or {}
        self._control_hold_seconds = float(
            keyboard_settings.get("hold_seconds", 0)
        )
        self._keyboard_poll_seconds = max(
            float(keyboard_settings.get("poll_interval_ms", 50)) / 1000,
            0.01,
        )

        if (
            self._control_hold_seconds > 0
            and keyboard_settings.get("key", "control").casefold() != "control"
        ):
            raise ValueError("Keyboard activation currently supports Control.")

        model_path = Path(settings["model_directory"])
        if not model_path.is_absolute():
            model_path = resource_path(*model_path.parts)

        if not model_path.is_dir():
            raise FileNotFoundError(
                f"Vosk model folder not found: {model_path}. "
                "Download and extract the configured model first."
            )

        SetLogLevel(-1)
        self._model = Model(str(model_path))

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    @staticmethod
    def _normalize(text: str) -> str:
        cleaned = re.sub(r"[^\w\s]", "", text.casefold())
        return " ".join(cleaned.split())

    @staticmethod
    def _control_is_down() -> bool:
        control_key = 0x11
        key_down_mask = 0x8000
        return bool(
            ctypes.windll.user32.GetAsyncKeyState(control_key)
            & key_down_mask
        )

    def wait_for_wake_word(
        self,
        stop_event: threading.Event | None = None,
        pause_event: threading.Event | None = None,
    ) -> tuple[bytes | None, str]:
        block_size = max(
            1,
            int(self._sample_rate * self._block_duration_ms / 1000),
        )
        pre_roll_blocks = max(
            1,
            ceil(self._pre_roll_seconds * 1000 / self._block_duration_ms),
        )

        audio_queue = queue.Queue(maxsize=pre_roll_blocks * 2)
        recent_audio = deque(maxlen=pre_roll_blocks)
        utterance_audio = []
        wake_detected = False
        control_held_since = None

        recognizer = KaldiRecognizer(
            self._model,
            self._sample_rate,
            json.dumps([*self._phrases, "[unk]"]),
        )

        def capture_audio(audio_data, frame_count, time_info, status):
            if status:
                print(f"Microphone notice: {status}")

            if self._speaking_event.is_set():
                return

            try:
                audio_queue.put_nowait(bytes(audio_data))
            except queue.Full:
                pass

        print(f"Waiting for wake phrase: {self._phrase.title()}.")

        with sd.RawInputStream(
            samplerate=self._sample_rate,
            blocksize=block_size,
            dtype="int16",
            channels=1,
            callback=capture_audio,
            device=self._device_id,
        ):
            while True:
                if stop_event and stop_event.is_set():
                    return None, "shutdown"
                if pause_event and pause_event.is_set():
                    return None, "paused"

                try:
                    audio_data = audio_queue.get(
                        timeout=self._keyboard_poll_seconds
                    )
                except queue.Empty:
                    audio_data = None

                if self._control_hold_seconds > 0:
                    if self._control_is_down():
                        if control_held_since is None:
                            control_held_since = monotonic()
                        elif (
                            monotonic() - control_held_since
                            >= self._control_hold_seconds
                        ):
                            print("Control hold detected. Activating Cleo.")
                            return None, "keyboard"
                    else:
                        control_held_since = None

                if audio_data is None or self._speaking_event.is_set():
                    continue

                recent_audio.append(audio_data)
                utterance_finished = recognizer.AcceptWaveform(audio_data)

                if utterance_finished:
                    result = json.loads(recognizer.Result())
                    recognized = result.get("text", "")
                else:
                    partial = json.loads(recognizer.PartialResult())
                    recognized = partial.get("partial", "")
                    

                recognized_normalized = self._normalize(recognized)
                has_wake_phrase = any(
                    f" {phrase} " in f" {recognized_normalized} "
                    for phrase in self._phrases
                )

                if not wake_detected and has_wake_phrase:
                
                    wake_detected = True
                    utterance_audio = list(recent_audio)
                    print(f"Wake phrase detected: {self._phrase.title()}.")

                elif wake_detected:
                    utterance_audio.append(audio_data)

                if wake_detected and utterance_finished:
                    return (
                        b"".join(utterance_audio),
                        self._normalize(recognized),
                    )
