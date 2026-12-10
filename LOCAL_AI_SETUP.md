# Cleo's local conversation model

Cleo can use Ollama and `qwen3.5:4b` to answer open-ended questions. Speech and chat
requests stay on this computer: Cleo calls Ollama at `127.0.0.1`, does not send
the conversation to a cloud service, and does not give the model tools to
launch apps or change the computer. Cleo's configured app, timer, media, and
desktop commands still run through their existing deterministic handlers
before this conversational fallback.

## One-time setup on Windows

1. Install Ollama from its [official Windows download page](https://ollama.com/download/windows).
2. Open PowerShell in the project folder and run:

   ```powershell
   .\setup_local_model.ps1
   ```

   The script downloads the configured `qwen3.5:4b` model. The download size
   may change between model revisions.
3. Start Cleo. If the Ollama service or model is unavailable, Cleo will say
   what needs to be started or downloaded.

You can also download the configured model directly with:

```powershell
ollama pull qwen3.5:4b
```

If you choose another Ollama model, pull it first and change
`local_conversation.model` in Cleo's `settings.json` to the exact installed
model name.

## How to talk to Cleo

Use the configured wake phrase or hold-Control activation as usual, then ask
an open-ended question. Follow-up questions retain up to three previous
question-and-answer turns in memory until Cleo exits. They are not written to
Cleo's packaged log. Say a configured command such as “open the browser” or
“set a timer for two minutes” as usual;
those actions are handled before the local conversation model.

The local model cannot perform computer actions, and its answers are limited
to general knowledge. Cleo's live computer-control features remain limited to
the commands already configured in the project. The installed app adds a
Start menu shortcut to download the conversation model later if you skip setup
at first.

## Package Cleo for Windows

Run `build_windows.ps1` from PowerShell in the project folder. It builds a
windowless tray app in a temporary folder and, when Inno Setup is available,
creates `dist\installer\CleoSetup-1.0.0.exe`. The installer creates a Start
menu shortcut and an optional desktop shortcut without requiring
administrator access. It keeps Cleo's settings and logs in
`%LOCALAPPDATA%\Cleo`; uninstalling the app leaves these user files intact.

The package includes Cleo's Vosk wake-word model. Faster-Whisper's configured
`small.en` transcription model is downloaded by Faster-Whisper into the user's
model cache when first needed; that first use may require internet access. The
separate Ollama chat model is also downloaded once and is not bundled into the
installer, keeping the installer substantially smaller.
