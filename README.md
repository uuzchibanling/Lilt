# Lilt

Windows 本地音乐播放器（Python 3.14 + PySide6）。只读取音乐文件和封面，不修改原文件。

<img width="1000" height="700" alt="image" src="https://github.com/user-attachments/assets/ae293650-67d1-4fee-9cc9-5fea037bf960" />
<img width="1000" height="700" alt="image" src="https://github.com/user-attachments/assets/2a44b2ed-ed1d-49f9-95de-59c398fba274" />


## 下载

[Releases](https://github.com/uuzchibanling/Lilt/releases/latest)：解压后双击 `Lilt.exe` 即可，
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

