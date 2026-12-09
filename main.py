import json
import re
from math import ceil
from threading import Event

from app_launcher import AppLauncher
from app_paths import settings_file
from command_handler import CommandHandler
from desktop_commands import DesktopCommandHandler
from local_conversation import LocalConversation, LocalConversationError
from speech_input import SpeechInput
from speech_output import SpeechOutput
from timer_manager import TimerManager
from timer_parser import TimerCommandParser
from voice_routines import VoiceRoutineHandler
from wake_word import WakeWordListener
from window_closer import request_close_all, request_close_app


def load_settings():
    settings_path = settings_file()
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


def normalize_intent_command(text: str) -> str:
    text = normalize_command(text)
    text = re.sub(r"^\s*(?:hey\s+)?cleo\b", " ", text)

    filler_phrases = [
        "i would like you to",
        "i need you to",
        "i want you to",
        "id like you to",
        "would you mind",
        "could you",
        "would you",
        "will you",
        "can you",
        "could u",
        "would u",
        "can u",
        "for me",
        "please",
        "kindly",
        "the",
        "a",
        "an",
    ]

    for phrase in filler_phrases:
        text = re.sub(rf"\b{re.escape(phrase)}\b", " ", text)

    return " ".join(text.split())


def matches_configured_phrase(text: str, phrases: list[str]) -> bool:
    normalized_text = f" {normalize_intent_command(text)} "

    return any(
        f" {normalize_intent_command(phrase)} " in normalized_text
        for phrase in phrases
    )


def remove_wake_phrase(transcript: str, wake_phrase: str) -> str:
    words = normalize_command(wake_phrase).split()

    if not words:
        return transcript.strip()

    candidates = [words]

    # Whisper may return only "Cleo" even when the configured phrase is
    # "Hey Cleo".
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


def main(
    stop_event=None,
    pause_event=None,
    status_callback=None,
    speaker_callback=None,
):
    stop_event = stop_event or Event()
    pause_event = pause_event or Event()

    def set_status(status):
        if status_callback:
            status_callback(status)

    settings = load_settings()
    messages = settings["messages"]
    timer_settings = settings["timer"]
    close_all_settings = settings["close_all"]

    speaking_event = Event()

    speaker = SpeechOutput(
        speaking_event,
        settings.get("speech_output", {}),
    )
    if speaker_callback:
        speaker_callback(speaker)

    audio_settings = settings.get("audio", {})
    listener = SpeechInput(
        settings["speech_model"],
        speaking_event,
        audio_settings,
    )
    wake_word_listener = WakeWordListener(
        settings["wake_word"],
        speaking_event,
        settings["keyboard_activation"],
        audio_settings,
    )
    command_handler = CommandHandler(settings["commands"])
    timer_parser = TimerCommandParser(timer_settings)
    app_launcher = AppLauncher(settings["apps"])
    desktop_commands = DesktopCommandHandler({
        **settings.get("desktop_commands", {}),
        "messages": messages,
    })
    routine_handler = VoiceRoutineHandler(settings.get("routines", {}))
    conversation = LocalConversation(
        settings.get("local_conversation", {})
    )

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

    try:
        speaker.prime([
            messages["wake_acknowledged"],
            messages["keyboard_activation_acknowledged"],
        ])
    except RuntimeError as error:
        print(f"Speech warm-up skipped: {error}")

    last_response = None
    pending_close_all_confirmation = False
    pending_app_action = None
    keyboard_session_active = False
    keyboard_session_requires_wake = False
    keyboard_settings = settings["keyboard_activation"]
    active_session_status = "Active — say Cleo before each follow-up"

    try:
        while not stop_event.is_set():
            if pause_event.is_set():
                set_status("Paused")
                stop_event.wait(0.2)
                continue

            set_status(
                active_session_status
                if keyboard_session_active
                else "Standby — say Hey Cleo or hold Ctrl"
            )

            try:
                if keyboard_session_active and keyboard_session_requires_wake:
                    wake_audio, wake_text = (
                        wake_word_listener.wait_for_wake_word(
                            stop_event,
                            pause_event,
                        )
                    )

                    if wake_text == "shutdown":
                        break
                    if wake_text == "paused":
                        continue
                    if wake_audio is None:
                        continue

                    transcript = listener.transcribe_audio(
                        wake_audio,
                        wake_word_listener.sample_rate,
                    )
                    transcript = remove_wake_phrase(
                        transcript,
                        settings["wake_word"]["phrase"],
                    )
                elif (
                    keyboard_session_active
                    or pending_close_all_confirmation
                    or pending_app_action is not None
                ):
                    transcript = listener.listen_until_silence(
                        settings["speech_capture"],
                        stop_event,
                        pause_event,
                    )
                else:
                    wake_audio, wake_text = (
                        wake_word_listener.wait_for_wake_word(
                            stop_event,
                            pause_event,
                        )
                    )

                    if wake_text == "shutdown":
                        break
                    if wake_text == "paused":
                        continue

                    if wake_audio is None and wake_text == "keyboard":
                        keyboard_session_active = True
                        keyboard_session_requires_wake = False
                        set_status(active_session_status)
                        speaker.speak(
                            messages["keyboard_activation_acknowledged"]
                        )
                        transcript = listener.listen_until_silence(
                            settings["speech_capture"],
                            stop_event,
                            pause_event,
                        )
                    elif normalize_command(wake_text) in {
                        normalize_command(phrase)
                        for phrase in settings["wake_word"].get(
                            "phrases",
                            [settings["wake_word"]["phrase"]],
                        )
                    }:
                        speaker.speak(messages["wake_acknowledged"])
                        transcript = listener.listen_until_silence(
                            settings["speech_capture"],
                            stop_event,
                            pause_event,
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
                                settings["speech_capture"],
                                stop_event,
                                pause_event,
                            )

            except KeyboardInterrupt:
                print("\nAssistant stopped listening.")
                timer_manager.cancel()
                break

            if not transcript:
                if stop_event.is_set():
                    break
                if keyboard_session_active:
                    continue

                if pending_close_all_confirmation:
                    continue

                response = messages["not_heard"]
                respond(speaker, response)
                continue

            print(f"\nTranscript: {transcript}")

            if keyboard_session_active:
                keyboard_session_requires_wake = True

            if pending_close_all_confirmation:
                heard = normalize_intent_command(transcript)

                confirmation_phrases = {
                    normalize_intent_command(phrase)
                    for phrase in close_all_settings["confirmation_phrases"]
                }
                cancel_phrases = {
                    normalize_intent_command(phrase)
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

            if pending_app_action is not None:
                pending_action = pending_app_action
                app_match = app_launcher.find_app_by_name(transcript)
                if app_match:
                    app_name, app_settings = app_match
                    app_request = (
                        pending_action,
                        app_name,
                        app_settings,
                    )
                    pending_app_action = None
                else:
                    pending_command = command_handler.identify(
                        normalize_intent_command(transcript)
                    )

                    if pending_command == "cancel":
                        pending_app_action = None
                        response = messages["cancelled"]
                        respond(speaker, response)
                        last_response = response
                        continue

                    if pending_command == "stop":
                        if keyboard_session_active and matches_configured_phrase(
                            transcript,
                            keyboard_settings.get("end_session_phrases", []),
                        ):
                            keyboard_session_active = False
                            keyboard_session_requires_wake = False
                            set_status("Standby — say Hey Cleo or hold Ctrl")
                            response = messages["keyboard_session_ended"]
                            pending_app_action = None
                            respond(speaker, response)
                            last_response = response
                            continue
                        else:
                            pending_app_action = None
                            timer_manager.cancel()
                            respond(speaker, messages["stopped"])
                            break

                    response = messages["app_target_repeat"]
                    respond(speaker, response)
                    last_response = response
                    pending_app_action = pending_action
                    continue
            else:
                app_request = app_launcher.find_requested_app(transcript)

            if keyboard_session_active and matches_configured_phrase(
                transcript,
                keyboard_settings.get("end_session_phrases", []),
            ):
                keyboard_session_active = False
                keyboard_session_requires_wake = False
                set_status("Standby — say Hey Cleo or hold Ctrl")
                response = messages["keyboard_session_ended"]
                respond(speaker, response)
                last_response = response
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

            routine_request = routine_handler.find(transcript)

            if routine_request:
                routine_key, routine = routine_request
                routine_name = routine.get("name", routine_key)
                opened, failed = routine_handler.launch(
                    routine,
                    settings["apps"]["available"],
                    app_launcher,
                )

                if failed and not opened:
                    response = messages["routine_error"].format(
                        routine_name=routine_name
                    )
                elif failed:
                    response = messages["routine_partial"].format(
                        routine_name=routine_name,
                        failed_apps=", ".join(failed),
                    )
                else:
                    response = messages["routine_started"].format(
                        routine_name=routine_name
                    )

                print(
                    f"Routine {routine_name}: opened {opened}; "
                    f"could not open {failed}."
                )
                respond(speaker, response)
                last_response = response
                continue

            if not app_request:
                requested_action = app_launcher.find_requested_action(
                    transcript
                )
                if requested_action:
                    pending_app_action = requested_action
                    response = messages["app_ask_target"].format(
                        action=requested_action
                    )
                    respond(speaker, response)
                    last_response = response
                    continue

            if app_request:
                action, app_name, app_settings = app_request
                supported_actions = app_settings.get("actions", ["open"])

                if action not in supported_actions:
                    response = messages["app_close_unsupported"]

                elif action == "open":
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

                else:
                    try:
                        count = request_close_app(
                            app_settings.get("process_names", [])
                        )
                    except OSError as error:
                        print(f"Could not close {app_name}: {error}")
                        response = messages["app_close_error"].format(
                            app_name=app_name
                        )
                    else:
                        if count:
                            response = messages["app_closed"].format(
                                app_name=app_name
                            )
                        else:
                            response = messages["app_not_running"].format(
                                app_name=app_name
                            )

                respond(speaker, response)
                last_response = response
                continue

            desktop_request = desktop_commands.parse(transcript)

            if desktop_request:
                try:
                    if desktop_request["action"] == "mute":
                        response = messages["volume_muting"]
                        respond(speaker, response)
                        result = desktop_commands.execute(desktop_request)
                        print(f"Desktop command result: {result}")
                    else:
                        response = desktop_commands.execute(desktop_request)
                        respond(speaker, response)
                except Exception as error:
                    print(f"Desktop command failed: {error}")
                    response = messages["desktop_command_error"]
                    respond(speaker, response)

                last_response = response
                continue

            command = command_handler.identify(
                normalize_intent_command(transcript)
            )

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
                if conversation.enabled:
                    set_status("Thinking — local model")
                    try:
                        response = conversation.reply_stream(
                            transcript,
                            on_chunk=speaker.speak,
                        )
                    except LocalConversationError as error:
                        print(f"Local conversation unavailable: {error}")
                        response = str(error)
                        respond(speaker, response)
                    else:
                        print(f"Assistant response: {response}")
                    last_response = response
                    continue
                elif keyboard_session_active:
                    print(
                        "No configured command matched for this transcript; "
                        "ignoring it."
                    )
                    continue

                response = messages["heard"].format(text=transcript)
                respond(speaker, response)
                last_response = response
    finally:
        timer_manager.cancel()
        speaker.close()
        if speaker_callback:
            speaker_callback(None)
        set_status("Stopped")


if __name__ == "__main__":
    main()
