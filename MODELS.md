# AI 模型清单、下载安装与开源商用许可证指南 (MODELS.md)

`CineVlog-Agent` 采用**代码与模型权重解耦**的架构：仓库本身仅包含 **MIT 开源许可证** 的工程代码与纯 NumPy 程序化音乐合成器，不直接打包数 GB 的第三方模型权重文件。

你可以根据自己的需求（**是否人工写备注**、**是否追求纯本地离线**、**是否有独立显卡**）按需下载对应模型。运行以下命令可一键自检本机已就绪的模型环境：

```bash
cinevlog models
```

> **快速配置提示**：仓库根目录已提供开箱即用的 **[`.env.example`](./.env.example)** 配置文件模板（覆盖本地 `Ollama` / `BaoCut` / `FunASR` 与云端 `智谱 GLM-4.6V-Flash` / `阿里云百炼 Qwen-VL` / `硅基流动 CosyVoice2 & SenseVoice` / `OpenAI` 的完整 URL、模型名与 Key 填写格式）。直接复制为 `.env`（`cp .env.example .env`）并取消对应方案的注释即可自动生效！

---

## 1. 按使用场景速查：我到底需要下载哪些模型？

| 你的剪辑方式 | 需要下载哪些模型？ | 总下载体积 | 适用人群 |
| :--- | :--- | :---: | :--- |
| **A. 纯离线零标记 · 音乐卡点快剪**<br/>(`cinevlog auto --mode broll`) | **无需下载任何 AI 模型！**<br/>仅靠 `FFmpeg + OpenCV 光流评分 + 内置 NumPy 120BPM 合成器` | **0 MB** | 想零配置秒出纯享版 B-Roll 旅行卡点大片 |
| **B. 零显卡轻量 · 零标记自动剪辑**<br/>(`cinevlog auto` + 云端免费 VLM + Edge-TTS) | **本地 0 模型权重**：配置免费 `GLM-4.6V-Flash` API Key 看图写词 + `pip install edge-tts` 配音 | **0 MB** | 轻薄本/无独显，希望不标视频也能自动看画面写字幕配旁白 |
| **C. 100% 纯本地离线 · 零标记全自动剪辑**<br/>(本地 VLM 看片 + 本地 ASR + 本地 TTS) | 1. 视觉看片：`Qwen2.5-VL-7B` (`4.7 GB`)<br/>2. 原声识别：`Whisper-large-v3-turbo` (`835 MB`) 或 `FunASR` (`1.1 GB`)<br/>3. 旁白配音：`Qwen3-TTS-1.7B` (`2.5 GB`) | **约 8.0 GB** | 注重隐私、断网可用，完全不标视频也由本地大模型看片成片 |
| **D. 人工半自动精剪**<br/>(在 Web 分镜台手写简短备注 -> AI 配音成片) | 仅需下载 **TTS 旁白模型** `Qwen3-TTS-1.7B` (`2.5 GB`)（或用 `edge-tts`） | **0 ~ 2.5 GB** | 自己写了每段拍了什么，不需要下载视觉和语音识别模型 |

---

## 2. 全部支持模型清单、下载链接与商用许可证

| 阶段能力 | 模型 / 引擎标识 | 上游仓库 (HuggingFace / ModelScope) | 体积 | 许可证 | 可商用 | 作用说明 |
| :--- | :--- | :--- | :---: | :--- | :---: | :--- |
| **① 视觉看片 (本地离线)**<br/>*替代人工打标记* | `qwen2.5vl:7b@ollama` | HF / MS: `Qwen/Qwen2.5-VL-7B-Instruct` | 4.7 GB | **Apache-2.0** | ✅ 是 | 本地离线识别抽帧中的地标、美食、景别、运镜与氛围，实现零标记自动编剧 |
| **① 视觉看片 (云端 API)**<br/>*替代人工打标记* | `openai-compatible-vlm` | 智谱 `GLM-4.6V-Flash` (免费) / `Qwen-VL` / `GPT-4o` | API | 服务商协议 | ✅ 是 | 免显存，对 720p 关键帧进行画面理解并自动生成字幕与旁白草稿 |
| **② 语音转写 (本地 GGML)**<br/>*听懂视频同期声* | `whisper-large-v3-turbo@ggml` | HF: `openai/whisper-large-v3-turbo` | 835 MB | **MIT** | ✅ 是 | 提取边拍边说的现场台词与词级时间戳，自带 VAD |
| **② 语音转写 (国内极速)** | `funasr-paraformer-zh` | MS: `iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn` | 1.1 GB | **MIT** | ✅ 是 | ModelScope 国内满速下载，中文 CPU 识别速度比 Whisper 快 3~5 倍 |
| **② 转写 + 说话人区分** | `moss-transcribe-diarize@candle` | BaoCut 内置 `MOSS Transcribe` + `speaker-diarization` | 1.73 GB | **Apache-2.0 / MIT** | ✅ 是 | 多人对话Vlog自动区分不同说话人 |
| **③ 旁白合成 (语气控制)** | `qwen3-tts-1.7b-customvoice@audio-cpp-q8` | HF / MS: `Qwen/Qwen3-TTS-1.7B-CustomVoice` | 2.6 GB | **Apache-2.0** | ✅ 是 | 支持自然语言 `--instructions` 控制松弛口语化聊天感，告别播音腔 |
| **③ 旁白合成 (音色克隆)** | `qwen3-tts-1.7b-base@audio-cpp-q8` | HF / MS: `Qwen/Qwen3-TTS-1.7B-Base` | 2.5 GB | **Apache-2.0** | ✅ 是 | 支持零样本克隆你自己的声音作为 Vlog 专属旁白 |
| **③ 旁白合成 (零显卡兜底)** | `edge-tts-neural` | PyPI: `edge-tts` (`zh-CN-YunxiNeural` 等) | 0 MB | MIT (客户端) | ⚠️ 仅个人测试 | 免下载大模型、免 API Key，装包即用 |
| **③ 旁白合成 (云端 API)** | `openai-compatible-tts` | OpenAI `tts-1` / SiliconFlow `CosyVoice2-0.5B` | API | 服务商协议 | ✅ 是 | 兼容所有 `/v1/audio/speech` 接口 |
| **④ BGM 配乐 (默认推荐)** | `procedural-numpy-synth` | 内置 `cinevlog.bgm` 纯代码合成 | 0 MB | **MIT** | ✅ 是 | **100% 无版权风险**，精准锁定 120BPM Tropical House / 96BPM Lo-Fi 节拍 |
| **④ BGM AI 音乐大模型** | `yue2-3b@audio-cpp-q8` | HF: `m-a-p/YuE` (YuE2 3B GGUF Q8) | 4.2 GB | **CC-BY-NC-4.0** | ❌ **仅非商用** | 本地文本生成音乐；**商业投稿请勿使用，保持默认 `procedural` 即可** |
| **⑤ 多模态素材检索** | `embeddinggemma2-multimodal@litert-lm` | HF: `google/embeddinggemma-2` | 470 MB | **Apache-2.0** | ✅ 是 | 512 维跨模态向量，支持用文字搜视频镜头 |

---

## 3. 各模型的具体下载与安装命令

### 3.1 视觉理解模型（零标记自动看片必选其一）

- **方案 1：本地离线下载 `Qwen2.5-VL-7B`（通过 [Ollama](https://ollama.com) 一键拉取，无需任何 API Key）**
  ```bash
  # 下载并启动本地视觉大模型（约 4.7 GB，CineVlog 会自动连接本地 11434 端口！）
  ollama pull qwen2.5vl:7b
  ```
  *(如需手动从 HuggingFace / 魔搭社区下载原始权重：HuggingFace `https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct` 或 ModelScope `https://modelscope.cn/models/Qwen/Qwen2.5-VL-7B-Instruct`)*

- **方案 2：免下载使用免费云端视觉 API（推荐智谱 `GLM-4.6V-Flash` 或通义千问 `Qwen-VL`）**
  ```powershell
  # Windows PowerShell
  $env:VISION_API_KEY = "你的API_KEY"
  $env:VISION_API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
  $env:VISION_MODEL = "glm-4.6v-flash"
  ```

---

### 3.2 旁白语音合成模型（TTS）

- **方案 1：本地离线下载 `Qwen3-TTS-1.7B`（通过 BaoCut CLI 运行 GGUF Q8 量化版）**
  ```bash
  # 语气指令控制版（推荐通用旁白）
  baocut models install qwen3-tts-1.7b-customvoice@audio-cpp-q8

  # 零样本音色克隆基座版（如需用自己声音配音）
  baocut models install qwen3-tts-1.7b-base@audio-cpp-q8
  ```
  *(上游开源权重地址：HuggingFace `https://huggingface.co/Qwen/Qwen3-TTS-1.7B-CustomVoice` & `Qwen/Qwen3-TTS-1.7B-Base`)*

- **方案 2：免下载零显存方案（Edge-TTS）**
  ```bash
  pip install edge-tts
  ```

---

### 3.3 语音识别模型（ASR，用于提取原片同期声）

- **方案 1：国内高速 ModelScope 自动下载 `FunASR (paraformer-zh)`（约 1.1 GB）**
  ```bash
  pip install funasr modelscope torchaudio
  # 首次运行自动从阿里云 ModelScope 满速下载 paraformer-zh + fsmn-vad + ct-punc 至 ~/.cache/modelscope/
  ```
- **方案 2：本地 GGML 版 `Whisper-large-v3-turbo`（约 835 MB）**
  ```bash
  baocut models install whisper-large-v3-turbo@ggml
  # 或使用 Python 版 OpenAI Whisper：
  pip install openai-whisper
  ```

---

### 3.4 背景音乐模型（BGM）

- **默认方案（无需下载）**：内置 `cinevlog/bgm.py` 纯 NumPy 合成器（0 MB，MIT 协议可商用）。
- **可选本地 AI 音乐大模型 `YuE2-3B`（约 4.2 GB，注意 `CC-BY-NC-4.0` 仅限非商业用途）**：
  ```bash
  baocut models install yue2-3b@audio-cpp-q8
  ```
