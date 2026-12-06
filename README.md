# Lilt

Windows 本地音乐播放器（Python 3.14 + PySide6）。
本地优先、绿色便携，只读取音乐文件和封面，不修改原文件。

## 下载

便携版见 [Releases](https://github.com/uuzchibanling/Lilt/releases/latest)：解压后双击 `Lilt.exe` 即可，
需要 Windows 10/11。

## 开发与构建

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

本地可复现打包：

```powershell
pip install pyinstaller
.\.venv\Scripts\python.exe packaging\build_portable.py
```

产物在本地 `dist\`（不纳入仓库，软件包以 Release 为准）。
