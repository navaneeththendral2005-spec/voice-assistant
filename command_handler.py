class CommandHandler:
    def __init__(self, aliases_by_command: dict):
        self._aliases = {
            command: {self._normalize(alias) for alias in aliases}
            for command, aliases in aliases_by_command.items()
        }

    @staticmethod
    def _normalize(text: str) -> str:
        cleaned = "".join(
            character if character.isalnum() else " "
            for character in text.lower()
        )
        return " ".join(cleaned.split())

    def identify(self, transcript: str):
        phrase = self._normalize(transcript)

        for command, aliases in self._aliases.items():
            if phrase in aliases:
                return command

        return None