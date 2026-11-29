#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《星芒稜鏡》獨立桌面版 MV 編輯工作站啟動器與樣本級音訊母帶引擎
(PrismMVStudio Launcher v3.4.0 — 樣本級零漂移＋開源統一規格版)
================================================================================
核心特性：
  1. 樣本級母帶引擎：將輸入音訊透過 FFmpeg 解碼為 32-bit float IEEE WAV，
     支援解析 MP3 LAME (Xing/Info) 標頭並以 -flags2 +skip_manual 精準裁切
     編解碼空白（缺標頭不猜測，依實際解碼樣本數計算真實時長），並計算 SHA-256。
  2. 匯出直混無損母帶：/api/transcode 匯出前先核對母帶 SHA-256，通過後直接
     以 -map 0:v:0 -map 1:a:0 混入無損 WAV 母帶，避免二次有損壓縮與結尾切音。
  3. 三層路徑分離：
     - 內附唯讀資源：sys._MEIPASS（打包版）或原始碼目錄
     - 使用者設定與母帶暫存：%APPDATA%/PrismMVStudio/（不寫入 exe 所在目錄）
     - 輸出資料夾：預設為使用者「影片/PrismMVStudio」，可於介面自由切換並記住
  4. FFmpeg 搜尋順序：
     環境變數 (PRISM_FFMPEG_PATH / FFMPEG_PATH) → 內附 ffmpeg/ → PATH → WinGet
"""

from __future__ import annotations

import ctypes
import glob
import hashlib
import hmac
import json
import secrets
import math
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
import zlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 防止 Windows 主控台 (cp1252 / cp950) 印出中文或符號時崩潰
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

APP_NAME = "PrismMVStudio"
APP_VERSION = "3.4.0"
WINDOW_TITLE = f"《星芒稜鏡》MV 編輯工作站 v{APP_VERSION}"
APP_USER_MODEL_ID = f"PrismMVStudio.Desktop.App.v{APP_VERSION.replace('.', '')}"
FRONTEND_FILENAME = "prism_mv_studio_pro.html"

STARLIGHT_FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#22134a"/><stop offset="55%" stop-color="#110924"/><stop offset="100%" stop-color="#070410"/>
    </linearGradient>
    <linearGradient id="ring" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#7B68EE"/><stop offset="50%" stop-color="#E082FF"/><stop offset="100%" stop-color="#FFE6A3"/>
    </linearGradient>
    <radialGradient id="glow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#FFE6A3" stop-opacity="0.95"/><stop offset="35%" stop-color="#E082FF" stop-opacity="0.55"/><stop offset="100%" stop-color="#7B68EE" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect x="10" y="10" width="236" height="236" rx="54" fill="url(#bg)" stroke="url(#ring)" stroke-width="10"/>
  <circle cx="128" cy="128" r="88" fill="url(#glow)"/>
  <path d="M128 34 Q138 118 222 128 Q138 138 128 222 Q118 138 34 128 Q118 118 128 34 Z" fill="#FFF8DC"/>
  <path d="M128 70 Q134 122 186 128 Q134 134 128 186 Q122 134 70 128 Q122 122 128 70 Z" fill="#FFFFFF"/>
</svg>"""

# 動態注入前端的桌面版「100% 滿版貼齊＋高解析 rem 響應式大字體」覆寫樣式
# 全程不使用 CSS zoom / transform: scale，保護舞台拖曳對位座標 100% 精準
DESKTOP_FULLBLEED_INJECT = """
<style id="prism-desktop-fullbleed">
  :root {
    --prism-ui-rem: clamp(15.5px, 0.92vw, 22px);
  }
  html {
    font-size: var(--prism-ui-rem) !important;
    width: 100vw !important;
    height: 100vh !important;
    margin: 0 !important;
    padding: 0 !important;
    overflow: hidden !important;
  }
  body {
    width: 100vw !important;
    height: 100vh !important;
    margin: 0 !important;
    padding: 0 !important;
    overflow: hidden !important;
    font-size: 0.95rem !important;
    background: #07060d !important;
  }
  body > div:first-of-type,
  body > div[class*="max-w-"] {
    max-width: 100vw !important;
    width: 100vw !important;
    height: 100vh !important;
    min-height: 100vh !important;
    max-height: 100vh !important;
    margin: 0 !important;
    padding: 0.55rem 0.75rem !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 0.6rem !important;
    box-sizing: border-box !important;
    overflow: hidden !important;
  }
</style>
<script id="prism-desktop-layout-helper">
(() => {
  let resizeTimer = null;
  const ro = new ResizeObserver(() => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => window.dispatchEvent(new Event('resize')), 80);
  });
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { if (document.body) ro.observe(document.body); }, { once: true });
  } else if (document.body) {
    ro.observe(document.body);
  }
})();
</script>
"""


def get_app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_bundle_resource_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def get_user_data_dir() -> Path:
    """使用者設定與暫存目錄（絕不寫在 exe 旁邊）。"""
    if platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    elif platform.system() == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    target = base / APP_NAME
    target.mkdir(parents=True, exist_ok=True)
    return target


def _set_windows_app_id() -> None:
    if platform.system() != "Windows":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass


# =============================================================================
# 1. 純 Python 紫金星芒多解析度 .ico 生成器（16/32/48/64/256）
# =============================================================================
def _render_starlight_rgba(size: int) -> bytearray:
    buf = bytearray(size * size * 4)
    aa = 2.2 / max(1, size)
    corner_r = 0.42
    half_b = 0.92 - corner_r
    star_edge = 0.76 ** 0.52

    idx = 0
    for y in range(size):
        v = ((y + 0.5) / size) * 2.0 - 1.0
        av = abs(v)
        av_p = av ** 0.52
        for x in range(size):
            u = ((x + 0.5) / size) * 2.0 - 1.0
            au = abs(u)
            qx, qy = au - half_b, av - half_b
            sdf = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - corner_r
            box_a = max(0.0, min(1.0, (-sdf) / aa + 0.5))
            if box_a <= 0.001:
                idx += 4
                continue

            t_diag = (u + v + 2.0) * 0.25
            r = 34.0 * (1.0 - t_diag) + 9.0 * t_diag
            g = 19.0 * (1.0 - t_diag) + 5.0 * t_diag
            b = 74.0 * (1.0 - t_diag) + 20.0 * t_diag

            if sdf > -0.095:
                ring_a = max(0.0, min(1.0, (sdf + 0.095) / 0.032))
                if t_diag < 0.5:
                    k = t_diag * 2.0
                    rr, rg, rb = 123.0 * (1 - k) + 224.0 * k, 104.0 * (1 - k) + 130.0 * k, 238.0 * (1 - k) + 255.0 * k
                else:
                    k = (t_diag - 0.5) * 2.0
                    rr, rg, rb = 224.0 * (1 - k) + 255.0 * k, 130.0 * (1 - k) + 230.0 * k, 255.0 * (1 - k) + 163.0 * k
                r = r * (1 - ring_a) + rr * ring_a
                g = g * (1 - ring_a) + rg * ring_a
                b = b * (1 - ring_a) + rb * ring_a

            dist2 = u * u + v * v
            halo = math.exp(-dist2 * 3.8)
            r += 160.0 * halo * 0.45
            g += 75.0 * halo * 0.35
            b += 225.0 * halo * 0.55

            s_val = (au ** 0.52) + av_p
            s_glow = math.exp(-max(0.0, s_val - star_edge * 0.72) * 5.8)
            r += 224.0 * s_glow * 0.35
            g += 130.0 * s_glow * 0.28
            b += 255.0 * s_glow * 0.38

            star_a = max(0.0, min(1.0, (star_edge - s_val) / (0.045 + 1.4 / size) + 0.5))
            if star_a > 0.0:
                tip_mix = min(1.0, math.sqrt(dist2) / 0.75)
                r = r * (1 - star_a) + 255.0 * star_a
                g = g * (1 - star_a) + (255.0 * (1 - tip_mix * 0.10)) * star_a
                b = b * (1 - star_a) + (250.0 * (1 - tip_mix * 0.32)) * star_a

            buf[idx] = int(max(0, min(255, round(r))))
            buf[idx + 1] = int(max(0, min(255, round(g))))
            buf[idx + 2] = int(max(0, min(255, round(b))))
            buf[idx + 3] = int(max(0, min(255, round(box_a * 255.0))))
            idx += 4
    return buf


def _encode_png_rgba(width: int, height: int, rgba: bytearray) -> bytes:
    def chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def _encode_ico_dib32(size: int, rgba: bytearray) -> bytes:
    xor_data = bytearray(size * size * 4)
    and_stride = ((size + 31) // 32) * 4
    and_data = bytearray(and_stride * size)
    for y in range(size):
        src_y = size - 1 - y
        for x in range(size):
            si = (src_y * size + x) * 4
            di = (y * size + x) * 4
            r, g, b, a = rgba[si], rgba[si + 1], rgba[si + 2], rgba[si + 3]
            xor_data[di], xor_data[di + 1], xor_data[di + 2], xor_data[di + 3] = b, g, r, a
            if a < 128:
                and_data[y * and_stride + (x >> 3)] |= 0x80 >> (x & 7)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(xor_data) + len(and_data), 0, 0, 0, 0)
    return header + bytes(xor_data) + bytes(and_data)


def generate_starlight_ico(ico_path: Path) -> bytes:
    entries = [(sz, _encode_ico_dib32(sz, _render_starlight_rgba(sz))) for sz in (16, 32, 48, 64)]
    entries.append((256, _encode_png_rgba(256, 256, _render_starlight_rgba(256))))
    out = bytearray(struct.pack("<HHH", 0, 1, len(entries)))
    offset = 6 + 16 * len(entries)
    for sz, blob in entries:
        dim = 0 if sz >= 256 else sz
        out.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        offset += len(blob)
    for _, blob in entries:
        out.extend(blob)
    raw = bytes(out)
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    ico_path.write_bytes(raw)
    return raw


def apply_win32_window_icon(window_title: str, ico_path: Path) -> None:
    if platform.system() != "Windows" or not ico_path.is_file():
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = 0
        for _ in range(50):
            hwnd = user32.FindWindowW(None, window_title)
            if hwnd:
                break
            time.sleep(0.1)
        if not hwnd:
            return
        h_big = user32.LoadImageW(None, str(ico_path), 1, 48, 48, 0x0010) or user32.LoadImageW(None, str(ico_path), 1, 0, 0, 0x0050)
        h_small = user32.LoadImageW(None, str(ico_path), 1, 16, 16, 0x0010)
        if h_big:
            user32.SendMessageW(hwnd, 0x0080, 1, h_big)
        if h_small:
            user32.SendMessageW(hwnd, 0x0080, 0, h_small)
    except Exception:
        pass


_set_windows_app_id()
APP_DIR = get_app_base_dir()
RES_DIR = get_bundle_resource_dir()
USER_DATA_DIR = get_user_data_dir()
MASTERS_DIR = USER_DATA_DIR / "masters"
MASTERS_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_PATH = USER_DATA_DIR / "settings.json"
CREATION_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def load_user_settings() -> Dict[str, Any]:
    if SETTINGS_PATH.is_file():
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_user_settings(data: Dict[str, Any]) -> None:
    try:
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def get_output_dir() -> Path:
    cfg = load_user_settings()
    saved = cfg.get("output_dir")
    if saved:
        p = Path(saved)
        try:
            p.mkdir(parents=True, exist_ok=True)
            return p
        except Exception:
            pass
    default_dir = Path.home() / "Videos" / APP_NAME
    default_dir.mkdir(parents=True, exist_ok=True)
    return default_dir


OUTPUT_DIR = get_output_dir()


def ensure_app_icon() -> Path:
    for cand in (RES_DIR / f"{APP_NAME}.ico", APP_DIR / f"{APP_NAME}.ico", USER_DATA_DIR / f"{APP_NAME}.ico"):
        if cand.is_file() and cand.stat().st_size > 200:
            return cand
    target = USER_DATA_DIR / f"{APP_NAME}.ico"
    generate_starlight_ico(target)
    return target


APP_ICON_PATH = ensure_app_icon()
APP_ICON_BYTES = APP_ICON_PATH.read_bytes() if APP_ICON_PATH.is_file() else b""


# =============================================================================
# 2. FFmpeg / FFprobe 偵測（環境變數 → 內附 → PATH → WinGet）
# =============================================================================
def resolve_tool_bin(tool_base: str) -> str:
    local_name = f"{tool_base}.exe" if platform.system() == "Windows" else tool_base

    if tool_base == "ffmpeg":
        for env_key in ("PRISM_FFMPEG_PATH", "FFMPEG_PATH"):
            env_val = os.environ.get(env_key, "").strip()
            if env_val and os.path.isfile(env_val):
                return env_val

    for cand in (
        RES_DIR / "ffmpeg" / local_name,
        RES_DIR / local_name,
        APP_DIR / "ffmpeg" / local_name,
        APP_DIR / local_name,
    ):
        if cand.is_file():
            return str(cand)

    in_path = shutil.which(tool_base)
    if in_path:
        return in_path

    if platform.system() == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            winget_link = Path(local_app) / "Microsoft" / "WinGet" / "Links" / local_name
            if winget_link.is_file():
                return str(winget_link)
            pattern = str(Path(local_app) / "Microsoft" / "WinGet" / "Packages" / "*FFmpeg*" / "*" / "bin" / local_name)
            matches = sorted(glob.glob(pattern), reverse=True)
            if matches:
                return matches[0]

    return tool_base


FFMPEG_BIN = resolve_tool_bin("ffmpeg")
FFPROBE_BIN = resolve_tool_bin("ffprobe")
TRANSCODE_JOBS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()
AUDIO_MASTERS: Dict[str, Dict[str, Any]] = {}
MASTERS_LOCK = threading.Lock()


def detect_ffmpeg_capabilities() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "available": False, "path": FFMPEG_BIN, "version": "",
        "encoders": ["libx264"], "recommended": "libx264", "output_dir": str(OUTPUT_DIR),
        "sample_accurate_master": False,
    }
    if not (os.path.isfile(FFMPEG_BIN) or shutil.which(FFMPEG_BIN)):
        return info
    try:
        p = subprocess.run([FFMPEG_BIN, "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5, creationflags=CREATION_FLAGS)
        if p.returncode == 0:
            info["available"] = True
            info["sample_accurate_master"] = True
            info["version"] = p.stdout.decode("utf-8", errors="ignore").splitlines()[0][:90]
    except Exception:
        return info
    try:
        p2 = subprocess.run([FFMPEG_BIN, "-hide_banner", "-encoders"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6, creationflags=CREATION_FLAGS)
        txt = p2.stdout.decode("utf-8", errors="ignore")
        found = [c for c in ("h264_nvenc", "h264_qsv", "h264_amf", "h264_videotoolbox", "libx264") if re.search(rf"\b{c}\b", txt)]
        if found:
            info["encoders"] = found
            info["recommended"] = found[0]
    except Exception:
        pass
    return info


FFMPEG_INFO = detect_ffmpeg_capabilities()


# =============================================================================
# 3. 樣本級 32-bit Float WAV 母帶解碼器（含 LAME 標頭精準解析與 SHA-256）
# =============================================================================
def parse_mp3_lame_delays(file_path: Path) -> Tuple[Optional[int], Optional[int], str]:
    """
    解析 MP3 首個影格的 Xing/Info + LAME 標頭，提取 encoder delay 與 padding。
    原則：缺少任一欄位絕不猜測，回傳 (None, None, 說明)。
    """
    try:
        with open(file_path, "rb") as fp:
            head = fp.read(262144)  # 讀取前 256 KB 足以涵蓋常見 ID3v2 與首幀
    except Exception:
        return None, None, "無法讀取檔案標頭"

    if len(head) < 16:
        return None, None, "檔案過短"

    pos = 0
    if head[:3] == b"ID3" and len(head) >= 10:
        sz = ((head[6] & 0x7F) << 21) | ((head[7] & 0x7F) << 14) | ((head[8] & 0x7F) << 7) | (head[9] & 0x7F)
        pos = 10 + sz
        if pos >= len(head) - 4:
            try:
                with open(file_path, "rb") as fp:
                    fp.seek(pos)
                    head = fp.read(65536)
                    pos = 0
            except Exception:
                return None, None, "ID3v2 過大無法讀取首幀"

    # 搜尋第一個有效 MPEG Audio Frame Sync (0xFFE0)
    sync_pos = -1
    limit = min(len(head) - 4, pos + 16384)
    for i in range(pos, max(pos, limit)):
        if head[i] == 0xFF and (head[i + 1] & 0xE0) == 0xE0:
            version_id = (head[i + 1] >> 3) & 0x03
            layer_id = (head[i + 1] >> 1) & 0x03
            if version_id != 1 and layer_id == 1:  # Layer III
                sync_pos = i
                break

    if sync_pos < 0:
        return None, None, "非標準 MP3 首幀（不裁切）"

    version_id = (head[sync_pos + 1] >> 3) & 0x03  # 3 = MPEG1, 2 = MPEG2, 0 = MPEG2.5
    channel_mode = (head[sync_pos + 3] >> 6) & 0x03  # 3 = Mono
    if version_id == 3:
        side_info = 17 if channel_mode == 3 else 32
    else:
        side_info = 9 if channel_mode == 3 else 17

    xing_pos = sync_pos + 4 + side_info
    if xing_pos + 12 > len(head):
        return None, None, "無 Xing/Info 標頭（不裁切）"

    tag = head[xing_pos:xing_pos + 4]
    if tag not in (b"Xing", b"Info"):
        return None, None, "無 Xing/Info 標頭（不裁切，依實際解碼樣本數計算）"

    flags = struct.unpack(">I", head[xing_pos + 4:xing_pos + 8])[0]
    cur = xing_pos + 8
    if flags & 0x01:
        cur += 4  # frames
    if flags & 0x02:
        cur += 4  # bytes
    if flags & 0x04:
        cur += 100  # TOC
    if flags & 0x08:
        cur += 4  # quality

    if cur + 24 > len(head):
        return None, None, "Xing 標頭不含 LAME 延伸欄位（不裁切）"

    # LAME / Lavc 延伸標頭（前 9 bytes 為編碼器字串，offset +21..+23 為 12-bit delay + 12-bit padding）
    enc_tag = head[cur:cur + 9]
    if not (enc_tag.startswith(b"LAME") or enc_tag.startswith(b"Lavc") or enc_tag.startswith(b"Lavf")):
        return None, None, "含 Xing 標頭但非 LAME/Lavc 編碼標記（不裁切）"

    b0, b1, b2 = head[cur + 21], head[cur + 22], head[cur + 23]
    enc_delay = (b0 << 4) | (b1 >> 4)
    enc_padding = ((b1 & 0x0F) << 8) | b2
    if enc_delay == 0 and enc_padding == 0:
        return None, None, "LAME delay/padding 皆為 0（不裁切）"

    return enc_delay, enc_padding, f"LAME 標頭精準裁切 (enc_delay={enc_delay}, enc_padding={enc_padding})"


def probe_audio_stream(file_path: Path) -> Tuple[int, int]:
    """透過 ffprobe 或 ffmpeg 取得原始音訊取樣率與聲道數。"""
    sr, ch = 48000, 2
    if os.path.isfile(FFPROBE_BIN) or shutil.which(FFPROBE_BIN):
        try:
            p = subprocess.run(
                [FFPROBE_BIN, "-v", "error", "-select_streams", "a:0",
                 "-show_entries", "stream=sample_rate,channels", "-of", "json", str(file_path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8, creationflags=CREATION_FLAGS,
            )
            if p.returncode == 0:
                d = json.loads(p.stdout.decode("utf-8", errors="ignore"))
                streams = d.get("streams") or []
                if streams:
                    sr = int(streams[0].get("sample_rate") or 48000)
                    ch = int(streams[0].get("channels") or 2)
                    return sr, max(1, min(2, ch))
        except Exception:
            pass
    # 備援：解析 ffmpeg -i 輸出
    try:
        p = subprocess.run([FFMPEG_BIN, "-hide_banner", "-i", str(file_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8, creationflags=CREATION_FLAGS)
        txt = p.stderr.decode("utf-8", errors="ignore")
        m_sr = re.search(r"Audio:.*?(\d{4,6})\s*Hz", txt)
        if m_sr:
            sr = int(m_sr.group(1))
        if re.search(r"Audio:.*?\bmono\b", txt, re.IGNORECASE):
            ch = 1
    except Exception:
        pass
    return sr, max(1, min(2, ch))


def write_ieee_float32_wav(out_wav: Path, pcm_bytes: bytes, sample_rate: int, channels: int) -> Tuple[str, str]:
    """寫出標準 44-byte 表頭 32-bit float IEEE WAV，回傳 (wav_sha256, pcm_sha256)。"""
    bits_per_sample = 32
    block_align = channels * (bits_per_sample // 8)
    byte_rate = sample_rate * block_align
    data_size = len(pcm_bytes)
    riff_size = 36 + data_size

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", riff_size, b"WAVE",
        b"fmt ", 16, 3, channels, sample_rate, byte_rate, block_align, bits_per_sample,
        b"data", data_size,
    )
    pcm_sha = hashlib.sha256(pcm_bytes).hexdigest()
    h_wav = hashlib.sha256()
    h_wav.update(header)
    h_wav.update(pcm_bytes)
    wav_sha = h_wav.hexdigest()

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with open(out_wav, "wb") as fp:
        fp.write(header)
        fp.write(pcm_bytes)
    return wav_sha, pcm_sha


def decode_audio_to_float32_master(src_path: Path, orig_filename: str) -> Dict[str, Any]:
    """
    將上傳的音訊透過 FFmpeg 解碼為單條 32-bit float WAV 母帶。
    若為含完整 LAME 標頭的 MP3，使用 -flags2 +skip_manual 解出原始樣本再精準裁切；
    其餘情況不猜測，依實際解碼樣本數建立母帶。
    """
    sr, ch = probe_audio_stream(src_path)
    is_mp3 = orig_filename.lower().endswith(".mp3")
    enc_delay: Optional[int] = None
    enc_padding: Optional[int] = None
    trim_report = "非 MP3 格式，依實際解碼樣本數建立母帶"

    if is_mp3:
        enc_delay, enc_padding, trim_report = parse_mp3_lame_delays(src_path)

    use_manual_trim = is_mp3 and (enc_delay is not None) and (enc_padding is not None)
    cmd = [FFMPEG_BIN, "-hide_banner", "-v", "error"]
    if use_manual_trim:
        cmd += ["-flags2", "+skip_manual"]
    cmd += ["-i", str(src_path), "-vn", "-ac", str(ch), "-ar", str(sr), "-f", "f32le", "-c:a", "pcm_f32le", "pipe:1"]

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATION_FLAGS)
    if proc.returncode != 0 or not proc.stdout:
        err_msg = proc.stderr.decode("utf-8", errors="ignore").strip() or "FFmpeg 解碼音訊失敗"
        raise RuntimeError(err_msg)

    raw_pcm = proc.stdout
    frame_bytes = ch * 4
    total_frames = len(raw_pcm) // frame_bytes
    raw_pcm = raw_pcm[:total_frames * frame_bytes]

    trim_start = 0
    trim_end = 0
    if use_manual_trim and enc_delay is not None and enc_padding is not None:
        # LAME + MPEG Layer III 解碼器延遲 (529 samples) 標準無縫裁切公式
        trim_start = enc_delay + 529
        trim_end = max(0, enc_padding - 529)
        if trim_start + trim_end < total_frames:
            end_frame = total_frames - trim_end
            raw_pcm = raw_pcm[trim_start * frame_bytes:end_frame * frame_bytes]
            total_frames = len(raw_pcm) // frame_bytes
            trim_report = f"LAME 精準裁切完成（前裁 {trim_start} / 後裁 {trim_end} 樣本）"
        else:
            trim_report = "LAME 裁切值超過音訊總長，已自動略過裁切"

    master_id = uuid.uuid4().hex[:12]
    wav_path = MASTERS_DIR / f"master_{master_id}.wav"
    wav_sha, pcm_sha = write_ieee_float32_wav(wav_path, raw_pcm, sr, ch)
    duration = total_frames / float(sr)

    meta = {
        "master_id": master_id,
        "filename": orig_filename,
        "wav_path": str(wav_path),
        "wav_sha256": wav_sha,
        "pcm_sha256": pcm_sha,
        "sample_rate": sr,
        "channels": ch,
        "total_samples": total_frames,
        "duration": duration,
        "trim_start": trim_start,
        "trim_end": trim_end,
        "trim_report": trim_report,
        "created_at": time.time(),
    }

    with MASTERS_LOCK:
        # 清理過舊的暫存母帶，保留最近 3 份避免佔用磁碟
        if len(AUDIO_MASTERS) >= 3:
            oldest_keys = sorted(AUDIO_MASTERS.keys(), key=lambda k: AUDIO_MASTERS[k].get("created_at", 0))[:-2]
            for old_k in oldest_keys:
                old_p = Path(AUDIO_MASTERS[old_k].get("wav_path", ""))
                try:
                    if old_p.is_file():
                        old_p.unlink()
                except Exception:
                    pass
                AUDIO_MASTERS.pop(old_k, None)
        AUDIO_MASTERS[master_id] = meta

    return meta


def compute_file_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as fp:
        while True:
            chunk = fp.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


# =============================================================================
# 4. 輸出資料夾管理與 FFmpeg 發行級 MP4 轉檔
# =============================================================================
def sanitize_filename(name: str, default_stem: str = "Prism_MV_Output") -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", (name or "").strip()).strip(". ") or default_stem
    return cleaned if cleaned.lower().endswith(".mp4") else cleaned + ".mp4"


def open_folder_in_os(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if platform.system() == "Windows":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        return True
    except Exception:
        return False


def choose_output_folder_dialog(initial_dir: Path) -> Optional[Path]:
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        selected = filedialog.askdirectory(title="選擇 MV 輸出資料夾", initialdir=str(initial_dir))
        root.destroy()
        if selected:
            p = Path(selected)
            p.mkdir(parents=True, exist_ok=True)
            return p
    except Exception:
        pass
    return None


def build_ffmpeg_command(
    inp_video: Path,
    out_mp4: Path,
    encoder: str,
    crf: int,
    fps: int,
    master_wav: Optional[Path] = None,
    master_sr: int = 48000,
) -> List[str]:
    cmd = [FFMPEG_BIN, "-y", "-hide_banner", "-i", str(inp_video)]
    if master_wav is not None and master_wav.is_file():
        cmd += ["-i", str(master_wav), "-map", "0:v:0", "-map", "1:a:0"]

    if encoder == "h264_nvenc":
        cmd += ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
    elif encoder == "h264_qsv":
        cmd += ["-c:v", "h264_qsv", "-global_quality", str(crf)]
    elif encoder == "h264_amf":
        cmd += ["-c:v", "h264_amf", "-quality", "quality", "-qp_i", str(crf), "-qp_p", str(crf)]
    elif encoder == "h264_videotoolbox":
        cmd += ["-c:v", "h264_videotoolbox", "-q:v", str(max(45, 100 - crf * 2))]
    else:
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(crf)]

    # 不加 -frames:v，避免音訊尾端被提前切掉 ~15ms
    cmd += [
        "-r", str(max(24, min(60, fps))),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "320k", "-ar", str(master_sr),
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    return cmd


def run_transcode_worker(
    job_id: str,
    temp_input: Path,
    output_path: Path,
    requested_encoder: str,
    crf: int,
    fps: int,
    expected_duration: float,
    master_wav: Optional[Path] = None,
    expected_master_sha: str = "",
    master_sr: int = 48000,
) -> None:
    def upd(**kw: Any) -> None:
        with JOBS_LOCK:
            if job_id in TRANSCODE_JOBS:
                TRANSCODE_JOBS[job_id].update(kw)

    try:
        # 匯出前強制核對 WAV 母帶 SHA-256，不一致立即停止
        if master_wav is not None:
            if not master_wav.is_file():
                upd(status="error", message="匯出中止：找不到對應的 WAV 母帶檔案")
                return
            if expected_master_sha:
                actual_sha = compute_file_sha256(master_wav)
                if actual_sha != expected_master_sha:
                    upd(status="error", message="匯出中止：WAV 母帶 SHA-256 校驗不符，請重新匯入音訊")
                    return

        if requested_encoder == "auto":
            rec = FFMPEG_INFO.get("recommended", "libx264")
            attempts = [rec, "libx264"] if rec != "libx264" else ["libx264"]
        elif requested_encoder != "libx264":
            attempts = [requested_encoder, "libx264"]
        else:
            attempts = ["libx264"]

        success, used_enc, last_err = False, "libx264", ""
        src_tag = "無損 WAV 母帶直混" if master_wav is not None else "串流音軌"
        for idx, enc in enumerate(attempts):
            used_enc = enc
            upd(status="running", encoder=enc, message=f"FFmpeg ({enc} · {src_tag}) 封裝發行級 MP4 中...")
            proc = subprocess.Popen(
                build_ffmpeg_command(temp_input, output_path, enc, crf, fps, master_wav=master_wav, master_sr=master_sr),
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                universal_newlines=True, encoding="utf-8", errors="replace", creationflags=CREATION_FLAGS,
            )
            tail: List[str] = []
            assert proc.stderr is not None
            for line in proc.stderr:
                s = line.strip()
                if not s:
                    continue
                tail.append(s)
                if len(tail) > 25:
                    tail.pop(0)
                m = re.search(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", s)
                if m and expected_duration > 0.2:
                    t_sec = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    pct = min(99.0, max(1.0, (t_sec / expected_duration) * 100.0))
                    upd(progress=round(pct, 1), message=f"FFmpeg ({enc}) 轉檔中 {pct:.1f}%")
            if proc.wait() == 0 and output_path.is_file() and output_path.stat().st_size > 0:
                success = True
                break
            last_err = "\n".join(tail[-6:])
            if idx + 1 < len(attempts):
                upd(message=f"{enc} 未啟用，自動安全降級至 {attempts[idx + 1]}...")

        if success:
            mb = output_path.stat().st_size / (1024 * 1024)
            upd(
                status="done", progress=100.0, encoder=used_enc,
                output_path=str(output_path), size_mb=round(mb, 2),
                message=f"✅ 完成！({used_enc} · {src_tag} · {mb:.2f} MB) 已存至 {output_path.name}",
            )
        else:
            upd(status="error", message=f"FFmpeg 轉檔失敗：\n{last_err}")
    except Exception as exc:
        upd(status="error", message=f"轉檔例外：{exc}")
    finally:
        try:
            if temp_input.is_file():
                temp_input.unlink()
        except Exception:
            pass


# =============================================================================
# 5. 本機 HTTP 服務器
# =============================================================================
def find_frontend_html() -> Optional[Path]:
    for folder in (APP_DIR, RES_DIR):
        for name in (FRONTEND_FILENAME, "mv_v3_3.html"):
            cand = folder / name
            if cand.is_file():
                return cand
        for cand in sorted(folder.glob("*.html")):
            if cand.is_file():
                return cand
    return None


def load_frontend_html() -> bytes:
    cand = find_frontend_html()
    if cand is not None:
        raw = cand.read_text(encoding="utf-8")
        inject = (
            '<link rel="icon" type="image/svg+xml" href="/favicon.svg" />'
            '<link rel="icon" type="image/x-icon" href="/favicon.ico" />'
            + DESKTOP_FULLBLEED_INJECT
        )
        if "</head>" in raw:
            raw = raw.replace("</head>", inject + "\n</head>", 1)
        return raw.encode("utf-8")
    err_html = f"<html><body style='background:#07060d;color:#FFE6A3;font-family:sans-serif;padding:40px;'><h2>找不到前端檔：{FRONTEND_FILENAME}</h2><p>請將 {FRONTEND_FILENAME} 與本程式放在同一資料夾：{APP_DIR}</p></body></html>"
    return err_html.encode("utf-8")


class StudioRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if self.path == "/api/shutdown-token":
            if not _is_same_origin_request(self):
                _write_json_response(self, 403, {"ok": False, "error": "無效的請求來源。"})
                return
            _write_json_response(self, 200, {"ok": True, "token": SHUTDOWN_TOKEN})
            return
        if parsed.path in ("/", "/index.html"):
            body = load_frontend_html()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path == "/favicon.svg":
            raw = STARLIGHT_FAVICON_SVG.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif parsed.path == "/favicon.ico":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/x-icon")
            self.send_header("Content-Length", str(len(APP_ICON_BYTES)))
            self.end_headers()
            self.wfile.write(APP_ICON_BYTES)
        elif parsed.path == "/api/status":
            FFMPEG_INFO["output_dir"] = str(OUTPUT_DIR)
            self._send_json({"ok": True, "version": APP_VERSION, "ffmpeg": FFMPEG_INFO})
        elif parsed.path == "/api/audio/master":
            qs = urllib.parse.parse_qs(parsed.query)
            mid = (qs.get("id") or [""])[0]
            with MASTERS_LOCK:
                meta = dict(AUDIO_MASTERS.get(mid) or {})
            wav_path = Path(meta.get("wav_path", "")) if meta else Path("")
            if not meta or not wav_path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_size = wav_path.stat().st_size
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(file_size))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with open(wav_path, "rb") as fp:
                while True:
                    chunk = fp.read(1024 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        elif parsed.path == "/api/job":
            qs = urllib.parse.parse_qs(parsed.query)
            jid = (qs.get("id") or [""])[0]
            with JOBS_LOCK:
                job = dict(TRANSCODE_JOBS.get(jid) or {})
            if not job:
                self._send_json({"ok": False, "error": "查無任務"}, 404)
            else:
                self._send_json({"ok": True, "job": job})
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        global OUTPUT_DIR
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/api/shutdown":
            if not _is_same_origin_request(self):  # 沿用 Host＋Origin 雙重檢查
                _write_json_response(self, 403, {"ok": False, "error": "forbidden_origin"})
                return

            token = (self.headers.get("X-Shutdown-Token") or "").strip()
            if (
                not token
                or not token.isascii()
                or not hmac.compare_digest(token.encode("utf-8"), SHUTDOWN_TOKEN.encode("utf-8"))
            ):
                _write_json_response(self, 403, {"ok": False, "error": "invalid_token"})
                return

            already_requested = False
            has_active_jobs = False
            with JOBS_LOCK:
                if SHUTDOWN_REQUESTED.is_set():
                    already_requested = True
                else:
                    active_jobs = [
                        j for j in TRANSCODE_JOBS.values()
                        if j.get("status") in ("uploading", "queued", "running")
                    ]
                    if active_jobs:
                        has_active_jobs = True
                    else:
                        SHUTDOWN_REQUESTED.set()

            if already_requested:
                try:
                    _write_json_response(self, 200, {"ok": True})
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                return

            if has_active_jobs:
                _write_json_response(self, 409, {
                    "ok": False,
                    "error": "export_in_progress",
                    "message": "目前仍有匯出或上傳任務進行中，請稍候再結束工作室。",
                })
                return

            try:
                try:
                    _write_json_response(self, 200, {"ok": True})
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
            finally:
                SHUTDOWN_EVENT.set()
            return

        if parsed.path == "/api/open-output":
            ok = open_folder_in_os(OUTPUT_DIR)
            self._send_json({"ok": ok, "path": str(OUTPUT_DIR)})
            return

        if parsed.path == "/api/select-output":
            chosen = choose_output_folder_dialog(OUTPUT_DIR)
            if chosen is not None:
                OUTPUT_DIR = chosen
                FFMPEG_INFO["output_dir"] = str(OUTPUT_DIR)
                cfg = load_user_settings()
                cfg["output_dir"] = str(OUTPUT_DIR)
                save_user_settings(cfg)
                self._send_json({"ok": True, "changed": True, "path": str(OUTPUT_DIR)})
            else:
                self._send_json({"ok": True, "changed": False, "path": str(OUTPUT_DIR)})
            return

        if parsed.path == "/api/audio/master":
            if not FFMPEG_INFO.get("available"):
                self._send_json({"ok": False, "error": "本機尚未安裝 FFmpeg，無法建立 32-bit float WAV 母帶"}, 400)
                return
            qs = urllib.parse.parse_qs(parsed.query)
            orig_name = (qs.get("filename") or ["audio.mp3"])[0]
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                self._send_json({"ok": False, "error": "未收到音訊資料"}, 400)
                return

            ext = Path(orig_name).suffix or ".bin"
            tmp_src = MASTERS_DIR / f".tmp_src_{uuid.uuid4().hex[:10]}{ext}"
            try:
                remain = length
                with open(tmp_src, "wb") as fp:
                    while remain > 0:
                        chunk = self.rfile.read(min(1024 * 1024, remain))
                        if not chunk:
                            break
                        fp.write(chunk)
                        remain -= len(chunk)
                meta = decode_audio_to_float32_master(tmp_src, orig_name)
                self._send_json({
                    "ok": True,
                    "master_id": meta["master_id"],
                    "wav_sha256": meta["wav_sha256"],
                    "pcm_sha256": meta["pcm_sha256"],
                    "sample_rate": meta["sample_rate"],
                    "channels": meta["channels"],
                    "total_samples": meta["total_samples"],
                    "duration": meta["duration"],
                    "trim_report": meta["trim_report"],
                    "wav_url": f"/api/audio/master?id={meta['master_id']}",
                })
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)
            finally:
                try:
                    if tmp_src.is_file():
                        tmp_src.unlink()
                except Exception:
                    pass
            return

        if parsed.path == "/api/transcode":
            if not FFMPEG_INFO.get("available"):
                self._send_json({"ok": False, "error": "本機尚未安裝 FFmpeg"}, 400)
                return
            qs = urllib.parse.parse_qs(parsed.query)
            filename = sanitize_filename((qs.get("filename") or ["Prism_MV_Output.mp4"])[0])
            encoder = (qs.get("encoder") or ["auto"])[0]
            crf = int(max(10, min(32, int((qs.get("crf") or ["16"])[0]))))
            fps = int(max(24, min(60, int((qs.get("fps") or ["60"])[0]))))
            duration = max(0.5, float((qs.get("duration") or ["10"])[0]))
            master_id = (qs.get("master_id") or [""])[0]
            master_sha = (qs.get("master_sha256") or [""])[0]

            master_wav: Optional[Path] = None
            master_sr = 48000
            if master_id:
                with MASTERS_LOCK:
                    m_info = AUDIO_MASTERS.get(master_id)
                if not m_info:
                    self._send_json({"ok": False, "error": "找不到對應的 WAV 母帶，請重新匯入音訊"}, 400)
                    return
                master_wav = Path(m_info["wav_path"])
                master_sr = int(m_info.get("sample_rate") or 48000)

            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                self._send_json({"ok": False, "error": "未收到影片串流資料"}, 400)
                return

            job_id = uuid.uuid4().hex[:10]
            temp_in = OUTPUT_DIR / f".tmp_{job_id}.webm"
            out_path = OUTPUT_DIR / filename
            if out_path.exists():
                stem = out_path.stem
                out_path = OUTPUT_DIR / f"{stem}_{time.strftime('%H%M%S')}.mp4"

            # 開始讀取上傳前，先於 JOBS_LOCK 內檢查關閉狀態並預先登記 uploading
            shutting_down = False
            with JOBS_LOCK:
                if SHUTDOWN_REQUESTED.is_set() or SHUTDOWN_EVENT.is_set():
                    shutting_down = True
                else:
                    TRANSCODE_JOBS[job_id] = {
                        "id": job_id,
                        "status": "uploading",
                        "progress": 0.0,
                        "encoder": encoder,
                        "output_path": str(out_path),
                        "message": "正在接收上傳的錄製影片...",
                    }
            if shutting_down:
                self._send_json({"ok": False, "error": "server_shutting_down"}, 409)
                return

            remain = length
            try:
                with open(temp_in, "wb") as fp:
                    while remain > 0:
                        chunk = self.rfile.read(min(1024 * 1024, remain))
                        if not chunk:
                            raise IOError("upload_interrupted")
                        fp.write(chunk)
                        remain -= len(chunk)
            except Exception as exc:
                cleanup_ok = True
                cleanup_error = ""
                try:
                    temp_in.unlink()
                except FileNotFoundError:
                    cleanup_ok = True
                except Exception as cleanup_exc:
                    cleanup_ok = False
                    cleanup_error = str(cleanup_exc) or cleanup_exc.__class__.__name__

                if cleanup_ok:
                    err_msg = "上傳中斷，已清除暫存檔"
                else:
                    err_msg = f"上傳中斷，暫存檔未能刪除：{cleanup_error}"

                with JOBS_LOCK:
                    if job_id in TRANSCODE_JOBS:
                        TRANSCODE_JOBS[job_id]["status"] = "error"
                        TRANSCODE_JOBS[job_id]["error"] = str(exc)
                        TRANSCODE_JOBS[job_id]["message"] = err_msg
                        TRANSCODE_JOBS[job_id]["cleanup_ok"] = cleanup_ok
                        if not cleanup_ok:
                            TRANSCODE_JOBS[job_id]["cleanup_error"] = cleanup_error

                resp_payload: Dict[str, Any] = {
                    "ok": False,
                    "error": "upload_interrupted",
                    "message": err_msg,
                    "cleanup_ok": cleanup_ok,
                }
                if not cleanup_ok:
                    resp_payload["cleanup_error"] = cleanup_error

                try:
                    self._send_json(resp_payload, 400)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                return

            with JOBS_LOCK:
                TRANSCODE_JOBS[job_id].update({
                    "status": "queued",
                    "progress": 0.0,
                    "message": "已排入 FFmpeg 轉檔佇列...",
                })
            threading.Thread(
                target=run_transcode_worker,
                args=(job_id, temp_in, out_path, encoder, crf, fps, duration, master_wav, master_sha, master_sr),
                daemon=True,
            ).start()
            self._send_json({"ok": True, "job_id": job_id, "output_path": str(out_path)})
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


SHUTDOWN_EVENT = threading.Event()
SHUTDOWN_REQUESTED = threading.Event()
SHUTDOWN_TOKEN = secrets.token_urlsafe(32)


def _has_active_transcode_jobs() -> bool:
    """沿用既有 TRANSCODE_JOBS / JOBS_LOCK 判斷是否仍有匯出任務進行中。"""
    with JOBS_LOCK:
        return any(
            isinstance(job, dict)
            and job.get("status") not in ("done", "completed", "error", "failed", "cancelled")
            for job in TRANSCODE_JOBS.values()
        )


def _is_same_origin_request(handler) -> bool:
    """驗證 Host 與 Origin 是否為本機工作室位址。"""
    expected_host = f"127.0.0.1:{handler.server.server_port}"
    expected_origin = f"http://{expected_host}"

    host = (handler.headers.get("Host") or "").strip()
    if host != expected_host:
        return False

    origin = (handler.headers.get("Origin") or "").strip()
    if origin and origin != expected_origin:
        return False

    return True


def _write_json_response(handler, status: int, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


def _wait_until_shutdown() -> None:
    """不依賴 sys.stdin，等待前端 /api/shutdown 或 Ctrl+C 訊號。"""
    try:
        while not SHUTDOWN_EVENT.wait(timeout=0.5):
            pass
    except KeyboardInterrupt:
        pass


def launch_desktop_window(url: str) -> None:
    try:
        import webview  # type: ignore

        def _apply_icon_bg() -> None:
            apply_win32_window_icon(WINDOW_TITLE, APP_ICON_PATH)

        threading.Thread(target=_apply_icon_bg, daemon=True).start()
        window = webview.create_window(
            WINDOW_TITLE,
            url,
            width=1600,
            height=960,
            min_size=(1120, 680),
            maximized=True,
            resizable=True,
            background_color="#07060d",
        )

        window_closed = threading.Event()

        def _watch_shutdown() -> None:
            while not window_closed.is_set():
                if SHUTDOWN_EVENT.wait(timeout=0.25):
                    try:
                        window.destroy()
                    except Exception:
                        pass
                    return

        threading.Thread(target=_watch_shutdown, daemon=True).start()
        try:
            webview.start()
            # 僅在原生視窗正常關閉時通知結束服務
            SHUTDOWN_EVENT.set()
        finally:
            # 啟動失敗或正常結束時，皆只停止監聽執行緒，不誤觸 SHUTDOWN_EVENT
            window_closed.set()
        return
    except Exception:
        pass

    for exe in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge") or "",
        shutil.which("google-chrome") or "",
    ):
        if exe and os.path.isfile(exe):
            subprocess.Popen([exe, f"--app={url}", "--start-maximized"])
            _wait_until_shutdown()
            return

    webbrowser.open(url)
    _wait_until_shutdown()


def main() -> None:
    global SHUTDOWN_TOKEN
    SHUTDOWN_REQUESTED.clear()
    SHUTDOWN_EVENT.clear()
    SHUTDOWN_TOKEN = secrets.token_urlsafe(32)
    port = find_free_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), StudioRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    try:
        launch_desktop_window(url)
    finally:
        SHUTDOWN_EVENT.set()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
