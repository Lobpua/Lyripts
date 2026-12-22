"""Bridge API exposed to the WebView2 UI via pywebview js_api."""

from __future__ import annotations

import json
import threading
import time
import uuid
import webbrowser
from typing import Any, Callable

from . import APP_NAME, CREDITS_TEXT, GITHUB_URL, __version__, display
from .hotkeys import to_pynput_hotkey
from .profiles import list_running_processes


class LyriptsAPI:
    """Public JS-callable bridge for Lyripts 2.0 UI."""

    def __init__(
        self,
        config: Any,
        clicker: Any,
        watcher: Any,
        hotkeys: Any,
        on_quit: Callable[[], None],
        on_tray_refresh: Callable[[], None] | None = None,
    ) -> None:
        self._config = config
        self._clicker = clicker
        self._watcher = watcher
        self._hotkeys = hotkeys
        self._on_quit = on_quit
        self._on_tray_refresh = on_tray_refresh
        self._window: Any = None
        self._maximized = False
        self._selected_device: str = str(config.data.get("last_monitor", ""))
        self._stop_poll = threading.Event()
        self._poll_thread: threading.Thread | None = None
        self._last_mode_snapshot: tuple[str, int, int, int] | None = None

    def attach_window(self, window: Any) -> None:
        self._window = window
        self._stop_poll.clear()
        self._poll_thread = threading.Thread(target=self._display_poll_loop, daemon=True)
        self._poll_thread.start()

    def stop(self) -> None:
        self._stop_poll.set()

    def push_event(self, name: str, payload: dict[str, Any] | None = None) -> None:
        if not self._window:
            return
        try:
            arg = json.dumps(payload or {}, ensure_ascii=False)
            self._window.evaluate_js(
                f"window.__lyriptsEvent && window.__lyriptsEvent({json.dumps(name)}, {arg});"
            )
        except Exception:
            pass

    def _display_poll_loop(self) -> None:
        while not self._stop_poll.is_set():
            self._stop_poll.wait(1.5)
            if self._stop_poll.is_set():
                break
            try:
                dev = self._resolve_device()
                if not dev:
                    continue
                cur = display.current_mode(dev)
                if not cur:
                    continue
                snap = (dev, cur[0], cur[1], cur[2])
                if self._last_mode_snapshot is None:
                    self._last_mode_snapshot = snap
                elif snap != self._last_mode_snapshot:
                    self._last_mode_snapshot = snap
                    self.push_event("display_changed", self.get_state())
            except Exception:
                pass

    def _resolve_device(self) -> str:
        mons = display.enum_monitors()
        if not mons:
            return ""
        for m in mons:
            if m["device"] == self._selected_device:
                return m["device"]
        prim = next((m for m in mons if m["primary"]), mons[0])
        self._selected_device = prim["device"]
        return self._selected_device

    # ---- window controls
    def minimize(self) -> None:
        if self._window:
            self._window.minimize()

    def toggle_maximize(self) -> None:
        if not self._window:
            return
        if self._maximized:
            self._window.restore()
            self._maximized = False
        else:
            self._window.maximize()
            self._maximized = True

    def close_window(self) -> None:
        if self._config.data.get("minimize_to_tray", False) and self._window:
            self._window.hide()
            return
        self._on_quit()

    def show_window(self) -> None:
        if self._window:
            self._window.show()
            try:
                self._window.restore()
            except Exception:
                pass

    # ---- state
    def get_state(self) -> dict[str, Any]:
        mons = display.enum_monitors()
        if mons and not any(m["device"] == self._selected_device for m in mons):
            prim = next((m for m in mons if m["primary"]), mons[0])
            self._selected_device = prim["device"]

        active_mon = next(
            (m for m in mons if m["device"] == self._selected_device),
            mons[0] if mons else None,
        )
        modes = display.supported_modes(active_mon["device"]) if active_mon else {}
        if active_mon:
            self._last_mode_snapshot = (
                active_mon["device"],
                active_mon["width"],
                active_mon["height"],
                active_mon["hz"],
            )

        presets = []
        for p in self._config.all_presets():
            hzs = modes.get((p["w"], p["h"]))
            presets.append(
                {
                    **p,
                    "supported": bool(hzs),
                    "max_hz": hzs[-1] if hzs else 0,
                    "frequencies": hzs or [],
                    "active": bool(
                        active_mon
                        and active_mon["width"] == p["w"]
                        and active_mon["height"] == p["h"]
                    ),
                }
            )

        cfg = self._config.snapshot()
        return {
            "app": {
                "name": APP_NAME,
                "version": __version__,
                "github": GITHUB_URL,
                "credits": CREDITS_TEXT,
            },
            "monitors": mons,
            "selected_device": self._selected_device,
            "active_monitor": active_mon,
            "presets": presets,
            "lock_max_hz": bool(cfg.get("lock_max_hz", True)),
            "persist_registry": bool(cfg.get("persist_registry", False)),
            "minimize_to_tray": bool(cfg.get("minimize_to_tray", False)),
            "clicker": self._clicker.get_state(),
            "profiles": cfg.get("profiles", []),
            "active_profile_id": self._watcher.active_profile_id,
            "hotkeys": cfg.get("hotkeys", {}),
        }

    def refresh_monitors(self) -> dict[str, Any]:
        return self.get_state()

    def select_monitor(self, device: str) -> dict[str, Any]:
        self._selected_device = str(device)
        self._config.data["last_monitor"] = self._selected_device
        self._config.save()
        return self.get_state()

    def apply_preset(self, width: int, height: int) -> dict[str, Any]:
        dev = self._resolve_device()
        if not dev:
            return {"ok": False, "message": "Монитор не найден", "state": self.get_state()}
        ok, msg, hz = display.apply_mode(
            dev,
            int(width),
            int(height),
            lock_max=bool(self._config.data.get("lock_max_hz", True)),
            persist=bool(self._config.data.get("persist_registry", False)),
        )
        return {"ok": ok, "message": msg, "hz": hz, "state": self.get_state()}

    def apply_custom(self, width: int, height: int) -> dict[str, Any]:
        dev = self._resolve_device()
        if not dev:
            return {"ok": False, "message": "Монитор не найден", "state": self.get_state()}
        try:
            w, h = int(width), int(height)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Введите целые числа", "state": self.get_state()}

        prev = display.current_mode(dev)
        ok, msg, hz = display.apply_mode(
            dev,
            w,
            h,
            lock_max=bool(self._config.data.get("lock_max_hz", True)),
            persist=bool(self._config.data.get("persist_registry", False)),
        )
        changed = bool(ok and prev and (prev[0] != w or prev[1] != h or prev[2] != hz))
        previous_mode = (
            {"device": dev, "width": prev[0], "height": prev[1], "hz": prev[2]}
            if changed and prev
            else None
        )
        return {
            "ok": ok,
            "message": msg,
            "hz": hz,
            "previous_mode": previous_mode,
            "state": self.get_state(),
        }

    def revert_mode(self, device: str, width: int, height: int, hz: int) -> dict[str, Any]:
        ok, msg, _ = display.apply_mode(
            str(device),
            int(width),
            int(height),
            lock_max=False,
            persist=bool(self._config.data.get("persist_registry", False)),
            target_hz=int(hz),
        )
        return {
            "ok": ok,
            "message": f"Откат: {msg}" if ok else msg,
            "state": self.get_state(),
        }

    def reset_native(self) -> dict[str, Any]:
        dev = self._resolve_device()
        if not dev:
            return {"ok": False, "message": "Монитор не найден", "state": self.get_state()}
        modes = display.supported_modes(dev)
        if not modes:
            return {"ok": False, "message": "Нет доступных режимов", "state": self.get_state()}
        nw, nh = max(modes, key=lambda k: k[0] * k[1])
        ok, msg, hz = display.apply_mode(
            dev,
            nw,
            nh,
            lock_max=True,
            persist=bool(self._config.data.get("persist_registry", False)),
        )
        return {"ok": ok, "message": msg, "hz": hz, "state": self.get_state()}

    def set_display_option(self, key: str, value: bool) -> dict[str, Any]:
        if key in ("lock_max_hz", "persist_registry", "minimize_to_tray"):
            self._config.data[key] = bool(value)
            self._config.save()
        return self.get_state()

    def add_custom_preset(self, width: int, height: int, tag: str = "") -> dict[str, Any]:
        try:
            w, h = int(width), int(height)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Неверный размер", "state": self.get_state()}
        if w < 320 or h < 200 or w > 7680 or h > 4320:
            return {"ok": False, "message": "Диапазон: 320–7680 × 200–4320", "state": self.get_state()}
        existing = {(p["w"], p["h"]) for p in self._config.all_presets()}
        if (w, h) in existing:
            return {"ok": False, "message": f"{w}×{h} уже в списке", "state": self.get_state()}
        ratio = display.calc_aspect(w, h)
        self._config.data.setdefault("custom_presets", []).append(
            {"w": w, "h": h, "ratio": ratio, "tag": (tag.strip() or f"{ratio} Custom")}
        )
        self._config.save()
        return {"ok": True, "message": f"Добавлен пресет {w}×{h}", "state": self.get_state()}

    def remove_custom_preset(self, width: int, height: int) -> dict[str, Any]:
        w, h = int(width), int(height)
        self._config.data["custom_presets"] = [
            p
            for p in self._config.data.get("custom_presets", [])
            if not (int(p["w"]) == w and int(p["h"]) == h)
        ]
        key = f"{w}x{h}"
        pinned = self._config.data.get("pinned_presets", [])
        if key in pinned:
            self._config.data["pinned_presets"] = [k for k in pinned if k != key]
        self._config.save()
        if self._on_tray_refresh:
            self._on_tray_refresh()
        return {"ok": True, "message": f"Удалён пресет {w}×{h}", "state": self.get_state()}

    def toggle_pin_preset(self, width: int, height: int) -> dict[str, Any]:
        w, h = int(width), int(height)
        key = f"{w}x{h}"
        pinned = [str(x).lower() for x in self._config.data.get("pinned_presets", [])]
        if key in pinned:
            pinned = [k for k in pinned if k != key]
            is_pinned = False
            msg = f"Откреплено {w}×{h}"
        else:
            pinned.append(key)
            is_pinned = True
            msg = f"Закреплено {w}×{h}"
        self._config.data["pinned_presets"] = pinned
        self._config.save()
        if self._on_tray_refresh:
            self._on_tray_refresh()
        return {"ok": True, "pinned": is_pinned, "message": msg, "state": self.get_state()}

    # ---- clicker
    def toggle_clicker(self) -> dict[str, Any]:
        st = self._clicker.toggle()
        return {"clicker": st, "state": self.get_state()}

    def update_clicker(self, patch: dict[str, Any]) -> dict[str, Any]:
        st = self._clicker.update(patch or {})
        return {"clicker": st, "state": self.get_state()}

    def start_trigger_capture(self) -> dict[str, Any]:
        def done(value: str | None) -> None:
            self.push_event(
                "trigger_captured",
                {"trigger": value, "clicker": self._clicker.get_state()},
            )

        self._clicker.capture_next_trigger(done)
        return {"listening": True}

    # ---- profiles & hotkeys
    def save_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        name = str(profile.get("name", "")).strip()
        exe = str(profile.get("exe", "")).strip()
        try:
            w, h = int(profile.get("width", 1280)), int(profile.get("height", 960))
        except (TypeError, ValueError):
            return {"ok": False, "message": "Неверное разрешение профиля", "state": self.get_state()}
        if not name or not exe:
            return {"ok": False, "message": "Укажите имя и .exe процесс", "state": self.get_state()}
        if not exe.lower().endswith(".exe"):
            exe += ".exe"
        pid = str(profile.get("id") or f"p-{uuid.uuid4().hex[:8]}")
        item = {
            "id": pid,
            "name": name,
            "exe": exe,
            "width": w,
            "height": h,
            "monitor": str(profile.get("monitor", "")),
            "enabled": bool(profile.get("enabled", True)),
        }
        profiles = self._config.data.setdefault("profiles", [])
        for i, old in enumerate(profiles):
            if old.get("id") == pid:
                profiles[i] = item
                break
        else:
            profiles.append(item)
        self._config.save()
        return {"ok": True, "message": f"Профиль «{name}» сохранён", "state": self.get_state()}

    def delete_profile(self, profile_id: str) -> dict[str, Any]:
        self._config.data["profiles"] = [
            p for p in self._config.data.get("profiles", []) if p.get("id") != profile_id
        ]
        self._config.save()
        return {"ok": True, "message": "Профиль удалён", "state": self.get_state()}

    def toggle_profile(self, profile_id: str, enabled: bool) -> dict[str, Any]:
        for p in self._config.data.get("profiles", []):
            if p.get("id") == profile_id:
                p["enabled"] = bool(enabled)
                break
        self._config.save()
        return {"ok": True, "state": self.get_state()}

    def get_running_processes(self) -> list[str]:
        return list_running_processes()

    def update_hotkeys(self, hotkeys: dict[str, Any]) -> dict[str, Any]:
        for k in ("toggle_clicker", "native_reset", "quick_preset_1"):
            if k in hotkeys:
                val = str(hotkeys[k]).strip().lower()
                if val and to_pynput_hotkey(val) is None:
                    return {
                        "ok": False,
                        "message": f"Неверный формат хоткея: {val}",
                        "state": self.get_state(),
                    }
        hk = self._config.data.setdefault("hotkeys", {})
        for k in ("toggle_clicker", "native_reset", "quick_preset_1"):
            if k in hotkeys:
                hk[k] = str(hotkeys[k]).strip().lower()
        if "quick_preset_1_res" in hotkeys and isinstance(hotkeys["quick_preset_1_res"], list):
            hk["quick_preset_1_res"] = [int(x) for x in hotkeys["quick_preset_1_res"][:2]]
        self._config.save()
        self._hotkeys.reload()
        return {"ok": True, "message": "Горячие клавиши обновлены", "state": self.get_state()}

    def update_general(self, patch: dict[str, Any]) -> dict[str, Any]:
        for k in ("minimize_to_tray", "lock_max_hz", "persist_registry"):
            if k in patch:
                self._config.data[k] = bool(patch[k])
        self._config.save()
        return self.get_state()

    def open_github(self) -> None:
        webbrowser.open(GITHUB_URL)
