"""Build script for Lyripts 2.0 — supports --onefile (default) and --all (onefile + portable zip + SHA-256)."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"


def _base_pyinstaller_args() -> list[str]:
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--icon",
        str(ROOT / "assets" / "icon.ico"),
        "--add-data",
        f"{ROOT / 'ui'};ui",
        "--add-data",
        f"{ROOT / 'assets'};assets",
        "--collect-all",
        "webview",
        "--hidden-import",
        "pynput.mouse._win32",
        "--hidden-import",
        "pynput.keyboard._win32",
        "--hidden-import",
        "pystray._win32",
        "--exclude-module",
        "PySide6",
        "--exclude-module",
        "PyQt5",
        "--exclude-module",
        "PyQt6",
        "--exclude-module",
        "customtkinter",
        "--exclude-module",
        "playwright",
    ]


def build_onefile() -> Path:
    cmd = [
        *_base_pyinstaller_args(),
        "--onefile",
        "--name",
        "Lyripts",
        "--workpath",
        str(BUILD / "onefile"),
        "--distpath",
        str(DIST),
        "--specpath",
        str(BUILD / "spec-onefile"),
        str(ROOT / "main.py"),
    ]
    print("Running (onefile):", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    exe = DIST / "Lyripts.exe"
    print(f"Built: {exe} ({exe.stat().st_size / (1024 * 1024):.1f} MB)")
    return exe


def build_portable_zip() -> Path:
    cmd = [
        *_base_pyinstaller_args(),
        "--onedir",
        "--name",
        "Lyripts-portable",
        "--workpath",
        str(BUILD / "onedir"),
        "--distpath",
        str(DIST),
        "--specpath",
        str(BUILD / "spec-onedir"),
        str(ROOT / "main.py"),
    ]
    print("Running (onedir):", " ".join(cmd))
    subprocess.run(cmd, cwd=ROOT, check=True)
    folder = DIST / "Lyripts-portable"
    # Keep executable named Lyripts.exe inside the portable folder
    src_exe = folder / "Lyripts-portable.exe"
    dst_exe = folder / "Lyripts.exe"
    if src_exe.exists():
        if dst_exe.exists():
            dst_exe.unlink()
        src_exe.rename(dst_exe)
    zip_base = DIST / "Lyripts-portable"
    zip_path = Path(shutil.make_archive(str(zip_base), "zip", root_dir=DIST, base_dir="Lyripts-portable"))
    print(f"Built: {zip_path} ({zip_path.stat().st_size / (1024 * 1024):.1f} MB)")
    return zip_path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksums(files: list[Path]) -> Path:
    out = DIST / "SHA256SUMS.txt"
    lines = [f"{sha256_file(p)}  {p.name}" for p in files if p.exists()]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote checksums:\n{out.read_text(encoding='utf-8').strip()}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Lyripts 2.0 release artifacts")
    parser.add_argument(
        "--all",
        action="store_true",
        help="Build both Lyripts.exe (--onefile), Lyripts-portable.zip (--onedir), and SHA256SUMS.txt",
    )
    args = parser.parse_args()

    built: list[Path] = [build_onefile()]
    if args.all:
        built.append(build_portable_zip())
        write_checksums(built)


if __name__ == "__main__":
    main()
