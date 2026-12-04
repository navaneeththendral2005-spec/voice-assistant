import json
import threading
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from audio_devices import list_input_devices
from app_paths import settings_file


DEFAULT_MICROPHONE = "Windows default microphone"
DEFAULT_VOICE = "Windows default voice"


def _settings_path() -> Path:
    return settings_file()


def _load_settings() -> dict:
    return json.loads(_settings_path().read_text(encoding="utf-8"))


def _save_settings(settings: dict) -> None:
    path = _settings_path()
    temporary_path = path.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


class SettingsWindow:
    def __init__(self, controller):
        self.controller = controller
        self.settings = _load_settings()
        self.root = tk.Tk()
        self.root.title("Cleo Settings")
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self._saved = False
        self._voice_previewed = False
        self._old_voice_id = self.settings.get("speech_output", {}).get(
            "voice_id"
        )
        self._device_map = {}
        self._voice_map = {DEFAULT_VOICE: None}

        frame = ttk.Frame(self.root, padding=18)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(
            frame,
            text="Choose Cleo's microphone and speaking voice.",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 14))

        ttk.Label(frame, text="Microphone").grid(
            row=1, column=0, sticky="w", padx=(0, 14), pady=5
        )
        self.microphone_var = tk.StringVar()
        self.microphone_combo = ttk.Combobox(
            frame,
            textvariable=self.microphone_var,
            state="readonly",
            width=48,
        )
        self.microphone_combo.grid(row=1, column=1, sticky="ew", pady=5)

        ttk.Label(frame, text="Voice").grid(
            row=2, column=0, sticky="w", padx=(0, 14), pady=5
        )
        self.voice_var = tk.StringVar()
        self.voice_combo = ttk.Combobox(
            frame,
            textvariable=self.voice_var,
            state="readonly",
            width=48,
        )
        self.voice_combo.grid(row=2, column=1, sticky="ew", pady=5)

        controls = ttk.Frame(frame)
        controls.grid(row=3, column=0, columnspan=2, sticky="e", pady=(18, 0))
        ttk.Button(controls, text="Refresh lists", command=self.refresh).grid(
            row=0, column=0, padx=(0, 8)
        )
        ttk.Button(controls, text="Preview voice", command=self.preview).grid(
            row=0, column=1, padx=(0, 8)
        )
        ttk.Button(controls, text="Cancel", command=self.close).grid(
            row=0, column=2, padx=(0, 8)
        )
        self.save_button = ttk.Button(
            controls,
            text="Save and restart Cleo",
            command=self.save,
        )
        self.save_button.grid(row=0, column=3)

        self._populate_microphones()
        self._populate_voices()

    def _populate_microphones(self):
        try:
            devices = list_input_devices()
        except Exception as error:
            messagebox.showerror(
                "Microphone list unavailable",
                str(error),
                parent=self.root,
            )
            devices = []

        self._device_map = {DEFAULT_MICROPHONE: None}
        for device in devices:
            self._device_map[device["key"]] = device["key"]

        values = list(self._device_map)
        self.microphone_combo["values"] = values
        selected = self.settings.get("audio", {}).get("input_device")
        selected_label = next(
            (label for label, key in self._device_map.items() if key == selected),
            DEFAULT_MICROPHONE,
        )
        self.microphone_var.set(selected_label)

    def _populate_voices(self):
        voices = self.controller.available_voices()
        self._voice_map = {DEFAULT_VOICE: None}
        labels = [DEFAULT_VOICE]
        for index, voice in enumerate(voices, start=1):
            label = f"{voice['name']} ({index})"
            labels.append(label)
            self._voice_map[label] = voice["id"]

        self.voice_combo["values"] = labels
        selected_id = self.settings.get("speech_output", {}).get("voice_id")
        selected_label = next(
            (
                label
                for label, voice_id in self._voice_map.items()
                if voice_id == selected_id
            ),
            DEFAULT_VOICE,
        )
        self.voice_var.set(selected_label)

    def refresh(self):
        self._populate_microphones()
        self._populate_voices()

    def preview(self):
        voice_id = self._voice_map.get(self.voice_var.get())
        self._voice_previewed = True

        def run_preview():
            try:
                self.controller.preview_voice(voice_id)
            except Exception as error:
                self.root.after(
                    0,
                    lambda error=error: messagebox.showerror(
                        "Voice preview failed",
                        str(error),
                        parent=self.root,
                    ),
                )

        threading.Thread(target=run_preview, daemon=True).start()

    def save(self):
        self.save_button.configure(state="disabled")
        self.settings.setdefault("audio", {})["input_device"] = (
            self._device_map.get(self.microphone_var.get())
        )
        self.settings.setdefault("speech_output", {})["voice_id"] = (
            self._voice_map.get(self.voice_var.get())
        )

        try:
            _save_settings(self.settings)
        except OSError as error:
            self.save_button.configure(state="normal")
            messagebox.showerror(
                "Could not save settings",
                str(error),
                parent=self.root,
            )
            return

        self._saved = True
        self.root.title("Cleo Settings — restarting…")

        def restart():
            try:
                self.controller.restart()
            except Exception as error:
                self.root.after(0, self._show_restart_error, error)
            else:
                self.root.after(0, self._show_restart_success)

        threading.Thread(target=restart, daemon=True).start()

    def _show_restart_error(self, error):
        self.root.title("Cleo Settings")
        self.save_button.configure(state="normal")
        messagebox.showerror(
            "Cleo could not restart",
            str(error),
            parent=self.root,
        )

    def _show_restart_success(self):
        messagebox.showinfo(
            "Settings applied",
            "Cleo restarted with your new settings.",
            parent=self.root,
        )
        self.root.destroy()

    def close(self):
        if self._voice_previewed and not self._saved:
            try:
                self.controller.set_voice(self._old_voice_id)
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def open_settings_window(controller):
    SettingsWindow(controller).run()
