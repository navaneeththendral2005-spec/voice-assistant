import re
import subprocess


class AppLauncher:
    def __init__(self, app_settings: dict):
        self._settings = app_settings

    @staticmethod
    def _normalize(text: str) -> str:
        text = re.sub(r"[^\w\s]", " ", text.casefold())
        text = " ".join(text.split())

        # Accept either "Hey Cleo ..." or "Cleo ...".
        text = re.sub(r"^\s*(?:hey\s+)?cleo\b", " ", text)

        # Remove common conversational filler while keeping the action
        # and app name, such as "could you please open the browser for me".
        filler_phrases = [
            "i would like you to",
            "i would like to",
            "i need you to",
            "i need to",
            "i want you to",
            "i want to",
            "would you mind",
            "could you please",
            "would you please",
            "could you",
            "would you",
            "will you",
            "can you",
            "could u",
            "would u",
            "can u",
            "can i get",
            "could i get",
            "for me",
            "please",
            "kindly",
            "id like you to",
            "the",
            "a",
            "an",
        ]

        for phrase in filler_phrases:
            text = re.sub(
                rf"\b{re.escape(phrase)}\b",
                " ",
                text,
            )

        return " ".join(text.split())

    @staticmethod
    def _contains_phrase(text: str, phrase: str) -> bool:
        return f" {phrase} " in f" {text} "

    def _find_action(self, text: str) -> str | None:
        action_phrases = {
            "open": self._settings.get(
                "open_phrases",
                ["open", "open up", "opened", "opening", "launch", "launching", "start", "starting", "bring up", "pull up", "show", "show me", "get me", "bring me", "fire up", "take me to"],
            ),
            "close": self._settings.get(
                "close_phrases",
                ["close", "closing", "closed", "close out", "shut down", "shutting down", "shut", "quit", "quitting", "exit", "exiting"],
            ),
        }

        matches = []

        for action, phrases in action_phrases.items():
            for phrase in phrases:
                normalized_phrase = self._normalize(phrase)
                if not normalized_phrase:
                    continue

                padded_text = f" {text} "
                padded_phrase = f" {normalized_phrase} "

                if padded_phrase in padded_text:
                    matches.append(
                        (padded_text.index(padded_phrase), action)
                    )

        if not matches:
            return None

        # If a sentence contains more than one action, use the first one.
        return min(matches, key=lambda match: match[0])[1]

    def find_requested_app(self, transcript: str):
        text = self._normalize(transcript)
        if not text:
            return None

        # Avoid acting on a clearly negative request such as
        # "don't open the browser".
        if re.search(r"\b(?:dont|don t|do not|never)\b", text):
            return None

        action = self._find_action(text)
        if action is None:
            return None

        app_match = self.find_app_by_name(text)
        if app_match:
            app_name, app = app_match
            return action, app_name, app

        return None

    def find_requested_action(self, transcript: str) -> str | None:
        text = self._normalize(transcript)
        if not text or re.search(r"\b(?:dont|don t|do not|never)\b", text):
            return None
        return self._find_action(text)

    def find_app_by_name(self, transcript: str):
        text = self._normalize(transcript)
        if not text:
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
