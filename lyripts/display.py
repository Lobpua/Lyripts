"""Native Win32 display enumeration and resolution/refresh switching (zero QRes.exe)."""

from __future__ import annotations

import ctypes
import math
from ctypes import wintypes
from typing import Any

user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUM_CURRENT_SETTINGS = -1
DM_BITSPERPEL = 0x00040000
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_DISPLAYFREQUENCY = 0x00400000

CDS_UPDATEREGISTRY = 0x00000001
DISP_CHANGE_SUCCESSFUL = 0
DISP_CHANGE_RESTART = 1
DISP_CHANGE_BADMODE = -2

DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG),
        ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


user32.EnumDisplayDevicesW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.POINTER(DISPLAY_DEVICEW),
    wintypes.DWORD,
]
user32.EnumDisplayDevicesW.restype = wintypes.BOOL

user32.EnumDisplaySettingsW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.POINTER(DEVMODEW),
]
user32.EnumDisplaySettingsW.restype = wintypes.BOOL

user32.ChangeDisplaySettingsExW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(DEVMODEW),
    wintypes.HWND,
    wintypes.DWORD,
    wintypes.LPVOID,
]
user32.ChangeDisplaySettingsExW.restype = ctypes.c_long


def _new_devmode() -> DEVMODEW:
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    return dm


def calc_aspect(w: int, h: int) -> str:
    """Return human-readable aspect ratio label."""
    if h <= 0 or w <= 0:
        return "—"
    r = w / h
    for name, val in (
        ("16:9", 16 / 9),
        ("16:10", 16 / 10),
        ("4:3", 4 / 3),
        ("5:4", 5 / 4),
        ("21:9", 21 / 9),
        ("32:9", 32 / 9),
    ):
        if abs(r - val) < 0.035:
            return name
    g = math.gcd(w, h)
    return f"{w // g}:{h // g}"


def current_mode(device: str) -> tuple[int, int, int] | None:
    """Return (width, height, hz) for the active mode of device."""
    dm = _new_devmode()
    if not user32.EnumDisplaySettingsW(device, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
        return None
    return int(dm.dmPelsWidth), int(dm.dmPelsHeight), int(dm.dmDisplayFrequency)


def supported_modes(device: str) -> dict[tuple[int, int], list[int]]:
    """Return {(width, height): sorted [hz, ...]} for all 32-bit modes."""
    modes: dict[tuple[int, int], set[int]] = {}
    i = 0
    dm = _new_devmode()
    while user32.EnumDisplaySettingsW(device, i, ctypes.byref(dm)):
        i += 1
        if dm.dmBitsPerPel == 32:
            modes.setdefault(
                (int(dm.dmPelsWidth), int(dm.dmPelsHeight)), set()
            ).add(int(dm.dmDisplayFrequency))
    return {k: sorted(v) for k, v in modes.items()}


def enum_monitors() -> list[dict[str, Any]]:
    """Enumerate all active desktop-attached monitors (ignores disconnected/virtual)."""
    monitors: list[dict[str, Any]] = []
    i = 0
    while True:
        dev = DISPLAY_DEVICEW()
        dev.cb = ctypes.sizeof(dev)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
            break
        i += 1
        if not (dev.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP):
            continue

        code = ""
        mon = DISPLAY_DEVICEW()
        mon.cb = ctypes.sizeof(mon)
        if user32.EnumDisplayDevicesW(dev.DeviceName, 0, ctypes.byref(mon), 0):
            parts = mon.DeviceID.split("\\")
            code = parts[1] if len(parts) > 1 else ""

        cur = current_mode(dev.DeviceName)
        modes = supported_modes(dev.DeviceName)
        if modes:
            native_w, native_h = max(modes, key=lambda k: k[0] * k[1])
            max_hz = max(max(v) for v in modes.values())
        else:
            native_w, native_h, max_hz = (cur[0], cur[1], cur[2]) if cur else (1920, 1080, 60)

        w, h, hz = cur if cur else (native_w, native_h, max_hz)
        num = dev.DeviceName.replace("\\\\.\\DISPLAY", "")
        monitors.append(
            {
                "device": dev.DeviceName,
                "num": num,
                "code": code or f"MON{num}",
                "gpu": dev.DeviceString,
                "primary": bool(dev.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE),
                "width": w,
                "height": h,
                "hz": hz,
                "aspect": calc_aspect(w, h),
                "native_width": native_w,
                "native_height": native_h,
                "max_hz": max_hz,
            }
        )
    return monitors


def apply_mode(
    device: str,
    width: int,
    height: int,
    lock_max: bool = True,
    persist: bool = False,
    target_hz: int | None = None,
) -> tuple[bool, str, int]:
    """Apply an exact driver-validated DEVMODEW preserving/locking refresh rate."""
    modes = supported_modes(device)
    hzs = modes.get((width, height))
    if not hzs:
        return False, f"{width}×{height} не поддерживается этим монитором", 0

    cur = current_mode(device)
    if target_hz is not None and target_hz in hzs:
        hz = target_hz
    elif lock_max or not cur or cur[2] not in hzs:
        hz = hzs[-1]
    else:
        hz = cur[2]

    if cur == (width, height, hz) and not persist:
        return True, f"Уже активно {width}×{height} @ {hz} Hz", hz

    dm = _new_devmode()
    found: DEVMODEW | None = None
    i = 0
    while user32.EnumDisplaySettingsW(device, i, ctypes.byref(dm)):
        i += 1
        if (
            int(dm.dmPelsWidth) == width
            and int(dm.dmPelsHeight) == height
            and int(dm.dmDisplayFrequency) == hz
            and int(dm.dmBitsPerPel) == 32
        ):
            found = dm
            break

    if found is None:
        return False, "Режим не найден в списке драйвера", 0

    found.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY | DM_BITSPERPEL
    flags = CDS_UPDATEREGISTRY if persist else 0
    res = user32.ChangeDisplaySettingsExW(device, ctypes.byref(found), None, flags, None)
    if res == DISP_CHANGE_SUCCESSFUL:
        return True, f"Применено {width}×{height} @ {hz} Hz", hz
    if res == DISP_CHANGE_BADMODE:
        return False, f"Режим {width}×{height} @ {hz} Hz отклонён драйвером", 0
    if res == DISP_CHANGE_RESTART:
        return False, "Для применения требуется перезагрузка", hz
    return False, f"Ошибка смены режима (код {res})", 0
