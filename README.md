# Cleo

A Windows voice assistant that listens for “Hey Cleo,” handles everyday commands, and answers general questions using a local AI model.

## Features

- Open and close configured apps by voice.
- Set, check, and cancel timers.
- Control system volume and media playback.
- Close visible apps after confirmation.
- Ask general questions with Ollama and `qwen3.5:4b`.
- Activate with “Hey Cleo” or hold Ctrl for four seconds.

## Run from source

```powershell
.\.venv\Scripts\python.exe tray_app.py
```

Cleo needs its Vosk wake-word model and Kokoro voice files in `models/`. Ollama and `qwen3.5:4b` are needed for general questions. See [LOCAL_AI_SETUP.md](LOCAL_AI_SETUP.md) for setup details.

## Privacy

Speech processing and voice output run locally. General questions go to Ollama on your computer; the local model cannot control apps or Windows.
