"""Global hotkeys manager powered by pynput.keyboard.GlobalHotKeys."""

from __future__ import annotations

import threading
from typing import Any, Callable

from pynput import keyboard


def to_pynput_hotkey(spec: str) -> str | None:
    """Convert 'ctrl+alt+c' -> '<ctrl>+<alt>+c'."""
    if not spec or not spec.strip():
        return None
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if not parts:
        return None
    special = {
        "ctrl",
        "control",
        "alt",
        "shift",
        "cmd",
        "win",
        "super",
        "tab",
        "space",
        "enter",
        "esc",
        "escape",
        "f1", "f2", "f3", "f4", "f5", "f6",
        "f7", "f8", "f9", "f10", "f11", "f12",
    }
    mapped: list[str] = []
    for p in parts:
        if p in ("control",):
            p = "ctrl"
        elif p in ("win", "super"):
            p = "cmd"
        elif p == "escape":
            p = "esc"
        if p in special:
            mapped.append(f"<{p}>")
        elif len(p) == 1:
            mapped.append(p)
        else:
            return None
    return "+".join(mapped)


class HotkeyManager:
    """Registers and reloads global hotkeys safely."""

    def __init__(
        self,
        config: Any,
        on_toggle_clicker: Callable[[], None],
        on_native_reset: Callable[[], None],
        on_quick_preset: Callable[[int, int], None],
    ) -> None:
        self._config = config
        self._on_toggle_clicker = on_toggle_clicker
        self._on_native_reset = on_native_reset
        self._on_quick_preset = on_quick_preset
        self._lock = threading.RLock()
        self._listener: keyboard.GlobalHotKeys | None = None

    def reload(self) -> None:
        self.stop()
        hk = self._config.snapshot().get("hotkeys", {})
        bindings: dict[str, Callable[[], None]] = {}

        tk = to_pynput_hotkey(str(hk.get("toggle_clicker", "")))
        if tk:
            bindings[tk] = self._on_toggle_clicker

        nr = to_pynput_hotkey(str(hk.get("native_reset", "")))
        if nr and nr not in bindings:
            bindings[nr] = self._on_native_reset

        qp = to_pynput_hotkey(str(hk.get("quick_preset_1", "")))
        res = hk.get("quick_preset_1_res", [1280, 960])
        if qp and qp not in bindings and isinstance(res, list) and len(res) == 2:
            w, h = int(res[0]), int(res[1])
            bindings[qp] = lambda w=w, h=h: self._on_quick_preset(w, h)

        if not bindings:
            return

        with self._lock:
            try:
                self._listener = keyboard.GlobalHotKeys(bindings)
                self._listener.start()
            except Exception:
                self._listener = None

    def stop(self) -> None:
        with self._lock:
            listener = self._listener
            self._listener = None
        if listener:
            try:
                listener.stop()
            except Exception:
                pass
