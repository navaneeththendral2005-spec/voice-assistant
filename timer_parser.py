import re


class TimerCommandParser:
    _SMALL_NUMBERS = {
        "zero": 0,
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
        "eleven": 11,
        "twelve": 12,
        "thirteen": 13,
        "fourteen": 14,
        "fifteen": 15,
        "sixteen": 16,
        "seventeen": 17,
        "eighteen": 18,
        "nineteen": 19,
    }
    _TENS = {
        "twenty": 20,
        "thirty": 30,
        "forty": 40,
        "fifty": 50,
        "sixty": 60,
        "seventy": 70,
        "eighty": 80,
        "ninety": 90,
    }
    _NUMBER_WORDS = (
        set(_SMALL_NUMBERS)
        | set(_TENS)
        | {"hundred", "thousand", "and", "a", "an", "half", "quarter"}
    )
    _UNIT_ALIASES = {
        "second": ("second", "seconds", "sec", "secs"),
        "minute": ("minute", "minutes", "min", "mins"),
        "hour": ("hour", "hours", "hr", "hrs"),
    }

    def __init__(self, timer_settings: dict):
        self._settings = timer_settings

    @staticmethod
    def _normalize(text: str) -> str:
        cleaned = re.sub(r"[^\w\s.]", " ", text.casefold())
        cleaned = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", cleaned)
        # Speech recognition often joins a numeric amount and abbreviated unit
        # into one token, such as "10mins" or "2hrs".
        cleaned = re.sub(
            r"(?<=\d)(?=(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)\b)",
            " ",
            cleaned,
        )
        cleaned = re.sub(r"\bsetting\b", "set", cleaned)
        cleaned = re.sub(r"\b(set|start)\s+me\s+(?=(?:a\s+)?timer\b)", r"\1 ", cleaned)
        cleaned = re.sub(r"\bput\s+(?:on\s+)?(?:a\s+)?timer\b", "set a timer", cleaned)
        fillers = (
            "i would like to", "i want to", "i need to", "could you please",
            "would you please", "could you", "would you", "can you", "will you",
            "could u", "would u", "can u", "can i get", "could i get",
            "give me", "please", "kindly", "for me",
        )
        for filler in fillers:
            cleaned = re.sub(rf"\b{re.escape(filler)}\b", " ", cleaned)
        return " ".join(cleaned.split())

    @classmethod
    def _parse_number_words(cls, words: list[str]) -> float | None:
        if not words:
            return None

        if len(words) == 1 and words[0] in {"a", "an"}:
            return 1

        # Do not treat "a" or "an" as extra numbers in phrases such as
        # "two and a half".
        if "a" in words or "an" in words:
            return None

        total = 0
        current = 0
        found_number = False

        for word in words:
            if word == "and":
                continue

            if word in cls._SMALL_NUMBERS:
                current += cls._SMALL_NUMBERS[word]
                found_number = True
            elif word in cls._TENS:
                current += cls._TENS[word]
                found_number = True
            elif word == "hundred":
                current = max(current, 1) * 100
                found_number = True
            elif word == "thousand":
                total += max(current, 1) * 1000
                current = 0
                found_number = True
            else:
                return None

        if not found_number:
            return None

        return float(total + current)

    @classmethod
    def _parse_amount(cls, words: list[str]) -> float | None:
        words = [word for word in words if word != "and"]

        fraction = 0.0
        if words and words[-1] in {"half", "quarter"}:
            fraction = 0.5 if words.pop() == "half" else 0.25
            if words and words[-1] in {"a", "an"}:
                words.pop()

        amount = " ".join(words)

        if re.fullmatch(r"\d+(?:\.\d+)?", amount):
            return float(amount) + fraction

        if not amount and fraction:
            return fraction

        parsed_words = cls._parse_number_words(words)
        return parsed_words + fraction if parsed_words is not None else None

    def _duration_seconds(self, phrase: str) -> float:
        configured_units = self._settings["unit_seconds"]
        unit_lookup = {}

        for unit, seconds_per_unit in configured_units.items():
            aliases = self._UNIT_ALIASES.get(
                unit,
                (unit, f"{unit}s"),
            )
            for alias in aliases:
                unit_lookup[alias] = float(seconds_per_unit)

        words = phrase.split()
        duration_seconds = 0.0

        for unit_index, unit in enumerate(words):
            seconds_per_unit = unit_lookup.get(unit)
            if seconds_per_unit is None:
                continue

            amount_words = []
            cursor = unit_index - 1
            while cursor >= 0:
                word = words[cursor]
                if (
                    word in self._NUMBER_WORDS
                    or re.fullmatch(r"\d+(?:\.\d+)?", word)
                ):
                    amount_words.append(word)
                    cursor -= 1
                else:
                    break

            amount_words.reverse()
            amount = self._parse_amount(amount_words)

            if amount is not None:
                duration_seconds += amount * seconds_per_unit

        return duration_seconds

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

        duration_seconds = self._duration_seconds(phrase)
        mentions_timer = any(
            word in {"timer", "countdown", "reminder"}
            for word in phrase.split()
        )
        implicit_start = mentions_timer and duration_seconds > 0
        if not is_start_request and not implicit_start:
            return None

        if duration_seconds <= 0:
            return {"action": "start_missing_duration"}

        return {
            "action": "start",
            "duration_seconds": duration_seconds,
        }
