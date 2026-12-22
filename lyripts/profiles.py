"""Zero-dependency Win32 process watcher for Game Profiles auto-switching."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Any, Callable

from . import display

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wintypes.BOOL
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

_IGNORED_EXES = {
    "system",
    "system idle process",
    "registry",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "fontdrvhost.exe",
    "dwm.exe",
    "sihost.exe",
    "conhost.exe",
    "runtimebroker.exe",
    "ctfmon.exe",
    "dllhost.exe",
    "searchhost.exe",
    "startmenuexperiencehost.exe",
    "shellexperiencehost.exe",
    "textinputhost.exe",
    "taskhostw.exe",
    "applicationframehost.exe",
    "wudfhost.exe",
    "audiodg.exe",
    "spoolsv.exe",
    "winlogon.exe",
    "lsaiso.exe",
    "memcompression",
}


def list_running_exe_set() -> set[str]:
    """Return lowercase executable filenames currently running."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE or not snap:
        return set()
    exes: set[str] = set()
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            name = entry.szExeFile.strip().lower()
            if name:
                exes.add(name)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return exes


def list_running_processes() -> list[str]:
    """Return sorted unique user-relevant .exe process names."""
    return sorted(
        exe
        for exe in list_running_exe_set()
        if exe.endswith(".exe") and exe not in _IGNORED_EXES
    )


class ProfileWatcher:
    """Watches running processes and auto-switches display resolution per enabled profile."""

    def __init__(
        self,
        config: Any,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
        poll_interval: float = 2.0,
    ) -> None:
        self._config = config
        self._on_event = on_event
        self._poll_interval = poll_interval
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._active_profile_id: str | None = None
        self._active_exe: str | None = None
        self._saved_mode: tuple[str, int, int, int] | None = None

    @property
    def active_profile_id(self) -> str | None:
        with self._lock:
            return self._active_profile_id

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_evt.set()

    def _emit(self, name: str, payload: dict[str, Any]) -> None:
        if self._on_event:
            try:
                self._on_event(name, payload)
            except Exception:
                pass

    def _pick_target_device(self, preferred: str) -> str | None:
        mons = display.enum_monitors()
        if not mons:
            return None
        if preferred:
            for m in mons:
                if m["device"] == preferred:
                    return m["device"]
        last = self._config.data.get("last_monitor", "")
        if last:
            for m in mons:
                if m["device"] == last:
                    return m["device"]
        prim = next((m for m in mons if m["primary"]), mons[0])
        return prim["device"]

    def _loop(self) -> None:
        while not self._stop_evt.is_set():
            try:
                self._tick()
            except Exception:
                pass
            self._stop_evt.wait(self._poll_interval)

    def _tick(self) -> None:
        profiles = [
            p
            for p in self._config.snapshot().get("profiles", [])
            if p.get("enabled") and p.get("exe")
        ]
        if not profiles and not self._active_profile_id:
            return

        running = list_running_exe_set()

        with self._lock:
            active_id = self._active_profile_id
            active_exe = self._active_exe
            saved = self._saved_mode

        if active_id:
            still_enabled = any(p.get("id") == active_id for p in profiles)
            if (active_exe not in running) or not still_enabled:
                if saved:
                    dev, sw, sh, shz = saved
                    display.apply_mode(
                        dev, sw, sh, lock_max=False, persist=False, target_hz=shz
                    )
                with self._lock:
                    self._active_profile_id = None
                    self._active_exe = None
                    self._saved_mode = None
                self._emit(
                    "profile_restored",
                    {"profile_id": active_id, "message": "Игра закрыта — разрешение восстановлено"},
                )
            return

        for p in profiles:
            exe = str(p["exe"]).strip().lower()
            if exe in running:
                dev = self._pick_target_device(str(p.get("monitor", "")))
                if not dev:
                    return
                cur = display.current_mode(dev)
                w, h = int(p["width"]), int(p["height"])
                lock_max = bool(self._config.data.get("lock_max_hz", True))
                ok, msg, _ = display.apply_mode(dev, w, h, lock_max=lock_max, persist=False)
                if ok:
                    with self._lock:
                        self._active_profile_id = str(p["id"])
                        self._active_exe = exe
                        self._saved_mode = (dev, cur[0], cur[1], cur[2]) if cur else None
                    self._emit(
                        "profile_activated",
                        {
                            "profile_id": str(p["id"]),
                            "name": str(p.get("name", exe)),
                            "message": f"Профиль {p.get('name', exe)}: {msg}",
                        },
                    )
                return
