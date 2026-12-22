"""System tray integration using pystray with dynamic pinned preset quick-switch items."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from PIL import Image
import pystray


class TrayController:
    """Background system tray icon with quick actions and pinned resolutions."""

    def __init__(
        self,
        icon_path: Path,
        on_show: Callable[[], None],
        on_native: Callable[[], None],
        on_toggle_clicker: Callable[[], None],
        is_clicker_armed: Callable[[], bool],
        on_quit: Callable[[], None],
        get_pinned_presets: Callable[[], list[tuple[int, int]]] | None = None,
        on_apply_preset: Callable[[int, int], None] | None = None,
    ) -> None:
        self._icon_path = icon_path
        self._on_show = on_show
        self._on_native = on_native
        self._on_toggle_clicker = on_toggle_clicker
        self._is_clicker_armed = is_clicker_armed
        self._on_quit = on_quit
        self._get_pinned_presets = get_pinned_presets
        self._on_apply_preset = on_apply_preset
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def _load_image(self) -> Image.Image:
        if self._icon_path.exists():
            return Image.open(self._icon_path).convert("RGBA")
        return Image.new("RGBA", (64, 64), (183, 196, 255, 255))

    def _menu_items(self):
        yield pystray.MenuItem(
            "Открыть Lyripts",
            lambda _icon, _item: self._on_show(),
            default=True,
        )
        yield pystray.Menu.SEPARATOR

        if self._get_pinned_presets and self._on_apply_preset:
            pinned = self._get_pinned_presets()
            if pinned:
                for w, h in pinned:
                    yield pystray.MenuItem(
                        f"★ {w} × {h}",
                        lambda _icon, _item, w=w, h=h: self._on_apply_preset(w, h),
                    )
                yield pystray.Menu.SEPARATOR

        yield pystray.MenuItem(
            "Сбросить в Native",
            lambda _icon, _item: self._on_native(),
        )
        yield pystray.MenuItem(
            (
                "Автокликер: Выключить"
                if self._is_clicker_armed()
                else "Автокликер: Включить"
            ),
            lambda _icon, _item: self._on_toggle_clicker(),
        )
        yield pystray.Menu.SEPARATOR
        yield pystray.MenuItem("Выход", lambda _icon, _item: self._on_quit())

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        menu = pystray.Menu(self._menu_items)
        self._icon = pystray.Icon("Lyripts", self._load_image(), "Lyripts 2.1", menu)
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def update_menu(self) -> None:
        if self._icon:
            try:
                self._icon.update_menu()
            except Exception:
                pass

    def stop(self) -> None:
        if self._icon:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
