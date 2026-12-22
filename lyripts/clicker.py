"""Native Win32 SendInput AutoClicker with LLMHF_INJECTED filtering and F8 kill-switch."""

from __future__ import annotations

import ctypes
import random
import threading
import time
from ctypes import wintypes
from typing import Any, Callable

from pynput import keyboard, mouse

# ----------------------------------------------------------------- Win32 SendInput
user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
LLMHF_INJECTED = 0x00000001

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

BUTTON_EVENTS: dict[str, tuple[int, int]] = {
    "ЛКМ": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "ПКМ": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "СКМ": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

MOUSE_TRIGGERS: dict[str, mouse.Button] = {
    "mouse1": mouse.Button.left,
    "mouse2": mouse.Button.right,
    "mouse3": mouse.Button.middle,
    "mouse4": mouse.Button.x1,
    "mouse5": mouse.Button.x2,
}
MOUSE_BUTTON_NAMES: dict[mouse.Button, str] = {v: k for k, v in MOUSE_TRIGGERS.items()}


def _send_mouse_flag(flag: int) -> None:
    inp = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, flag, 0, 0))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def send_click(button_label: str, hold_sec: float = 0.008) -> None:
    down, up = BUTTON_EVENTS.get(button_label, BUTTON_EVENTS["ЛКМ"])
    _send_mouse_flag(down)
    time.sleep(hold_sec)
    _send_mouse_flag(up)


def format_trigger_label(trigger: str) -> str:
    t = (trigger or "mouse4").lower()
    mapping = {
        "mouse1": "Mouse 1",
        "mouse2": "Mouse 2",
        "mouse3": "Mouse 3",
        "mouse4": "Mouse 4",
        "mouse5": "Mouse 5",
    }
    if t in mapping:
        return mapping[t]
    return t.upper() if len(t) <= 3 else t.capitalize()


def _key_to_name(key: keyboard.Key | keyboard.KeyCode) -> str | None:
    if isinstance(key, keyboard.Key):
        return key.name.lower() if key.name else None
    if isinstance(key, keyboard.KeyCode) and key.char:
        return key.char.lower()
    return None


class AutoClicker:
    """Thread-safe trigger-based AutoClicker with Hold/Toggle modes and F8 emergency stop."""

    def __init__(
        self,
        config: Any,
        on_state_change: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._config = config
        self._on_state_change = on_state_change
        self._lock = threading.RLock()

        self._armed = False
        self._clicking = False
        self._stop_evt = threading.Event()
        self._worker: threading.Thread | None = None
        self._mouse_listener: mouse.Listener | None = None
        self._key_listener: keyboard.Listener | None = None

        self._capture_cb: Callable[[str | None], None] | None = None
        self._cap_timer: threading.Timer | None = None
        self._cap_mouse: mouse.Listener | None = None
        self._cap_key: keyboard.Listener | None = None

    def _cfg(self) -> dict[str, Any]:
        return self._config.data["clicker"]

    def is_armed(self) -> bool:
        with self._lock:
            return self._armed

    def is_clicking(self) -> bool:
        with self._lock:
            return self._clicking

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            c = self._cfg()
            ms = max(15, min(250, int(c.get("interval_ms", 60))))
            return {
                "armed": self._armed,
                "clicking": self._clicking,
                "trigger": str(c.get("trigger", "mouse4")).lower(),
                "trigger_label": format_trigger_label(str(c.get("trigger", "mouse4"))),
                "button": str(c.get("button", "ЛКМ")),
                "mode": str(c.get("mode", "Удержание")),
                "interval_ms": ms,
                "cps": round(1000.0 / ms, 1),
                "randomize": bool(c.get("randomize", True)),
                "emergency_key": str(c.get("emergency_key", "f8")).upper(),
            }

    def _notify(self) -> None:
        if self._on_state_change:
            try:
                self._on_state_change(self.get_state())
            except Exception:
                pass

    def _click_loop(self) -> None:
        while not self._stop_evt.is_set():
            with self._lock:
                should_click = self._armed and self._clicking
                c = self._cfg()
                btn = str(c.get("button", "ЛКМ"))
                ms = max(15, min(250, int(c.get("interval_ms", 60))))
                rand = bool(c.get("randomize", True))
            if should_click:
                t0 = time.perf_counter()
                send_click(btn)
                delay = ms / 1000.0
                if rand:
                    delay *= random.uniform(0.85, 1.15)
                remain = max(0.002, delay - (time.perf_counter() - t0))
                self._stop_evt.wait(remain)
            else:
                self._stop_evt.wait(0.01)

    def _handle_trigger(self, pressed: bool) -> None:
        with self._lock:
            if not self._armed:
                return
            mode = str(self._cfg().get("mode", "Удержание"))
            if mode == "Переключение":
                if pressed:
                    self._clicking = not self._clicking
            else:
                self._clicking = pressed

    def _win32_mouse_filter(self, msg: int, data: Any) -> bool:
        # Ignore synthetic events emitted by SendInput so mouse1-3 triggers never self-loop
        flags = getattr(data, "flags", 0)
        if flags & LLMHF_INJECTED:
            return False
        return True

    def _on_mouse_click(self, _x: int, _y: int, button: mouse.Button, pressed: bool) -> None:
        with self._lock:
            trigger = str(self._cfg().get("trigger", "mouse4")).lower()
        target = MOUSE_TRIGGERS.get(trigger)
        if target is not None and button == target:
            self._handle_trigger(pressed)

    def _on_key_press(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        name = _key_to_name(key)
        if not name:
            return
        with self._lock:
            emerg = str(self._cfg().get("emergency_key", "f8")).lower()
            trigger = str(self._cfg().get("trigger", "mouse4")).lower()
            armed = self._armed
        if armed and name == emerg:
            self.disarm(reason="emergency")
            return
        if name == trigger and trigger not in MOUSE_TRIGGERS:
            self._handle_trigger(True)

    def _on_key_release(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        name = _key_to_name(key)
        if not name:
            return
        with self._lock:
            trigger = str(self._cfg().get("trigger", "mouse4")).lower()
        if name == trigger and trigger not in MOUSE_TRIGGERS:
            self._handle_trigger(False)

    def arm(self) -> dict[str, Any]:
        with self._lock:
            if self._armed:
                return self.get_state()
            self._armed = True
            self._clicking = False
            self._stop_evt.clear()
            self._worker = threading.Thread(target=self._click_loop, daemon=True)
            self._worker.start()
            self._mouse_listener = mouse.Listener(
                on_click=self._on_mouse_click,
                win32_event_filter=self._win32_mouse_filter,
            )
            self._mouse_listener.start()
            self._key_listener = keyboard.Listener(
                on_press=self._on_key_press,
                on_release=self._on_key_release,
            )
            self._key_listener.start()
        self._notify()
        return self.get_state()

    def disarm(self, reason: str = "") -> dict[str, Any]:
        ml = kl = None
        with self._lock:
            was_armed = self._armed
            self._armed = False
            self._clicking = False
            self._stop_evt.set()
            ml, kl = self._mouse_listener, self._key_listener
            self._mouse_listener = None
            self._key_listener = None
        if ml:
            try:
                ml.stop()
            except Exception:
                pass
        if kl:
            try:
                kl.stop()
            except Exception:
                pass
        if was_armed:
            self._notify()
        state = self.get_state()
        if reason:
            state["reason"] = reason
        return state

    def toggle(self) -> dict[str, Any]:
        with self._lock:
            armed = self._armed
        return self.disarm() if armed else self.arm()

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            c = self._cfg()
            if "trigger" in patch and patch["trigger"]:
                c["trigger"] = str(patch["trigger"]).strip().lower()
            if "button" in patch and patch["button"] in BUTTON_EVENTS:
                c["button"] = str(patch["button"])
            if "mode" in patch and patch["mode"] in ("Удержание", "Переключение"):
                c["mode"] = str(patch["mode"])
                self._clicking = False
            if "interval_ms" in patch:
                try:
                    c["interval_ms"] = max(15, min(250, int(patch["interval_ms"])))
                except (TypeError, ValueError):
                    pass
            if "randomize" in patch:
                c["randomize"] = bool(patch["randomize"])
            self._config.save()
        self._notify()
        return self.get_state()

    def capture_next_trigger(self, callback: Callable[[str | None], None]) -> None:
        """Listen once for the next mouse button or key press (Esc cancels)."""
        with self._lock:
            if self._cap_mouse is not None or self._cap_timer is not None:
                self._stop_capture()
                callback(None)
                return

        self._capture_cb = callback
        done = threading.Event()

        def finish(value: str | None) -> None:
            if done.is_set():
                return
            done.set()
            cb = self._capture_cb
            self._capture_cb = None
            self._stop_capture()
            if value:
                self.update({"trigger": value})
            if cb:
                cb(value)

        def on_m(_x: int, _y: int, button: mouse.Button, pressed: bool) -> None:
            if not pressed:
                return
            name = MOUSE_BUTTON_NAMES.get(button)
            if name:
                finish(name)

        def on_k(key: keyboard.Key | keyboard.KeyCode) -> None:
            name = _key_to_name(key)
            if not name:
                return
            if name == "esc":
                finish(None)
                return
            if name == str(self._cfg().get("emergency_key", "f8")).lower():
                return
            finish(name)

        def start_listeners() -> None:
            with self._lock:
                self._cap_timer = None
                if done.is_set():
                    return
                self._cap_mouse = mouse.Listener(
                    on_click=on_m,
                    win32_event_filter=self._win32_mouse_filter,
                )
                self._cap_key = keyboard.Listener(on_press=on_k)
                self._cap_mouse.start()
                self._cap_key.start()

        with self._lock:
            self._cap_timer = threading.Timer(0.12, start_listeners)
            self._cap_timer.daemon = True
            self._cap_timer.start()

    def _stop_capture(self) -> None:
        with self._lock:
            timer = self._cap_timer
            self._cap_timer = None
            cm = self._cap_mouse
            ck = self._cap_key
            self._cap_mouse = None
            self._cap_key = None
        if timer:
            timer.cancel()
        for obj in (cm, ck):
            if obj:
                try:
                    obj.stop()
                except Exception:
                    pass

    def shutdown(self) -> None:
        self._stop_capture()
        self.disarm()
