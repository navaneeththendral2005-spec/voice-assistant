# Voice-First Desktop Assistant

A prototype exploring a desktop assistant that listens to spoken input, shows what it recognized, and responds aloud.

## Current features — Batch 1

- Records one turn from the default microphone; press **Enter** when you finish speaking.
- Transcribes English speech locally with faster-whisper.
- Displays the recognized transcript in the terminal.
- Reads its response aloud using a voice installed in Windows.
- Supports configurable **repeat**, **cancel**, and **stop** commands.

## Privacy

Speech transcription runs locally. The first run downloads the `small.en` model, which faster-whisper caches on the computer; internet access is needed for that initial download. The recording is temporarily written to a WAV file for transcription and deleted afterward. The assistant does not upload microphone audio to a speech service.

## Requirements

- Windows
- Python 3.13
- Microphone and speakers or headphones

## Setup

Open PowerShell in the project folder and run:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
.\.venv\Scripts\python.exe main.py
```

Wait for the ready message, speak, and press **Enter** to finish recording. The transcript and assistant response appear in the terminal; the response is also spoken aloud.

To use a voice command, say it during a turn and press **Enter**:

- **Repeat** — speaks the previous response again.
- **Cancel** — discards that turn and returns to listening.
- **Stop** — ends the assistant session.

Command aliases and response messages are in `settings.json`.

## Project files

- `main.py` — runs the assistant session.
- `speech_input.py` — records microphone audio and transcribes it.
- `speech_output.py` — speaks responses.
- `command_handler.py` — matches recognized phrases to commands.
- `settings.json` — model options, command aliases, and messages.
- `requirements.txt` — Python package dependencies.

## Current limitations

This is an early prototype with a terminal interface and an English-only model. Speech recognition can make mistakes, especially with unfamiliar accents or background noise. Read the transcript carefully; the current commands control the assistant session and do not perform computer actions.