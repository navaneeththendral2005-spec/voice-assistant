import queue
import threading

import pyttsx3


class SpeechOutput:
    def __init__(self, speaking_event: threading.Event):
        self._speaking_event = speaking_event
        self._requests = queue.Queue()
        self._ready = threading.Event()
        self._startup_error = None

        self._worker = threading.Thread(
            target=self._run_worker,
            daemon=True,
        )
        self._worker.start()
        self._ready.wait()

        if self._startup_error:
            raise RuntimeError("Could not start speech output.") from self._startup_error

    def _run_worker(self):
        try:
            engine = pyttsx3.init()
        except Exception as error:
            self._startup_error = error
            self._ready.set()
            return

        self._ready.set()

        while True:
            request = self._requests.get()

            if request is None:
                break

            text, finished, errors = request

            self._speaking_event.set()
            try:
                engine.say(text)
                engine.runAndWait()
            except Exception as error:
                errors.append(error)
            finally:
                self._speaking_event.clear()
                finished.set()

        engine.stop()

    def speak(self, text: str) -> None:
        if not text.strip():
            return

        finished = threading.Event()
        errors = []

        self._requests.put((text, finished, errors))
        finished.wait()

        if errors:
            raise RuntimeError("Speech output failed.") from errors[0]

    def close(self) -> None:
        self._requests.put(None)
        self._worker.join()