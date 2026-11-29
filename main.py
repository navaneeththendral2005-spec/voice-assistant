import json
from pathlib import Path

from command_handler import CommandHandler
from speech_input import SpeechInput
from speech_output import SpeechOutput


def load_settings():
    settings_path = Path(__file__).with_name("settings.json")
    return json.loads(settings_path.read_text(encoding="utf-8"))


def main():
    settings = load_settings()
    messages = settings["messages"]

    speaker = SpeechOutput()
    listener = SpeechInput(settings["speech_model"])
    command_handler = CommandHandler(settings["commands"])
    last_response = None

    while True:
        speaker.speak(messages["ready"])

        try:
            transcript = listener.listen_once()
        except KeyboardInterrupt:
            print("\nListening cancelled.")
            break

        if not transcript:
            print("\nNo speech was recognized.")
            response = messages["not_heard"]
            speaker.speak(response)
            continue

        print(f"\nTranscript: {transcript}")
        command = command_handler.identify(transcript)

        if command == "repeat":
            response = last_response or messages["repeat_unavailable"]
            print(f"Assistant response: {response}")
            speaker.speak(response)

        elif command == "cancel":
            response = messages["cancelled"]
            print(f"Assistant response: {response}")
            speaker.speak(response)

        elif command == "stop":
            response = messages["stopped"]
            print(f"Assistant response: {response}")
            speaker.speak(response)
            break

        else:
            response = messages["heard"].format(text=transcript)
            print(f"Assistant response: {response}")
            speaker.speak(response)
            last_response = response


if __name__ == "__main__":
    main()