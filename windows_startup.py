import sys
from pathlib import Path


APP_REGISTRY_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_REGISTRY_VALUE = "Cleo Voice Assistant"


def _startup_command() -> str:
    if sys.platform != "win32":
        raise OSError("Windows startup settings are only available on Windows.")

    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        if not executable.is_file():
            raise FileNotFoundError(
                f"Could not find the Cleo application: {executable}"
            )
        return f'"{executable}"'

    pythonw = Path(sys.executable).resolve().with_name("pythonw.exe")
    if not pythonw.is_file():
        raise FileNotFoundError(
            f"Could not find the windowless Python launcher: {pythonw}"
        )

    tray_script = Path(__file__).resolve().with_name("tray_app.py")
    return f'"{pythonw}" "{tray_script}"'


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False

    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APP_REGISTRY_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_REGISTRY_VALUE)
            return bool(value)
    except FileNotFoundError:
        return False


def set_enabled(enabled: bool) -> None:
    if sys.platform != "win32":
        raise OSError("Windows startup settings are only available on Windows.")

    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APP_REGISTRY_KEY) as key:
        if enabled:
            winreg.SetValueEx(
                key,
                APP_REGISTRY_VALUE,
                0,
                winreg.REG_SZ,
                _startup_command(),
            )
        else:
            try:
                winreg.DeleteValue(key, APP_REGISTRY_VALUE)
            except FileNotFoundError:
                pass
