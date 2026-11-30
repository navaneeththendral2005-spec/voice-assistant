import re


class TimerCommandParser:
    def __init__(self, timer_settings: dict):
        self._settings = timer_settings

    @staticmethod
    def _normalize(text: str) -> str:
        cleaned = "".join(
            character if character.isalnum() else " "
            for character in text.lower()
        )
        return " ".join(cleaned.split())

    def parse(self, transcript: str):
        phrase = self._normalize(transcript)

        if any(
            self._normalize(alias) in phrase
            for alias in self._settings["cancel_phrases"]
        ):
            return {"action": "cancel"}

        if any(
            self._normalize(alias) in phrase
            for alias in self._settings["check_phrases"]
        ):
            return {"action": "check"}

        is_start_request = any(
            self._normalize(alias) in phrase
            for alias in self._settings["start_phrases"]
        )

        if not is_start_request:
            return None

        duration_seconds = 0

        for unit, seconds_per_unit in self._settings["unit_seconds"].items():
            pattern = rf"\b(\d+(?:\.\d+)?)\s*{re.escape(unit)}s?\b"

            for match in re.finditer(pattern, phrase):
                duration_seconds += float(match.group(1)) * seconds_per_unit

        if duration_seconds <= 0:
            return {"action": "start_missing_duration"}

        return {
            "action": "start",
            "duration_seconds": duration_seconds,
        }