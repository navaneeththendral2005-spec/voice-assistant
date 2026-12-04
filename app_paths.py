"""Paths for bundled resources and per-user Cleo data."""

import os
import shutil
import sys
from pathlib import Path


PROJECT_DIRECTORY = Path(__file__).resolve().parent


def resource_path(*parts: str) -> Path:
    """Return a path to a resource beside the source or inside a PyInstaller app."""
    bundle_directory = Path(getattr(sys, "_MEIPASS", PROJECT_DIRECTORY))
    return bundle_directory.joinpath(*parts)


def app_data_directory() -> Path:
    """Return Cleo's writable per-user data folder."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        directory = Path(local_app_data) / "Cleo"
    else:
        directory = Path.home() / "AppData" / "Local" / "Cleo"

    directory.mkdir(parents=True, exist_ok=True)
    return directory


def settings_file() -> Path:
    """Use the project settings while developing and AppData when installed."""
    if not getattr(sys, "frozen", False):
        return PROJECT_DIRECTORY / "settings.json"

    target = app_data_directory() / "settings.json"
    if not target.exists():
        bundled_default = resource_path("settings.json")
        if not bundled_default.is_file():
            raise FileNotFoundError(
                f"Cleo's default settings were not bundled: {bundled_default}"
            )

        temporary_target = target.with_suffix(".json.tmp")
        shutil.copyfile(bundled_default, temporary_target)
        temporary_target.replace(target)

    return target
