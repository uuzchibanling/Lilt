"""Build a portable Windows folder + zip with PyInstaller."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def main() -> None:
    icon = ROOT / "lilt" / "resources" / "lilt.ico"
    if not icon.exists():
        raise SystemExit(f"missing icon: {icon}")

    shutil.rmtree(ROOT / "build", ignore_errors=True)
    shutil.rmtree(DIST / "Lilt", ignore_errors=True)

    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "main.py",
        "--name",
        "Lilt",
        "--onedir",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--noupx",
        "--icon",
        str(icon),
        "--add-data",
        f"{ROOT / 'lilt' / 'resources'};lilt/resources",
        "--distpath",
        str(DIST),
        "--workpath",
        str(ROOT / "build"),
        "--specpath",
        str(ROOT / "build"),
    ]
    subprocess.run(args, cwd=ROOT, check=True)

    app_dir = DIST / "Lilt"
    if not app_dir.is_dir():
        raise SystemExit("PyInstaller did not produce dist/Lilt")

    (app_dir / "README-便携版.txt").write_text(
        "Lilt 便携版\n"
        "===========\n\n"
        "解压整个文件夹后，双击 Lilt.exe 运行。\n"
        "数据会自动保存在同目录的 data\\ 文件夹中，移动整个文件夹即可带走设置和曲库。\n"
        "如果 data\\ 不可写，程序会回退到 %APPDATA%\\Lilt。\n",
        encoding="utf-8",
    )

    zip_path = DIST / "Lilt-portable-win64.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(app_dir.rglob("*")):
            if path.is_file():
                archive.write(path, Path("Lilt") / path.relative_to(app_dir))
    print(f"portable folder: {app_dir}")
    print(f"portable zip:    {zip_path} ({zip_path.stat().st_size / 1024 / 1024:.1f} MB)")


if __name__ == "__main__":
    main()
