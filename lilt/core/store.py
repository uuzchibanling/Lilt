"""本地持久化：曲库索引与设置，JSON + 原子写。

数据目录优先用系统的 AppData；如果那里不可写（比如受限环境、绿色版放只读目录），
自动退回程序目录下的 data/，保证应用总能启动。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QStandardPaths

from .models import AppState, Track


def _app_root() -> Path:
    if getattr(sys, "frozen", False):  # PyInstaller 打包后
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _candidates() -> list[Path]:
    candidates: list[Path] = []
    override = os.environ.get("LILT_DATA_DIR")
    if override:
        candidates.append(Path(override))
    frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        # 便携版：优先把数据放在 exe 旁边，整个目录可整体拷走
        candidates.append(_app_root() / "data")
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    if location:
        candidates.append(Path(location))
    if not frozen:
        candidates.append(_app_root() / "data")
    return candidates


def _writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def default_data_dir() -> Path:
    for candidate in _candidates():
        if _writable(candidate):
            return candidate
    raise RuntimeError("找不到可写的数据目录，请设置 LILT_DATA_DIR 环境变量")


class Store:
    def __init__(self, base: Path | None = None) -> None:
        self.base = Path(base) if base is not None else default_data_dir()
        self.base.mkdir(parents=True, exist_ok=True)
        self.covers_dir = self.base / "covers"
        self.covers_dir.mkdir(parents=True, exist_ok=True)
        self.library_path = self.base / "library.json"
        self.state_path = self.base / "state.json"

    # ── 曲库 ──────────────────────────────────────────

    def load_library(self) -> list[Track]:
        data = self._read_json(self.library_path)
        if not isinstance(data, list):
            return []
        tracks: list[Track] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                tracks.append(Track.from_dict(item))
            except (TypeError, ValueError):
                continue
        return tracks

    def save_library(self, tracks: list[Track]) -> None:
        self._write_json(self.library_path, [t.to_dict() for t in tracks])

    # ── 设置 ──────────────────────────────────────────

    def load_state(self) -> AppState:
        data = self._read_json(self.state_path)
        if not isinstance(data, dict):
            return AppState()
        try:
            return AppState.from_dict(data)
        except (TypeError, ValueError):
            return AppState()

    def save_state(self, state: AppState) -> None:
        self._write_json(self.state_path, state.to_dict())

    # ── 文件工具 ──────────────────────────────────────

    @staticmethod
    def _read_json(path: Path) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    @staticmethod
    def _write_json(path: Path, data: Any) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
