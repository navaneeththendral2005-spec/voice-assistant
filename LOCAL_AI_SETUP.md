# Cleo's local conversation model

Cleo can use Ollama and Qwen3 to answer open-ended questions. Speech and chat
requests stay on this computer: Cleo calls Ollama at `127.0.0.1`, does not send
the conversation to a cloud service, and does not give the model tools to
launch apps or change the computer. Cleo's configured app, timer, media, and
desktop commands still run through their existing deterministic handlers
before this conversational fallback.

## One-time setup on Windows

1. Install Ollama from its [official Windows download page](https://ollama.com/download/windows).
2. Open the project folder in File Explorer and run `setup_local_model.ps1`.
   The script downloads the configured `qwen3:4b` model (about 2.5 GB).
3. Start Cleo. If the Ollama service or model is unavailable, Cleo will say
   what needs to be started or downloaded.

You can also run the setup script in PowerShell from the project folder. To
use a smaller model, run `ollama pull qwen3:1.7b` and change
`local_conversation.model` in Cleo's `settings.json` to `qwen3:1.7b`. The 1.7B
model download is about 1.4 GB; replies may be less capable than the 4B model.

## How to talk to Cleo

Use the configured wake phrase or hold-Control activation as usual, then ask
an open-ended question. Follow-up questions retain the last four chat turns in
memory until Cleo exits. They are not written to Cleo's log. Say a configured
command such as “open the browser” or “set a timer for two minutes” as usual;
those actions are handled before the local conversation model.

The local model cannot perform computer actions, and its answers are limited
to general knowledge. Cleo's live computer-control features remain limited to
the commands already configured in the project. The installed app adds a
Start menu shortcut to download the conversation model later if you skip setup
at first.

## Package Cleo for Windows

Run `build_windows.ps1` from the project folder. It builds a windowless tray
app in `dist\Cleo` and, when the free Inno Setup compiler is installed, creates
`dist\installer\CleoSetup.exe`. The installer creates Start menu and optional
desktop shortcuts without requiring administrator access. It keeps Cleo's
settings and logs in `%LOCALAPPDATA%\Cleo`; uninstalling the app leaves these
user files intact.

The package includes Cleo's Vosk wake-word model. Faster-Whisper's configured
`small.en` transcription model is downloaded by Faster-Whisper into the user's
model cache when first needed; that first use may require internet access. The
separate Ollama chat model is also downloaded once and is not bundled into the
installer, keeping the installer substantially smaller.
