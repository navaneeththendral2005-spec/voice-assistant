import ctypes
import datetime as dt
import re
import sys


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


def _normalize(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.casefold())
    cleaned = re.sub(r"^\s*(?:hey\s+)?cleo\b", " ", cleaned)
    fillers = (
        "i would like you to",
        "i need you to",
        "i want you to",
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
        "please",
        "kindly",
        "for me",
        "the",
        "a",
        "an",
    )
    for phrase in fillers:
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b", " ", cleaned)
    return " ".join(cleaned.split())


def _has_phrase(text: str, phrases: tuple[str, ...] | list[str]) -> bool:
    padded_text = f" {_normalize(text)} "
    return any(
        f" {_normalize(phrase)} " in padded_text
        for phrase in phrases
    )


def _parse_spoken_number(text: str) -> int | None:
    words = text.strip().split()
    if not words:
        return None

    if len(words) == 1 and words[0].isdigit():
        return int(words[0])

    total = 0
    current = 0
    found_number = False
    for word in words:
        if word == "and":
            continue
        if word in _SMALL_NUMBERS:
            current += _SMALL_NUMBERS[word]
            found_number = True
        elif word in _TENS:
            current += _TENS[word]
            found_number = True
        elif word == "hundred":
            current = max(current, 1) * 100
            found_number = True
        elif word.isdigit():
            current += int(word)
            found_number = True
        else:
            return None

    if not found_number:
        return None
    return total + current


class DesktopCommandHandler:
    """Handles Windows audio controls and simple local computer questions."""

    _MEDIA_KEYS = {
        "media_play_pause": 0xB3,
        "media_next": 0xB0,
        "media_previous": 0xB1,
    }

    def __init__(self, settings: dict | None = None):
        settings = settings or {}
        self._volume_step = max(
            1,
            min(50, int(settings.get("volume_step_percent", 10))),
        )
        self._messages = settings.get("messages", {})

    def parse(self, transcript: str) -> dict | None:
        text = _normalize(transcript)
        if not text or re.search(r"\b(?:dont|do not|never)\b", text):
            return None

        set_match = re.search(
            r"\b(?:set|change|make|turn|put)\s+(?:my\s+)?volume"
            r"(?:\s+(?:to|at))?\s+(.+?)(?:\s+percent)?$",
            text,
        )
        if set_match:
            percent = _parse_spoken_number(set_match.group(1))
            if percent is not None:
                return {"action": "set_volume", "percent": percent}

        if _has_phrase(text, ["unmute", "turn sound back on", "restore sound"]):
            return {"action": "unmute"}
        if _has_phrase(text, ["mute", "silence the sound"]):
            return {"action": "mute"}

        if _has_phrase(
            text,
            [
                "turn volume up",
                "turn it up",
                "increase volume",
                "raise volume",
                "volume up",
                "make it louder",
                "louder",
            ],
        ):
            return {"action": "volume_up"}
        if _has_phrase(
            text,
            [
                "turn volume down",
                "turn it down",
                "decrease volume",
                "lower volume",
                "volume down",
                "make it quieter",
                "quieter",
            ],
        ):
            return {"action": "volume_down"}

        if _has_phrase(
            text,
            ["next song", "next track", "skip song", "skip track", "skip to the next song", "go to the next track", "play the next song"],
        ):
            return {"action": "media_next"}
        if _has_phrase(
            text,
            [
                "previous song",
                "previous track",
                "last song",
                "go back a song",
                "go back to the previous track",
                "play the previous song",
            ],
        ):
            return {"action": "media_previous"}
        if _has_phrase(
            text,
            [
                "pause music",
                "pause my music",
                "pause playback",
                "play music",
                "play my music",
                "play a song",
                "start playing",
                "resume music",
                "resume my music",
                "continue music",
                "play pause",
                "pause the media",
                "stop music",
            ],
        ):
            return {"action": "media_play_pause"}

        if "battery" in text.split():
            return {"action": "battery"}
        if "date" in text.split() or "today" in text.split():
            return {"action": "date"}
        if "time" in text.split():
            return {"action": "time"}
        if "volume" in text.split() or _has_phrase(
            text,
            ["how loud is it", "how loud is my computer"],
        ):
            return {"action": "get_volume"}

        return None

    @staticmethod
    def _volume_endpoint():
        if sys.platform != "win32":
            raise OSError("System volume controls are available on Windows only.")

        from pycaw.pycaw import AudioUtilities

        device = AudioUtilities.GetSpeakers()
        return device.EndpointVolume

    def execute(self, request: dict) -> str:
        action = request["action"]
        if action == "time":
            time_text = dt.datetime.now().strftime("%I:%M %p").lstrip("0")
            return self._message("current_time", time=time_text)

        if action == "date":
            date_text = dt.datetime.now().strftime("%A, %B %d, %Y")
            date_text = date_text.replace(" 0", " ")
            return self._message("current_date", date=date_text)

        if action == "battery":
            return self._battery_message()

        if action == "media_play_pause":
            self._press_media_key(self._MEDIA_KEYS[action])
            return self._message("media_toggled")
        if action == "media_next":
            self._press_media_key(self._MEDIA_KEYS[action])
            return self._message("media_next")
        if action == "media_previous":
            self._press_media_key(self._MEDIA_KEYS[action])
            return self._message("media_previous")

        endpoint = self._volume_endpoint()
        if action == "get_volume":
            percent = round(endpoint.GetMasterVolumeLevelScalar() * 100)
            if endpoint.GetMute():
                return self._message("volume_muted", percent=percent)
            return self._message("current_volume", percent=percent)

        if action == "mute":
            endpoint.SetMute(1, None)
            return self._message("volume_muted_short")
        if action == "unmute":
            endpoint.SetMute(0, None)
            return self._message("volume_unmuted")

        current = round(endpoint.GetMasterVolumeLevelScalar() * 100)
        if action == "volume_up":
            percent = min(100, current + self._volume_step)
        elif action == "volume_down":
            percent = max(0, current - self._volume_step)
        else:
            percent = max(0, min(100, int(request["percent"])))

        endpoint.SetMasterVolumeLevelScalar(percent / 100, None)
        if action == "volume_up":
            return self._message("volume_increased", percent=percent)
        if action == "volume_down":
            return self._message("volume_decreased", percent=percent)
        return self._message("volume_set", percent=percent)

    def _message(self, key: str, **values) -> str:
        template = self._messages.get(key)
        if template:
            return template.format(**values)
        defaults = {
            "current_time": "It's {time}.",
            "current_date": "Today is {date}.",
            "current_volume": "The volume is at {percent} percent.",
            "volume_muted": "The system is muted. Its volume level is {percent} percent.",
            "volume_muted_short": "System volume muted.",
            "volume_unmuted": "System volume unmuted.",
            "volume_set": "Volume set to {percent} percent.",
            "volume_increased": "Volume increased to {percent} percent.",
            "volume_decreased": "Volume decreased to {percent} percent.",
            "media_toggled": "Sent a play or pause command to the active media app.",
            "media_next": "Skipped to the next track.",
            "media_previous": "Went back to the previous track.",
            "battery_unavailable": "I couldn't read the battery status.",
            "battery_missing": "This computer doesn't report a battery.",
            "battery_status": "Battery is at {percent} percent{charging_text}.",
        }
        return defaults[key].format(**values)

    def _battery_message(self) -> str:
        if sys.platform != "win32":
            return self._message("battery_unavailable")

        class SystemPowerStatus(ctypes.Structure):
            _fields_ = [
                ("ACLineStatus", ctypes.c_ubyte),
                ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte),
                ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong),
            ]

        status = SystemPowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return self._message("battery_unavailable")
        if status.BatteryFlag == 128 or status.BatteryLifePercent == 255:
            return self._message("battery_missing")

        if status.ACLineStatus == 1:
            charging_text = " and it is charging"
        elif status.ACLineStatus == 0:
            charging_text = " and it is not charging"
        else:
            charging_text = ""
        return self._message(
            "battery_status",
            percent=status.BatteryLifePercent,
            charging_text=charging_text,
        )

    @staticmethod
    def _press_media_key(virtual_key: int) -> None:
        if sys.platform != "win32":
            raise OSError("Media controls are available on Windows only.")

        keybd_event = ctypes.windll.user32.keybd_event
        keybd_event(virtual_key, 0, 0, 0)
        keybd_event(virtual_key, 0, 0x0002, 0)
