# 《星芒稜鏡》MV 編輯工作站 (PrismMVStudio)

一款開箱即用的 1080p 60fps 音樂視覺化 MV 桌面工作站，搭載 **32-bit Float WAV 樣本級母帶引擎** 與 **AudioWorklet 單一時鐘**，整合音頻光譜、流光四芒星、星塵粒子、SRT/LRC 歌詞字幕、背景影片自動追幀與本機 FFmpeg 硬體加速 MP4 匯出。

> **English Summary**
>
> **PrismMVStudio** is a standalone desktop Music Video (MV) editor powered by an HTML5 1080p/60fps real-time canvas engine, a **sample-accurate 32-bit float WAV master + AudioWorklet single-clock audio pipeline**, and a Python local server + FFmpeg backend. It supports custom image/video backgrounds with automatic frame-chasing sync, stackable audio visualizers, a synchronized concave four-point starlight core, particle systems, SRT/LRC subtitles, direct on-stage interactive hitboxes, and SHA-256-verified hardware-accelerated MP4 export.

---

## 它能做到什麼（功能與限制）

### 1. 聲音、樣本級單一時鐘與時間軸

* **做得到**：
  * **FFmpeg 32-bit Float WAV 母帶解碼**：匯入 MP3 / WAV / OGG / M4A 後，由本機 FFmpeg 解碼為單條標準 IEEE 32-bit Float WAV 母帶，並自動計算檔案與 PCM 的 SHA-256 雜湊值。
  * **MP3 LAME 標頭精準裁切**：自動解析 Xing/Info 內的 LAME `delay` 與 `padding` 欄位，以 `-flags2 +skip_manual` 解出原始樣本並精準裁切編解碼空白；缺少標頭時絕不猜測，直接以實際解碼樣本數計算真實時長（根治無 Xing 標頭 VBR MP3 估時漂移）。
  * **零重取樣 AudioWorklet 單一時鐘**：前端自行解析 WAV 表頭（繞過會強制重取樣的 `decodeAudioData`），以與母帶完全相同的取樣率啟動 `AudioContext` 與 `AudioWorklet`，1.0x 原速下採整數樣本索引逐格輸出；時間軸、歌詞字幕、片頭與背景影片全部只讀 `getOutputTimestamp()` 扣除輸出延遲後的單一音訊時鐘。
  * **PCM 波形與時間軸**：直接從無損母帶繪製波形與字幕軌道，支援 1.0x–8.0x 縮放、點擊／拖曳跳轉、0.5x–1.5x 預覽倍速與音量調整。
* **限制**：
  * 目前為單軌音訊驅動，不支援多軌混音或音段剪接拼接。
  * 若以純瀏覽器離線開啟（未透過桌面啟動器連線 FFmpeg），將自動降級為瀏覽器原生 `<audio>` 播放模式。

### 2. 視覺特效與粒子

* **做得到**：內建 7 套星界配色主題、5 種可複選疊加的音頻視覺化方案（極座標星環、流光雙波絲帶、脈動低音光環、地平線星鏡音柱、中心對稱雙翼光譜）、6 種星塵粒子系統，以及支援重拍呼吸縮放與高光閃爍。
* **星芒與雙翼連動**：預設點亮凹弧流光四芒星，星芒與圓環同步縮放；開啟圓環時雙翼音軌緊貼圓環外緣，關閉星芒與圓環時雙翼自動於中央無縫接合。
* **限制**：所有視覺特效皆為 1920×1080 即時渲染，低階內顯開啟高密度粒子＋全部特效時，預覽或錄製幀率可能下降。

### 3. 背景素材、自動追幀與舞台互動

* **做得到**：
  * 支援靜態圖片（PNG / JPG / WebP）或循環影片（MP4 / WebM）作為背景，提供滿版裁切（Cover）／完整置中（Contain）、亮度與暗角壓深調整。
  * **背景影片自動追幀**：每幀自動對齊音訊主時鐘，偏差大於 `0.12s` 時直接硬跳對齊，小偏差以 `0.95x–1.05x` 平滑追回；暫停拖曳時間軸時亦會同步對齊影格。
  * **獨立隱藏式互動方塊**：舞台上各元素皆有獨立感應框，點擊對應區塊即可平滑拖曳定位並自動切換右側設定頁籤，點到空白處不誤觸；支援一鍵顯示／隱藏互動方塊與安全參考線（錄製匯出時自動隱藏）。
* **限制**：背景影片為單段循環播放，不支援多分鏡時間軸剪輯。

### 4. 字幕與片頭標題

* **做得到**：支援匯入 `.srt` 與 `.lrc` 歌詞檔，或於時間軸當下位置直接新增、編修與刪除字幕；內建 8 種中英字型、主字／描邊／光暈全自訂色彩與 4 種進場動畫。另提供可自由拖曳定位與設定顯示秒數的歌名主／副標題。
* **限制**：不支援逐字卡拉 OK 掃描特效或複雜 ASS 進階標籤；部分線上字型（Google Fonts）在完全斷網環境會退回系統預設字型。

### 5. 匯出與本機轉檔

* **做得到**：
  * **匯出前 SHA-256 校驗＋直混無損母帶**：桌面版匯出時先核對本機 WAV 母帶的 SHA-256 雜湊值，確認一致後直接以 `-map 0:v:0 -map 1:a:0` 將無損母帶混入 MP4（不加 `-frames:v`，杜絕音訊結尾被切掉約 15ms），避免二次有損壓縮。
  * **硬體加速與自動降級**：自動偵測本機 FFmpeg 與 GPU 編碼器（`h264_nvenc` / `h264_qsv` / `h264_amf` / `h264_videotoolbox`），不可用時自動降級至 `libx264`；支援 60fps / 30fps 與 CRF 畫質選擇，封裝為發行級 MP4（`yuv420p` + AAC 320k + `faststart`）。
  * 純瀏覽器離線開啟時會自動切換為直接下載 1080p WebM。
* **限制**：畫面採即時錄製串流再交由 FFmpeg 封裝，錄製耗時與歌曲長度相近，錄製期間請保持視窗開啟且勿最小化。

### 6. 安全與檔案習慣

* **做得到**：
  * **三層路徑分離**：內附唯讀資源置於程式封包目錄（`sys._MEIPASS`）；使用者設定與暫存母帶寫入 `%APPDATA%\PrismMVStudio\`，絕不寫入執行檔旁。
  * **不覆蓋既有檔案**：預設輸出至使用者「影片\PrismMVStudio」（可於介面隨時更改並記住選擇），若遇到同名 MP4 會自動附加時間戳記，不覆蓋舊檔。
  * **FFmpeg 自動搜尋順序**：環境變數（`PRISM_FFMPEG_PATH` / `FFMPEG_PATH`）→ 內附 `ffmpeg/` → 系統 `PATH` → Windows WinGet 安裝路徑。

---

## 安裝與使用

### 方式一：Windows 打包版（推薦，內附 FFmpeg）

1. 前往本倉庫的 [Releases](../../releases) 頁面，下載最新版本的 `PrismMVStudio-v*-win64.zip`。
2. 將壓縮檔完整解壓縮至任意資料夾（請勿直接在壓縮檔內執行）。
3. 雙擊資料夾內的 **`PrismMVStudio.exe`** 即可開啟原生最大化桌面視窗，免安裝 Python 與 FFmpeg。

### 方式二：從原始碼執行

* **環境需求**：Python 3.12 以上。
* **選配依賴**：安裝 `pywebview` 可啟用原生 Edge WebView2 獨立視窗；未安裝時會自動以系統 Edge / Chrome 獨立 App 模式或預設瀏覽器開啟。

```powershell
# 選配：安裝原生桌面視窗套件
python -m pip install pywebview

# 啟動工作站
python prism_mv_launcher.py
```

*(若要啟用 32-bit Float WAV 母帶與本機 MP4 轉檔，請確認系統 PATH / WinGet 已安裝 FFmpeg，或將 `ffmpeg.exe`、`ffprobe.exe` 放進專案目錄下的 `ffmpeg/` 資料夾。)*

### 方式三：自行打包 Windows 獨立版

本專案採用 PyInstaller `--onedir` 統一打包流程：

```powershell
# 安裝打包與視窗依賴
python -m pip install --upgrade pip pyinstaller pywebview

# 若需內附 FFmpeg，請先將 ffmpeg.exe、ffprobe.exe 與 LICENSE.txt 放入 ./ffmpeg/ 資料夾
# 執行統一打包腳本
python build_exe.py
```

打包完成後，成品會輸出至 `dist/PrismMVStudio/`。

---

## 快捷鍵

| 快捷鍵 | 功能說明 |
| :--- | :--- |
| `Space` | 播放 / 暫停音訊與預覽 |
| `←`（左方向鍵） | 快退 5 秒 |
| `→`（右方向鍵） | 快進 5 秒 |

*(焦點位於文字輸入框時會自動停用快捷鍵，避免影響歌詞或標題輸入。)*

---

## 授權

* 本專案原始碼採用 **MIT License** 授權，詳見 [`LICENSE`](./LICENSE)。
* Windows 打包版內附之第三方程式（FFmpeg）採用 GPL 授權，版本來源與授權條款詳見 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)。