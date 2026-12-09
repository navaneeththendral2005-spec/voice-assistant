# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_all


project_root = Path(SPECPATH).resolve()
wake_model = project_root / "models" / "wake_words" / "vosk-model-small-en-us-0.15"
if not wake_model.is_dir():
    raise FileNotFoundError(
        f"The Vosk wake-word model is required to build Cleo: {wake_model}"
    )
kokoro_model = project_root / "models" / "kokoro"
kokoro_model_file = kokoro_model / "kokoro-v1.0.onnx"
kokoro_voices_file = kokoro_model / "voices-v1.0.bin"
for model_file in (kokoro_model_file, kokoro_voices_file):
    if not model_file.is_file():
        raise FileNotFoundError(f"The Kokoro speech file is required: {model_file}")

datas = [
    (str(project_root / "settings.json"), "."),
    (str(project_root / "setup_local_model.ps1"), "."),
    (str(wake_model), "models/wake_words/vosk-model-small-en-us-0.15"),
    (str(kokoro_model_file), "models/kokoro"),
    (str(kokoro_voices_file), "models/kokoro"),
]
binaries = []
hiddenimports = [
    "pystray._win32",
    "pyttsx3.drivers.sapi5",
    "pycaw.pycaw",
    "comtypes.gen",
]

for package_name in (
    "av",
    "comtypes",
    "ctranslate2",
    "espeakng_loader",
    "faster_whisper",
    "kokoro_onnx",
    "PIL",
    "pycaw",
    "pystray",
    "pyttsx3",
    "sounddevice",
    "vosk",
):
    package_datas, package_binaries, package_imports = collect_all(package_name)
    datas.extend(package_datas)
    binaries.extend(package_binaries)
    hiddenimports.extend(package_imports)

analysis = Analysis(
    [str(project_root / "tray_app.py")],
    pathex=[str(project_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(analysis.pure)
executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Cleo",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "packaging" / "cleo.ico"),
)
collection = COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Cleo",
)
