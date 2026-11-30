import re
import subprocess


class AppLauncher:
    def __init__(self, app_settings: dict):
        self._settings = app_settings

    @staticmethod
    def _normalize(text: str) -> str:
        cleaned = re.sub(r"[^\w\s]", "", text.lower())
        return " ".join(cleaned.split())

    @staticmethod
    def _contains_phrase(text: str, phrase: str) -> bool:
        return f" {phrase} " in f" {text} "

    def find_requested_app(self, transcript: str):
        text = self._normalize(transcript)
        if not text:
            return None

        open_phrases = [
            self._normalize(phrase)
            for phrase in self._settings["open_phrases"]
        ]
        wants_to_open = any(
            self._contains_phrase(text, phrase)
            for phrase in open_phrases
        )
        if not wants_to_open:
            return None

        for app_name, app in self._settings["available"].items():
            aliases = [app_name, *app.get("aliases", [])]

            if any(
                self._contains_phrase(text, self._normalize(alias))
                for alias in aliases
            ):
                return app_name, app

        return None

    @staticmethod
    def launch(app: dict) -> None:
        app_id = app.get("app_id")

        if app_id:
            if not re.fullmatch(r"[A-Za-z0-9._!+-]+", app_id):
                raise ValueError("Invalid Windows app ID.")

            subprocess.Popen(
                [
                    "cmd.exe",
                    "/c",
                    "start",
                    "",
                    f"shell:AppsFolder\\{app_id}",
                ],
                shell=False,
            )
            return

        command = app.get("command")
        if not command:
            raise ValueError("App settings need an app_id or command.")

        subprocess.Popen([command], shell=False)