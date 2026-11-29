# 第三方程式與授權聲明 (Third-Party Notices)

《星芒稜鏡》MV 編輯工作站（PrismMVStudio）本體原始碼採用 **MIT License** 授權（詳見 [`LICENSE`](./LICENSE)）。
本專案的 Windows 打包發行版（Release ZIP）隨附或相依於下列第三方開源軟體與組件，其各自之版權與授權條款歸原著作權人所有。

## 1. FFmpeg（Windows 打包版內附執行檔）

* **包含檔案**：`ffmpeg.exe`、`ffprobe.exe`（位於打包目錄內之 `_internal/ffmpeg/`）

* **組建來源**：gyan.dev 的 FFmpeg 9.0.2 essentials 組建（GPL 版），固定版本：https://github.com/GyanD/codexffmpeg/releases/tag/9.0.2 （`ffmpeg-9.0.2-essentials_build.zip`，SHA-256 `60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba`，GitHub Actions 打包時自動核對）

* **授權條款**：本專案隨附之 FFmpeg 執行檔套件整體依 GPLv3 授權條款散布；其中 `libass` 本身為 ISC 授權，整包歸屬 GPL 係因編譯時啟用了 `libx264`、`libx265` 等 GPL 授權元件。

* **授權全文**：隨 Windows 打包版一併附上之 `FFMPEG_LICENSE.txt`（以及 `_internal/ffmpeg/LICENSE.txt`）

* **原始碼取得**：

  * FFmpeg 官方網站與原始碼：https://ffmpeg.org/download.html

  * FFmpeg 官方 Git 倉庫：https://git.ffmpeg.org/ffmpeg.git

  * 本次二進位對應之確切原始碼提交與組建設定：見打包版附帶之 `FFMPEG_BUILD_README.txt`（gyan.dev 組建內附 README）；FFmpeg 9.0.2 原始碼：https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz

* **使用方式說明**：本程式透過獨立子行程（subprocess）呼叫外部 `ffmpeg.exe` 執行影片轉檔與封裝，未對 FFmpeg 原始碼進行修改，亦未靜態連結其函式庫。

## 2. Python 桌面視窗與打包相關套件（Windows 打包版內附執行時期）

### pywebview

* **用途**：提供 Windows 原生 Edge WebView2 獨立視窗容器

* **授權條款**：BSD 3-Clause License

* **專案網址**：https://github.com/r0x0r/pywebview

### pythonnet / clr-loader（Windows 平台由 pywebview 相依引入）

* **用途**：於 Windows 環境橋接 .NET 與 WebView2 元件

* **授權條款**：MIT License

* **專案網址**：https://github.com/pythonnet/pythonnet

### PyInstaller Bootloader

* **用途**：將 Python 應用程式打包為 Windows 獨立執行檔（`--onedir`）

* **授權條款**：GNU General Public License v2.0 with PyInstaller Bootloader Exception（允許用於任意授權之打包應用程式）

* **專案網址**：https://github.com/pyinstaller/pyinstaller

## 3. 前端樣式與字型資源（連線載入）

* **Tailwind CSS**（透過 CDN 載入）：MIT License — https://tailwindcss.com/

* **Google Fonts**（`Cinzel`、`Montserrat`、`Noto Sans TC`、`Noto Serif TC`、`Orbitron`）：SIL Open Font License 1.1 (OFL-1.1) — https://fonts.google.com/