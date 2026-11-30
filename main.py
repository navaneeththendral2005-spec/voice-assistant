import json
import re
from math import ceil
from pathlib import Path
from threading import Event

from app_launcher import AppLauncher
from command_handler import CommandHandler
from speech_input import SpeechInput
from speech_output import SpeechOutput
from timer_manager import TimerManager
from timer_parser import TimerCommandParser
from wake_word import WakeWordListener
from window_closer import request_close_all


def load_settings():
    settings_path = Path(__file__).with_name("settings.json")
    return json.loads(settings_path.read_text(encoding="utf-8"))


def format_duration(total_seconds: float) -> str:
    remaining = ceil(total_seconds)
    parts = []

    hours, remaining = divmod(remaining, 3600)
    minutes, seconds = divmod(remaining, 60)

    if hours:
        unit = "hour" if hours == 1 else "hours"
        parts.append(f"{hours} {unit}")

    if minutes:
        unit = "minute" if minutes == 1 else "minutes"
        parts.append(f"{minutes} {unit}")

    if seconds:
        unit = "second" if seconds == 1 else "seconds"
        parts.append(f"{seconds} {unit}")

    return " ".join(parts) or "0 seconds"


def respond(speaker, text: str) -> None:
    print(f"Assistant response: {text}")
    speaker.speak(text)


def normalize_command(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", "", text.casefold())
    return " ".join(cleaned.split())


def matches_configured_phrase(text: str, phrases: list[str]) -> bool:
    normalized_text = f" {normalize_command(text)} "

    return any(
        f" {normalize_command(phrase)} " in normalized_text
        for phrase in phrases
    )


def remove_wake_phrase(transcript: str, wake_phrase: str) -> str:
    words = normalize_command(wake_phrase).split()

    if not words:
        return transcript.strip()

    candidates = [words]

    # Whisper may omit "Hey" and return only "Cleo".
    if len(words) > 1:
        candidates.append(words[1:])

    for candidate in candidates:
        pattern = (
            r"^\s*"
            + r"[^\w]+".join(re.escape(word) for word in candidate)
            + r"(?:\b|$)[^\w]*"
        )
        cleaned, count = re.subn(
            pattern,
            "",
            transcript,
            count=1,
            flags=re.IGNORECASE,
        )

        if count:
            return cleaned.strip()

    return transcript.strip()


def main():
    settings = load_settings()
    messages = settings["messages"]
    timer_settings = settings["timer"]
    close_all_settings = settings["close_all"]
    pending_close_all_confirmation = False

    speaking_event = Event()

    speaker = SpeechOutput(speaking_event)
    listener = SpeechInput(settings["speech_model"], speaking_event)
    wake_word_listener = WakeWordListener(
        settings["wake_word"],
        speaking_event,
        settings["keyboard_activation"],
    )
    command_handler = CommandHandler(settings["commands"])
    timer_parser = TimerCommandParser(timer_settings)
    app_launcher = AppLauncher(settings["apps"])

    def announce_warning(seconds_remaining):
        duration_text = format_duration(seconds_remaining)
        alert = messages["timer_warning"].format(
            duration_text=duration_text
        )
        print(f"\nTimer alert: {alert}")
        speaker.speak(alert)

    def announce_finished():
        alert = messages["timer_finished"]
        print(f"\nTimer alert: {alert}")
        speaker.speak(alert)

    timer_manager = TimerManager(
        on_warning=announce_warning,
        on_finished=announce_finished,
    )

    last_response = None

    while True:
        try:
            wake_audio, wake_text = wake_word_listener.wait_for_wake_word()

            if wake_audio is None and wake_text == "keyboard":
                speaker.speak(
                    messages["keyboard_activation_acknowledged"]
                )
                transcript = listener.listen_until_silence(
                    settings["speech_capture"]
                )

            elif (
                normalize_command(wake_text)
                == normalize_command(settings["wake_word"]["phrase"])
            ):
                speaker.speak(messages["wake_acknowledged"])
                transcript = listener.listen_until_silence(
                    settings["speech_capture"]
                )

            else:
                transcript = listener.transcribe_audio(
                    wake_audio,
                    wake_word_listener.sample_rate,
                )
                transcript = remove_wake_phrase(
                    transcript,
                    settings["wake_word"]["phrase"],
                )

                if not transcript:
                    speaker.speak(messages["wake_acknowledged"])
                    transcript = listener.listen_until_silence(
                        settings["speech_capture"]
                    )

        except KeyboardInterrupt:
            print("\nAssistant stopped listening.")
            timer_manager.cancel()
            break

        if not transcript:
            response = messages["not_heard"]
            respond(speaker, response)
            continue

        print(f"\nTranscript: {transcript}")

        if pending_close_all_confirmation:
            heard = normalize_command(transcript)
            confirmation_phrases = {
                normalize_command(phrase)
                for phrase in close_all_settings["confirmation_phrases"]
            }
            cancel_phrases = {
                normalize_command(phrase)
                for phrase in close_all_settings["cancel_phrases"]
            }

            if heard in confirmation_phrases:
                pending_close_all_confirmation = False

                try:
                    count = request_close_all(
                        close_all_settings["excluded_process_names"]
                    )
                except OSError as error:
                    print(f"Close-all error: {error}")
                    response = messages["close_all_error"]
                else:
                    if count:
                        response = messages["close_all_result"].format(
                            count=count
                        )
                    else:
                        response = messages["close_all_none"]

                respond(speaker, response)
                last_response = response

            elif heard in cancel_phrases:
                pending_close_all_confirmation = False
                response = messages["close_all_cancelled"]
                respond(speaker, response)
                last_response = response

            else:
                respond(speaker, messages["close_all_repeat"])

            continue

        if matches_configured_phrase(
            transcript,
            close_all_settings["phrases"],
        ):
            pending_close_all_confirmation = True
            response = messages["close_all_confirmation"]
            respond(speaker, response)
            last_response = response
            continue

        timer_request = timer_parser.parse(transcript)

        if timer_request:
            action = timer_request["action"]

            if action == "start":
                started = timer_manager.start(
                    duration_seconds=timer_request["duration_seconds"],
                    warning_before_seconds=timer_settings[
                        "warning_before_seconds"
                    ],
                )

                if started:
                    duration_text = format_duration(
                        timer_request["duration_seconds"]
                    )
                    response = messages["timer_started"].format(
                        duration_text=duration_text
                    )
                else:
                    response = messages["timer_already_running"]

            elif action == "check":
                remaining = timer_manager.remaining_seconds()

                if remaining is None:
                    response = messages["timer_none"]
                else:
                    response = messages["timer_remaining"].format(
                        duration_text=format_duration(remaining)
                    )

            elif action == "cancel":
                if timer_manager.cancel():
                    response = messages["timer_cancelled"]
                else:
                    response = messages["timer_none"]

            else:
                response = messages["timer_missing_duration"]

            respond(speaker, response)
            last_response = response
            continue

        app_request = app_launcher.find_requested_app(transcript)

        if app_request:
            app_name, app_settings = app_request

            try:
                app_launcher.launch(app_settings)
                response = messages["app_started"].format(
                    app_name=app_name
                )
            except (OSError, ValueError) as error:
                print(f"Could not open {app_name}: {error}")
                response = messages["app_error"].format(
                    app_name=app_name
                )

            respond(speaker, response)
            last_response = response
            continue

        command = command_handler.identify(transcript)

        if command == "repeat":
            response = last_response or messages["repeat_unavailable"]
            respond(speaker, response)

        elif command == "cancel":
            response = messages["cancelled"]
            respond(speaker, response)
            last_response = response

        elif command == "stop":
            timer_manager.cancel()
            respond(speaker, messages["stopped"])
            break

        else:
            response = messages["heard"].format(text=transcript)
            respond(speaker, response)
            last_response = response


if __name__ == "__main__":
    main()