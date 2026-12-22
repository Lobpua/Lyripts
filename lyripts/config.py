"""Configuration management for Lyripts 2.0."""

from __future__ import annotations

import copy
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

BUILT_IN_PRESETS: list[dict[str, Any]] = [
    {"w": 1440, "h": 1080, "ratio": "4:3", "tag": "4:3 Stretched", "builtin": True},
    {"w": 1280, "h": 960, "ratio": "4:3", "tag": "4:3 Stretched", "builtin": True},
    {"w": 1024, "h": 768, "ratio": "4:3", "tag": "4:3 Classic", "builtin": True},
    {"w": 2560, "h": 1440, "ratio": "16:9", "tag": "QHD Native", "builtin": True},
    {"w": 1920, "h": 1080, "ratio": "16:9", "tag": "Full HD", "builtin": True},
    {"w": 1600, "h": 900, "ratio": "16:9", "tag": "HD+", "builtin": True},
    {"w": 1280, "h": 720, "ratio": "16:9", "tag": "HD", "builtin": True},
    {"w": 1680, "h": 1050, "ratio": "16:10", "tag": "16:10 Wide", "builtin": True},
    {"w": 1440, "h": 900, "ratio": "16:10", "tag": "16:10", "builtin": True},
    {"w": 1280, "h": 1024, "ratio": "5:4", "tag": "5:4 Classic", "builtin": True},
]

DEFAULT_CONFIG: dict[str, Any] = {
    "lock_max_hz": True,
    "persist_registry": False,
    "minimize_to_tray": False,
    "last_monitor": "",
    "custom_presets": [],
    "pinned_presets": [],
    "clicker": {
        "trigger": "mouse4",
        "button": "ЛКМ",
        "mode": "Удержание",
        "interval_ms": 60,
        "randomize": True,
        "emergency_key": "f8",
    },
    "profiles": [
        {
            "id": "cs2-default",
            "name": "CS2",
            "exe": "cs2.exe",
            "width": 1280,
            "height": 960,
            "monitor": "",
            "enabled": False,
        },
        {
            "id": "valorant-default",
            "name": "Valorant",
            "exe": "VALORANT-Win64-Shipping.exe",
            "width": 1440,
            "height": 1080,
            "monitor": "",
            "enabled": False,
        },
    ],
    "hotkeys": {
        "toggle_clicker": "ctrl+alt+c",
        "native_reset": "ctrl+alt+0",
        "quick_preset_1": "ctrl+alt+1",
        "quick_preset_1_res": [1280, 960],
    },
}


def default_config_path() -> Path:
    """Return %APPDATA%\\Lyripts\\config.json or a fallback beside the executable."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / "Lyripts"
    elif getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "config.json"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Config:
    """Thread-safe JSON config store."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else default_config_path()
        self._lock = threading.RLock()
        self.data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        with self._lock:
            if not self.path.exists():
                self.data = copy.deepcopy(DEFAULT_CONFIG)
                return
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self.data = _deep_merge(DEFAULT_CONFIG, raw)
            except (OSError, json.JSONDecodeError):
                self.data = copy.deepcopy(DEFAULT_CONFIG)

    def save(self) -> None:
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(
                    json.dumps(self.data, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            except OSError:
                pass

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.data)

    def all_presets(self) -> list[dict[str, Any]]:
        with self._lock:
            pinned_list = [str(x).lower() for x in self.data.get("pinned_presets", [])]
            pinned_order = {key: idx for idx, key in enumerate(pinned_list)}
            out = copy.deepcopy(BUILT_IN_PRESETS)
            seen = {(p["w"], p["h"]) for p in out}
            for p in self.data.get("custom_presets", []):
                key = (int(p["w"]), int(p["h"]))
                if key not in seen:
                    out.append(
                        {
                            "w": key[0],
                            "h": key[1],
                            "ratio": str(p.get("ratio", "custom")),
                            "tag": str(p.get("tag", "Custom")),
                            "builtin": False,
                        }
                    )
                    seen.add(key)

            for p in out:
                pkey = f"{p['w']}x{p['h']}"
                p["pinned"] = pkey in pinned_order

            pinned_items = [p for p in out if p["pinned"]]
            pinned_items.sort(key=lambda p: pinned_order[f"{p['w']}x{p['h']}"])
            unpinned_items = [p for p in out if not p["pinned"]]
            return pinned_items + unpinned_items
