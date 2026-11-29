#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《星芒稜鏡》(PrismMVStudio) Windows / 跨平台統一打包腳本 (PyInstaller --onedir)
================================================================================
依統一開源規格產出 dist/PrismMVStudio/：
  1. 使用 --onedir（避免將上百 MB 的 FFmpeg 封進 onefile 造成每次啟動解壓緩慢）。
  2. 前端介面檔、星芒圖標與 ffmpeg/ 目錄皆以 --add-data 原樣封裝（不使用 --add-binary）。
  3. 自動將 LICENSE 與 THIRD_PARTY_NOTICES.md 複製到輸出目錄根部，方便打包為 Release ZIP。
"""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
import sys
from pathlib import Path

# 防止 GitHub Actions / Windows 主控台 (cp1252 / cp950) 印出中文時崩潰
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

APP_NAME = "PrismMVStudio"
ENTRY_SCRIPT = "prism_mv_launcher.py"
FRONTEND_HTML = "prism_mv_studio_pro.html"
ROOT_DIR = Path(__file__).resolve().parent


def ensure_build_icon(build_dir: Path) -> Path:
    """在 build/ 內生成多解析度紫金星芒圖標，避免污染倉庫根目錄。"""
    ico_path = build_dir / f"{APP_NAME}.ico"
    build_dir.mkdir(parents=True, exist_ok=True)

    # 優先沿用根目錄現有圖標，否則動態呼叫啟動器內的純 Python 圖標生成器
    root_ico = ROOT_DIR / f"{APP_NAME}.ico"
    if root_ico.is_file() and root_ico.stat().st_size > 200:
        shutil.copy2(root_ico, ico_path)
        return ico_path

    sys.path.insert(0, str(ROOT_DIR))
    import prism_mv_launcher  # noqa: E402

    prism_mv_launcher.generate_starlight_ico(ico_path)
    return ico_path


def copy_release_docs(dist_app_dir: Path) -> None:
    """將授權與第三方聲明文件複製到 dist/PrismMVStudio/ 方便隨 ZIP 發布。"""
    for doc_name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "README.md"):
        src = ROOT_DIR / doc_name
        if src.is_file():
            shutil.copy2(src, dist_app_dir / doc_name)

    ff_lic = ROOT_DIR / "ffmpeg" / "LICENSE.txt"
    if ff_lic.is_file():
        shutil.copy2(ff_lic, dist_app_dir / "FFMPEG_LICENSE.txt")

    ff_readme = ROOT_DIR / "ffmpeg" / "BUILD_README.txt"
    if ff_readme.is_file():
        shutil.copy2(ff_readme, dist_app_dir / "FFMPEG_BUILD_README.txt")


def build() -> None:
    entry_path = ROOT_DIR / ENTRY_SCRIPT
    html_path = ROOT_DIR / FRONTEND_HTML
    if not entry_path.is_file():
        raise FileNotFoundError(f"找不到主程式入口：{entry_path}")
    if not html_path.is_file():
        raise FileNotFoundError(f"找不到前端介面檔：{html_path}")

    build_dir = ROOT_DIR / "build"
    dist_dir = ROOT_DIR / "dist"
    ico_path = ensure_build_icon(build_dir)

    sep = ";" if platform.system() == "Windows" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        f"--name={APP_NAME}",
        f"--icon={ico_path}",
        f"--distpath={dist_dir}",
        f"--workpath={build_dir / 'pyinstaller_work'}",
        f"--specpath={build_dir}",
        # 前端檔與圖標原樣放入內部資源根目錄 (sys._MEIPASS)
        f"--add-data={html_path}{sep}.",
        f"--add-data={ico_path}{sep}.",
    ]

    # 若環境有安裝 pywebview，一併收集 WebView2 原生組件以啟用原生桌面視窗
    if importlib.util.find_spec("webview") is not None:
        cmd.append("--collect-all=webview")
        for extra_mod in ("clr_loader", "pythonnet"):
            if importlib.util.find_spec(extra_mod) is not None:
                cmd.append(f"--collect-all={extra_mod}")

    # 若存在 ffmpeg/ 目錄，以 --add-data 原樣放進 ffmpeg 子目錄（不使用 --add-binary）
    ffmpeg_dir = ROOT_DIR / "ffmpeg"
    if ffmpeg_dir.is_dir() and any(ffmpeg_dir.iterdir()):
        # 只要有放 ffmpeg，就必須三樣齊全，避免發出缺件的打包版（Codex 審查 P2）
        exe_ext = ".exe" if platform.system() == "Windows" else ""
        required = [ffmpeg_dir / f"ffmpeg{exe_ext}", ffmpeg_dir / f"ffprobe{exe_ext}", ffmpeg_dir / "LICENSE.txt", ffmpeg_dir / "BUILD_README.txt"]
        missing = [str(p) for p in required if not p.is_file()]
        if missing:
            sys.exit("[錯誤] ffmpeg 資料夾缺少：" + "、".join(missing))
        print(f"[打包] 偵測到內附 FFmpeg 目錄，將以 --add-data 原樣封裝：{ffmpeg_dir}")
        cmd.append(f"--add-data={ffmpeg_dir}{sep}ffmpeg")
    else:
        print("[打包] 未偵測到 ffmpeg/ 目錄，將打包純主程式版（執行時會自動搜尋系統 PATH / WinGet）。")

    cmd.append(str(entry_path))

    print("[打包] 開始執行 PyInstaller (--onedir)...")
    subprocess.check_call(cmd, cwd=str(ROOT_DIR))

    dist_app_dir = dist_dir / APP_NAME
    copy_release_docs(dist_app_dir)

    exe_name = f"{APP_NAME}.exe" if platform.system() == "Windows" else APP_NAME
    exe_path = dist_app_dir / exe_name
    if not exe_path.is_file():
        raise RuntimeError(f"打包未產生預期執行檔：{exe_path}")

    print(f"[完成] 打包成功！輸出目錄：{dist_app_dir}")
    print(f"[完成] 主執行檔：{exe_path}")


if __name__ == "__main__":
    build()