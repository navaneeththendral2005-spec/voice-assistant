import logging
import os
import re
import sys
import threading
from logging.handlers import RotatingFileHandler

import pystray
from PIL import Image, ImageDraw

from assistant_controller import AssistantController
from app_paths import app_data_directory
import windows_startup


LOG_DIRECTORY = app_data_directory()
LOG_PATH = LOG_DIRECTORY / "cleo.log"


class _LogWriter:
    def __init__(self, logger, level):
        self.logger = logger
        self.level = level
        self._buffer = ""
        self._lock = threading.Lock()

    def write(self, message):
        with self._lock:
            self._buffer += str(message)
            while "\n" in self._buffer:
                line, self._buffer = self._buffer.split("\n", 1)
                self._write_line(line)

    def _write_line(self, message):
        message = message.strip()
        if not message:
            return

        message = re.sub(
            r"^(Transcript:|Assistant response:).*$",
            r"\1 [redacted]",
            message,
        )
        self.logger.log(self.level, message)

    def flush(self):
        with self._lock:
            if self._buffer:
                self._write_line(self._buffer)
                self._buffer = ""


def _configure_logging():
    LOG_DIRECTORY.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("cleo")
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        LOG_PATH,
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    sys.stdout = _LogWriter(logger, logging.INFO)
    sys.stderr = _LogWriter(logger, logging.ERROR)
    return logger


def _create_icon_image():
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill="#7457D9")
    draw.ellipse((13, 13, 51, 51), outline="#FFFFFF", width=4)
    draw.arc((20, 18, 47, 46), start=55, end=305, fill="#FFFFFF", width=5)
    draw.ellipse((41, 28, 48, 35), fill="#FFD166")
    return image


def _set_icon_status(icon, status, logger):
    icon.title = f"Cleo — {status}"
    try:
        icon.update_menu()
    except Exception:
        pass
    if status.startswith("Error:"):
        logger.error(status)
        try:
            icon.notify(status, "Cleo needs attention")
        except Exception:
            pass


def _compact_menu_status(status):
    """Keep the tray menu narrow while retaining the full status in the tooltip."""
    if status.startswith("Error:"):
        return "Needs attention"

    compact_statuses = {
        "Standby — say Hey Cleo or hold Ctrl": "Standby",
        "Active — say Cleo before each follow-up": "Active",
        "Thinking — local model": "Thinking",
    }
    return compact_statuses.get(status, status)


def main():
    if sys.platform != "win32":
        raise OSError("Cleo's system tray app currently supports Windows only.")

    logger = _configure_logging()
    controller = AssistantController()
    icon_holder = {"icon": None}

    def state_changed(status):
        icon = icon_holder["icon"]
        if icon:
            _set_icon_status(icon, status, logger)

    controller.on_status_change = state_changed

    def open_settings(_icon, _item):
        from settings_window import open_settings_window

        threading.Thread(
            target=open_settings_window,
            args=(controller,),
            name="CleoSettings",
            daemon=True,
        ).start()

    def toggle_pause(_icon, _item):
        controller.toggle_pause()

    def toggle_startup(_icon, _item):
        try:
            windows_startup.set_enabled(not windows_startup.is_enabled())
            logger.info(
                "Start with Windows %s",
                "enabled" if windows_startup.is_enabled() else "disabled",
            )
        except Exception as error:
            logger.exception("Could not update Windows startup setting")
            try:
                _icon.notify(str(error), "Cleo")
            except Exception:
                pass
        _icon.update_menu()

    def open_log(_icon, _item):
        try:
            os.startfile(str(LOG_PATH))
        except OSError as error:
            logger.exception("Could not open the Cleo log")
            try:
                _icon.notify(str(error), "Cleo")
            except Exception:
                pass

    def quit_app(icon, _item):
        controller.request_stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(
            lambda item: f"Cleo: {_compact_menu_status(controller.status)}",
            None,
            enabled=False,
        ),
        pystray.MenuItem(
            lambda item: (
                "Start listening"
                if not controller.is_running
                else (
                    "Resume listening"
                    if controller.is_paused
                    else "Pause listening"
                )
            ),
            toggle_pause,
        ),
        pystray.MenuItem("Settings…", open_settings),
        pystray.MenuItem(
            "Start with Windows",
            toggle_startup,
            checked=lambda item: windows_startup.is_enabled(),
        ),
        pystray.MenuItem("Open Cleo log", open_log),
        pystray.MenuItem("Quit Cleo", quit_app),
    )
    icon = pystray.Icon(
        "Cleo",
        _create_icon_image(),
        "Cleo — Starting",
        menu,
    )
    icon_holder["icon"] = icon
    controller.start()

    logger.info("Cleo tray app starting")
    try:
        icon.run()
    finally:
        try:
            controller.stop()
        except TimeoutError as error:
            logger.error(str(error))
        logger.info("Cleo tray app stopped")
        logger.handlers.clear()


if __name__ == "__main__":
    main()
