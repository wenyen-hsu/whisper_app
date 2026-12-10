# whisper_app 用法

本地語音轉文字。音訊和模型都留在這台機器上。

## 在 M4 mini（Apple Silicon）安裝

需要已安裝的 Xcode Command Line Tools 和 Homebrew。在專案根目錄執行：

```sh
./scripts/setup-m4.sh
```

腳本會：

- 用 Homebrew 安裝 `cmake`、`ffmpeg`、`python@3.10`、`node`
- 下載並以 Metal 編譯 `whisper.cpp`，產出 `whisper.cpp/build/bin/whisper-cli`
- 下載 medium 模型到 `~/.local/share/whispercpp/ggml-medium.bin`（約 1.5 GB）
- 建立 `.venv` 並安裝 Python 依賴
- 在 `frontend/` 執行 `npm ci`

repo 裡的 `models/ggml-medium.bin` 是 Git LFS 指標，不是模型本體。不要把那個小檔案拿去跑。

## 啟動

```sh
./scripts/run-m4.sh
```

另開一個終端機：

```sh
cd frontend && npm start
```

- API：<http://127.0.0.1:8001>
- 網頁：<http://127.0.0.1:3000>
- 上傳 WAV、MP3、M4A、MP4，或用頁面上的錄音。結果有純文字和 SRT。
- 單檔上限 500 MB。

`SwiftUIApp/WhisperSwiftApp.swift` 仍要自己把 `whisper-cli` 改成上面那個絕對路徑，網頁流程不用改。

## 轉錄語言

網頁沒有指定語言時，CLI 使用 `--language auto`，在本機判斷語言，字幕和純文字維持原語言。有指定語言代碼時就用那個代碼，不會翻成英文，也不會把音訊送到雲端。
