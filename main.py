"""Lyripts 2.0 — Entry point (Windows 11 MD3 Expressive Resolution Switcher & AutoClicker)."""

from __future__ import annotations

import ctypes
import sys
import threading
from pathlib import Path

import webview

from lyripts.api import LyriptsAPI
from lyripts.clicker import AutoClicker
from lyripts.config import Config
from lyripts.hotkeys import HotkeyManager
from lyripts.profiles import ProfileWatcher
from lyripts.tray import TrayController


def resource_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


def set_dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    set_dpi_aware()
    config = Config()
    shutdown_once = threading.Event()

    api_ref: dict[str, LyriptsAPI] = {}
    tray_ref: dict[str, TrayController] = {}
    window_ref: dict[str, webview.Window] = {}

    def on_clicker_change(state: dict) -> None:
        api = api_ref.get("api")
        if api:
            api.push_event("clicker_changed", state)
        tray = tray_ref.get("tray")
        if tray:
            tray.update_menu()

    def on_watcher_event(name: str, payload: dict) -> None:
        api = api_ref.get("api")
        if api:
            api.push_event(name, payload)

    clicker = AutoClicker(config, on_state_change=on_clicker_change)
    watcher = ProfileWatcher(config, on_event=on_watcher_event)

    def hk_toggle_clicker() -> None:
        st = clicker.toggle()
        api = api_ref.get("api")
        if api:
            api.push_event("clicker_changed", st)
            api.push_event(
                "toast",
                {
                    "message": "Автокликер активирован" if st["armed"] else "Автокликер выключен",
                    "kind": "success" if st["armed"] else "",
                },
            )

    def hk_native_reset() -> None:
        api = api_ref.get("api")
        if api:
            r = api.reset_native()
            api.push_event("display_changed", r["state"])
            api.push_event("toast", {"message": r["message"], "kind": "success" if r["ok"] else "error"})

    def hk_quick_preset(w: int, h: int) -> None:
        api = api_ref.get("api")
        if api:
            r = api.apply_preset(w, h)
            api.push_event("display_changed", r["state"])
            api.push_event("toast", {"message": r["message"], "kind": "success" if r["ok"] else "error"})

    hotkeys = HotkeyManager(
        config,
        on_toggle_clicker=hk_toggle_clicker,
        on_native_reset=hk_native_reset,
        on_quick_preset=hk_quick_preset,
    )

    def shutdown() -> None:
        if shutdown_once.is_set():
            return
        shutdown_once.set()
        hotkeys.stop()
        watcher.stop()
        clicker.shutdown()
        api = api_ref.get("api")
        if api:
            api.stop()
        tray = tray_ref.get("tray")
        if tray:
            tray.stop()
        win = window_ref.get("win")
        if win:
            try:
                win.destroy()
            except Exception:
                pass

    def get_pinned_presets() -> list[tuple[int, int]]:
        out: list[tuple[int, int]] = []
        for item in config.snapshot().get("pinned_presets", []):
            parts = str(item).lower().split("x")
            if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                out.append((int(parts[0]), int(parts[1])))
        return out

    def refresh_tray() -> None:
        tray = tray_ref.get("tray")
        if tray:
            tray.update_menu()

    api = LyriptsAPI(
        config,
        clicker,
        watcher,
        hotkeys,
        on_quit=shutdown,
        on_tray_refresh=refresh_tray,
    )
    api_ref["api"] = api

    tray = TrayController(
        icon_path=resource_path("assets", "icon.png"),
        on_show=api.show_window,
        on_native=hk_native_reset,
        on_toggle_clicker=hk_toggle_clicker,
        is_clicker_armed=clicker.is_armed,
        on_quit=shutdown,
        get_pinned_presets=get_pinned_presets,
        on_apply_preset=hk_quick_preset,
    )
    tray_ref["tray"] = tray

    index_html = resource_path("ui", "index.html")
    window = webview.create_window(
        title="Lyripts",
        url=index_html.as_uri(),
        width=720,
        height=560,
        min_size=(720, 560),
        resizable=True,
        frameless=True,
        easy_drag=False,
        background_color="#11131A",
        js_api=api,
    )
    window_ref["win"] = window
    api.attach_window(window)

    def on_start() -> None:
        tray.start()
        watcher.start()
        hotkeys.reload()

    def on_closed() -> None:
        shutdown()

    window.events.closed += on_closed
    webview.start(
        on_start,
        gui="edgechromium",
        debug=False,
        icon=str(resource_path("assets", "icon.ico")),
    )


if __name__ == "__main__":
    main()
