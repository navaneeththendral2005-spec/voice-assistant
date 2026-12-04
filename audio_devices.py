import sounddevice as sd


def list_input_devices() -> list[dict]:
    """Return stable labels and device IDs for available input devices."""
    host_apis = sd.query_hostapis()
    devices = []

    for device_id, device in enumerate(sd.query_devices()):
        if int(device.get("max_input_channels", 0)) < 1:
            continue

        host_api_id = int(device["hostapi"])
        host_api_name = host_apis[host_api_id]["name"]
        name = device["name"]
        label = f"{name} ({host_api_name})"
        devices.append({
            "id": device_id,
            "name": name,
            "host_api": host_api_name,
            "key": label,
        })

    return devices


def resolve_input_device(device_key: str | None) -> int | None:
    """Resolve a saved device label, or use Windows' current default."""
    if not device_key:
        return None

    for device in list_input_devices():
        if device["key"] == device_key:
            return device["id"]

    raise RuntimeError(
        f"The selected microphone is unavailable: {device_key}. "
        "Choose another microphone in Cleo Settings."
    )


def get_input_device_info(device_id: int | None) -> dict:
    if device_id is None:
        return sd.query_devices(kind="input")
    return sd.query_devices(device_id)
