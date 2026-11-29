import pyttsx3


class SpeechOutput:
    def __init__(self):
        self._engine = pyttsx3.init()

    def speak(self, text: str) -> None:
        if not text.strip():
            return

        self._engine.stop()
        self._engine.say(text)
        self._engine.runAndWait()

    def stop(self) -> None:
        self._engine.stop()