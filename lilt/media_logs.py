"""压制 FFmpeg 后端的初始化日志。

Qt 的 FFmpeg 插件启动时会枚举 Windows 的硬件编码器（av1_mf / h264_mf / hevc_mf），
在 stderr 打出一堆 "could not find any MFT" 之类的行。它们不是播放错误，
但控制台会把 stderr 标红，看起来像出错了。

默认把 FFmpeg 的日志级别降到 QUIET；如果排查问题需要看细节，设置环境变量
LILT_FFMPEG_LOG=info 即可恢复 FFmpeg 的原始输出。
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

AV_LOG_QUIET = -8


def quiet_ffmpeg_logs() -> None:
    if sys.platform != "win32":
        return
    if os.environ.get("LILT_FFMPEG_LOG", "").strip().lower() in {"info", "verbose", "debug"}:
        return

    try:
        import PySide6  # noqa: PLC0415 - 延迟导入，避免无谓开销
    except ImportError:
        return

    base = Path(PySide6.__file__).resolve().parent
    for dll_path in sorted(base.glob("avutil-*.dll")):
        try:
            library = ctypes.CDLL(str(dll_path))
            library.av_log_set_level(AV_LOG_QUIET)
            return
        except (OSError, AttributeError):
            continue
