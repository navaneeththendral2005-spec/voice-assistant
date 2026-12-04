import ctypes
from ctypes import wintypes


WM_CLOSE = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

SHELL_WINDOW_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
}

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

EnumWindowsCallback = ctypes.WINFUNCTYPE(
    wintypes.BOOL,
    wintypes.HWND,
    wintypes.LPARAM,
)

user32.EnumWindows.argtypes = [
    EnumWindowsCallback,
    wintypes.LPARAM,
]
user32.EnumWindows.restype = wintypes.BOOL

user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [
    wintypes.HWND,
    wintypes.LPWSTR,
    ctypes.c_int,
]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetClassNameW.argtypes = [
    wintypes.HWND,
    wintypes.LPWSTR,
    ctypes.c_int,
]
user32.GetClassNameW.restype = ctypes.c_int

user32.GetWindowThreadProcessId.argtypes = [
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD),
]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD

user32.PostMessageW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.PostMessageW.restype = wintypes.BOOL

kernel32.OpenProcess.argtypes = [
    wintypes.DWORD,
    wintypes.BOOL,
    wintypes.DWORD,
]
kernel32.OpenProcess.restype = wintypes.HANDLE

kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL


def _process_name_for_window(window_handle) -> str | None:
    process_id = wintypes.DWORD()
    user32.GetWindowThreadProcessId(
        window_handle,
        ctypes.byref(process_id),
    )

    if process_id.value == 0:
        return None

    process_handle = kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION,
        False,
        process_id.value,
    )
    if not process_handle:
        return None

    try:
        executable_path = ctypes.create_unicode_buffer(32768)
        path_length = wintypes.DWORD(len(executable_path))

        success = kernel32.QueryFullProcessImageNameW(
            process_handle,
            0,
            executable_path,
            ctypes.byref(path_length),
        )
        if not success:
            return None

        return executable_path.value.rsplit("\\", 1)[-1].casefold()
    finally:
        kernel32.CloseHandle(process_handle)


def request_close_all(excluded_process_names: list[str]) -> int:
    excluded = {
        name.casefold()
        for name in excluded_process_names
    }
    window_handles = []

    def collect_window(window_handle, _):
        if not user32.IsWindowVisible(window_handle):
            return True

        if user32.GetWindowTextLengthW(window_handle) == 0:
            return True

        class_name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(
            window_handle,
            class_name,
            len(class_name),
        )
        if class_name.value in SHELL_WINDOW_CLASSES:
            return True

        process_name = _process_name_for_window(window_handle)
        if process_name and process_name not in excluded:
            window_handles.append(window_handle)

        return True

    callback = EnumWindowsCallback(collect_window)
    if not user32.EnumWindows(callback, 0):
        raise ctypes.WinError(ctypes.get_last_error())

    close_requests_sent = 0
    for window_handle in window_handles:
        if user32.PostMessageW(window_handle, WM_CLOSE, 0, 0):
            close_requests_sent += 1

    return close_requests_sent

def request_close_app(process_names: list[str]) -> int:
    targets = {name.casefold() for name in process_names}
    if not targets:
        return 0

    window_handles = []

    def collect_window(window_handle, _):
        if not user32.IsWindowVisible(window_handle):
            return True

        if user32.GetWindowTextLengthW(window_handle) == 0:
            return True

        class_name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(
            window_handle,
            class_name,
            len(class_name),
        )
        if class_name.value in SHELL_WINDOW_CLASSES:
            return True

        process_name = _process_name_for_window(window_handle)
        if process_name in targets:
            window_handles.append(window_handle)

        return True

    callback = EnumWindowsCallback(collect_window)
    if not user32.EnumWindows(callback, 0):
        raise ctypes.WinError(ctypes.get_last_error())

    close_requests_sent = 0
    for window_handle in window_handles:
        if user32.PostMessageW(window_handle, WM_CLOSE, 0, 0):
            close_requests_sent += 1

    return close_requests_sent