# Regnum Chat Translator

[Español](../README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [Português](README.pt.md) · **繁體中文**

把 Champions of Regnum 的聊天框從畫面上截下來、跑 OCR、翻譯成你選的語言，顯示在
一個置頂小視窗。也可以把你要說的話翻好並複製到剪貼簿。

**純讀畫面**：不碰遊戲記憶體、不改封包、不動遊戲檔案。

![翻譯器與遊戲並排](app-window.png)

設定時要在遊戲畫面上框兩個矩形：綠色是聊天文字、黃色是頁籤列。

![框選聊天區與頁籤列](area-selection.png)

---

### 平台支援

| | 擷取後端 | 狀態 |
|---|---|---|
| Linux / XWayland（GNOME、KDE Wayland） | `x11window` | 已實機驗證 |
| Linux / X11 | `mss` 或 `x11window` | 可用 |
| Windows | `mss` | **未在實機驗證** |
| Linux / 純 Wayland 原生視窗 | 無 | 不支援 |

Wayland 下 `mss` 只會拿到全黑畫面、GNOME 的截圖 D-Bus 回 `AccessDenied`，
所以改成直接讀遊戲的 XWayland 視窗。

閒置時約佔一個核心的 1%，聊天靜止一陣子後降到 0.3%。OCR 只在畫面真的
變動時才跑。

---

### 這是什麼

把 Champions of Regnum 的聊天框從畫面上截下來、跑 OCR、翻譯成你選的語言，顯示在
一個置頂小視窗。「手動輸入」分頁可以把你要說的話翻成別的語言並複製到剪貼簿。

**純讀畫面**：不碰遊戲記憶體、不改封包、不動遊戲檔案。

發話者名字、方括號裡的物品連結、遊戲專有名詞（Alsius / Syrtis / Ignis、各要塞與
城堡）都不翻譯——物品名翻成中文，拿去市場喊價沒人對得上。

### 需求

- Python 3.10 以上
- Tesseract OCR 與你要的語言包
- Linux（X11 或 XWayland）或 Windows

```bash
# Debian / Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa
```

### 安裝

```bash
git clone https://github.com/fatazity/regnum-translator.git
cd regnum-translator
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
```

Windows 用 `py -m venv venv`，然後
`venv\Scripts\python -m pip install -r requirements.txt`。

### 使用

遊戲開著，然後：

```bash
./run.sh            # Linux / macOS
run.bat             # Windows
```

第一次要框兩個範圍，按「重新框選」：

1. **綠色 — 聊天文字區**。不要含上面的頁籤列，也不要含下面的輸入列。
   **先按聊天鍵（T）叫出輸入列**再框，否則你看不到它在哪，之後打字會邊打邊被翻譯。
2. **黃色 — 頁籤列那一條**，上下邊框都要含到。底部那條邊是判斷哪個頁籤被選中的依據。

框完狀態列會報相關係數，0.85 以上就穩。

### 設定

改了就自動存進 `config.json`，不用按儲存。

| 區塊 | 內容 |
|---|---|
| 翻譯後端 | 鏈的順序、API 金鑰、每個後端一顆測試鈕 |
| 行為 | 輪詢間隔、來源語言、哪些東西不翻 |
| OCR | 用哪個 Tesseract 語言包（只列已安裝的） |
| 專有名詞表 | 永遠不翻譯的詞 |

### 翻譯後端

由前往後試，沒設定的自動跳過。每個都有**測試**鈕，送一句話過去當場看結果，
不用相信這張表。

| 後端 | 金鑰 | 配額 |
|---|---|---|
| `google_free` | 不用 | 未公開，依 IP 限流（429） |
| `deepl` | 要 | 免費方案有每月字元上限 |
| `google_cloud` | 要 | 每月前 50 萬字元免費 |
| `libretranslate` | 看你的實例 | 自架自訂 |
| `mymemory` | 不用 | 5000 字元/日，填 email 為 50000 |

### 限制

- 譯文**無法自動送回遊戲**，遊戲沒有外部 API。自己要說的話翻完會進剪貼簿，手動貼。
- OCR 不是 100%，字小或背景亮的時候更明顯。
- 把其他遊戲視窗拖到聊天框上面時會自動暫停讀取，移開就恢復。

### 疑難排解

- **「看不到聊天面板」** — 有東西蓋住了，移開就自動恢復。畫面上明明沒東西擋著
  卻一直出現，才是校正歪了，重新框選。
- **讀出亂碼** — 綠框含到了頁籤列或輸入列。先按聊天鍵（T）叫出輸入列再重框。
- **「Google 冷卻中」** — 免費端點依 IP 限流。程式會自動換下一個後端並重試；
  如果一直這樣，就去設定頁填一個有正式條款的 API 金鑰。
- **重音字讀錯** — 裝該語言的 Tesseract 語言包，在 OCR 區選起來
  （用 `spa+eng` 而不是 `eng`）。

設計取捨與背後的實測數據：[CLAUDE.md](../CLAUDE.md)。

---

## 致謝

想法來自 OverWulf 社群：**Qanar** 做了第一版翻譯器（2024），**Ben** 加上 OCR（2025）。
本專案是獨立實作。
