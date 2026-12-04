import re


def _normalize(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.casefold())
    cleaned = re.sub(r"^\s*(?:hey\s+)?cleo\b", " ", cleaned)
    fillers = ("could you", "can you", "please", "kindly", "for me", "my")
    for phrase in fillers:
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b", " ", cleaned)
    return " ".join(cleaned.split())


class VoiceRoutineHandler:
    def __init__(self, routine_settings: dict):
        self._routines = routine_settings.get("available", {})

    def find(self, transcript: str):
        text = f" {_normalize(transcript)} "
        if not text.strip():
            return None

        matches = []
        for routine_key, routine in self._routines.items():
            phrases = [routine_key, *routine.get("aliases", [])]
            for phrase in phrases:
                normalized = _normalize(phrase)
                if normalized and f" {normalized} " in text:
                    matches.append((len(normalized), routine_key, routine))

        if not matches:
            return None

        _, routine_key, routine = max(matches, key=lambda match: match[0])
        return routine_key, routine

    @staticmethod
    def launch(routine: dict, apps: dict, app_launcher) -> tuple[list[str], list[str]]:
        opened = []
        failed = []

        for app_name in routine.get("open_apps", []):
            app_settings = apps.get(app_name)
            if not app_settings:
                failed.append(app_name)
                continue
            try:
                app_launcher.launch(app_settings)
            except (OSError, ValueError):
                failed.append(app_name)
            else:
                opened.append(app_name)

        return opened, failed
