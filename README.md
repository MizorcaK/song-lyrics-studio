# Song Lyrics Studio

面向日文 / 英文歌曲（尤其是大混响、Shoegaze、Dream Pop、独立民谣及无官方歌词曲目）的端到端扒词、本地 GPU 人声分离、多轨慢放声学精校与双语交付 Antigravity 插件。

## 核心特性

- **音源解析与官方歌词核查**：支持网易云音乐 URL/ID 解析、元信息查询与按需下载，并保留联网核查流程（防止误信搜索摘要将冷门曲目标为「纯音乐」）。
- **本地 GPU 人声分离 + RMS 活跃段扫描**：基于 Demucs（`htdemucs`）分离人声轨并按 1 秒 RMS 能量切出 `slices_p1/` 初听片段；支持离线 `.safetensors` 权重，也支持通过 HuggingFace Hub 自动拉取缓存。
- **多轨慢放声学精校**：针对模糊/气声/大混响/存疑片段生成四类慢放切片（强制单段 `atempo >= 0.50`）：
  - `Track A`（`0.60x`）：突出元音轮廓与拍数
  - `Track B`（`0.55x`）：高频提升，抠气声辅音与句尾
  - `Track C`（`0.52x`）：窄带 Lo-Fi 中频辅音补偿
  - `orig`（`0.55x`）：原混音慢放，排查分离伪影
- **Shoegaze / Lo-Fi 发音校准参考**：沉淀气声弱化、促音/长音压缩、英文元音化、对称句式与重复段交叉印证规律。
- **产物校验与统一排版**：自动校验 `_lyrics.txt` 与 `_refined.lrc` 的 UTF-8 有效性及时间戳单调性；聊天交付严格采用双语同行引用块排版。
- **交叉复核模式**：支持输入第三方听写稿或质疑某句时间戳，直接复用本地人声轨进行无偏对比复核。

## 目录结构

```text
song-lyrics-studio/
├── plugin.json
├── README.md
├── LICENSE
├── requirements.txt
├── assets/
│   └── logo.svg
├── rules/
│   └── AGENTS.md
└── skills/
    └── song-lyrics-transcription/
        ├── SKILL.md
        ├── references/
        │   └── shoegaze-phonetics.md
        └── scripts/
            └── audio_prep.py
```

## 安装到 Antigravity

### macOS / Linux

```bash
git clone https://github.com/MizorcaK/song-lyrics-studio.git ~/.gemini/config/plugins/song-lyrics-studio
```

### Windows (PowerShell)

```powershell
git clone https://github.com/MizorcaK/song-lyrics-studio.git "$env:USERPROFILE\.gemini\config\plugins\song-lyrics-studio"
```

安装后可在 Antigravity 的 **Plugins / Customizations** 页面中看到并启停 **Song Lyrics Studio**。

## Python / GPU 环境配置

推荐在你的工作区或独立目录创建虚拟环境：

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

# 如需 NVIDIA GPU 加速，先安装对应 CUDA 版本的 PyTorch，例如：
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu121

pip install -r requirements.txt
```

- **FFmpeg**：脚本优先使用 `PATH` 中的 `ffmpeg`，未安装时自动回退到 `imageio-ffmpeg` 内置二进制，无需手动配置全局环境变量。
- **可选环境变量**：
  - `SONG_LYRICS_PYTHON`：指定运行 `audio_prep.py` 的 Python 解释器路径。
  - `SONG_LYRICS_CHECKPOINT`：指定本地离线 Demucs `.safetensors` 权重路径；未设置时脚本会尝试自动下载并缓存 HuggingFace Hub 的 `htdemucs` 模型。

## `audio_prep.py` 命令行用法

```bash
# 1. 解析网易云歌曲信息与歌词状态（可选下载 MP3）
python skills/song-lyrics-transcription/scripts/audio_prep.py resolve \
  --url "https://music.163.com/song?id=4003399" \
  --download-dir ./music

# 2. 分离人声、执行 1s RMS 扫描并生成 Pass-1 初听切片
python skills/song-lyrics-transcription/scripts/audio_prep.py separate \
  --input "./music/Artist - Title.mp3" \
  --out-dir "./lyrics_output/Artist - Title"

# 3. 针对模糊/存疑区间切出多轨慢放精校切片（atempo >= 0.50）
python skills/song-lyrics-transcription/scripts/audio_prep.py slice-slow \
  --vocals "./lyrics_output/Artist - Title/Artist - Title_vocals.wav" \
  --orig "./music/Artist - Title.mp3" \
  --start 40 --end 56 --name P2_A1 \
  --out-dir "./lyrics_output/Artist - Title/slices_p2" \
  --tracks A,B,C,orig

# 4. 校验输出的 UTF-8 歌词文本与单调递增 LRC 时间轴
python skills/song-lyrics-transcription/scripts/audio_prep.py validate \
  --txt "./lyrics_output/Artist - Title/Artist - Title_lyrics.txt" \
  --lrc "./lyrics_output/Artist - Title/Artist - Title_refined.lrc"
```

## 产物与聊天展示规范

- **`<Artist - Title>_lyrics.txt`**：UTF-8 无 BOM；日文歌含 `【日文歌词】`、`【假名注音】`、`【中文翻译】`，英文歌输出纯净原文（无法辨认的洗白段落以 `※` 诚实标注）。
- **`<Artist - Title>_refined.lrc`**：包含 `[ti:]`、`[ar:]`、`[al:]` 标签及严格单调递增的 `[mm:ss.xx]` 时间戳。
- **聊天双语排版**：统一使用 Markdown 引用块（`>`），每句原文与中文翻译同行显示（空格分隔），不含时间戳或间奏插注：

> One, two, three, if I come 一、二、三，如果我到来
>
> Close your eyes and wait for the something that may be 闭上双眼，等待那或许会发生的一切

## License

MIT License — see [LICENSE](./LICENSE).
