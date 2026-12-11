# CineVlog-Agent 🎬

[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB.svg)](https://www.python.org/)
[![LINUX DO](https://img.shields.io/badge/Community-LINUX%20DO-ffb000.svg?labelColor=1e293b)](https://linux.do/)

> **Got a folder full of raw travel or daily video clips you haven't edited yet? Let CineVlog turn them into a finished Vlog automatically.**  
> Auto-picks steady highlights · Video stabilization · Bilingual editorial subtitles · Natural voiceover · Beat-locked BGM · Magazine covers

[中文说明 (README.md)](./README.md) · [Model Downloads & Licenses (MODELS.md)](./MODELS.md) · [AI Agent Skill (SKILL.md)](./SKILL.md) · [LINUX DO Community](https://linux.do/)

🎬 **Demo Video**: [富国岛度假Day2：顶楼直视无敌海景！去餐厅被服务员突然飙韩语？夜晚海滩火焰大秀直接值回票价｜越南5日游 Vlog_哔哩哔哩_bilibili](https://www.bilibili.com/video/BV1T4sq62EBf/)

---

## What Does It Do?

Shooting 4K clips on a DJI Pocket, GoPro, or iPhone is easy — scrubbing through gigabytes of footage in an editor is the hard part. **CineVlog-Agent** automates the entire pipeline with `FFmpeg + OpenCV + Pillow + NumPy` and optional local or cloud AI models:

- **Picks the best moments & stabilizes shake**: Automatically skips blurry pans, blank sky shots, and camera jerks, then smooths handheld shake.
- **Two ways to edit**:
  1. **Zero-Tag Auto Mode**: Point it at a raw video folder and get a finished MP4 in one command — zero manual tagging needed.
  2. **Web Storyboard Studio**: Open `http://127.0.0.1:8080` to preview 4K raw clips in your browser, uncheck bad takes, jot down quick notes, and render.
- **Voiceovers never get cut off**: Measures exact TTS audio length first, snaps shot durations to musical beats (`120 BPM`), and automatically ducks background music whenever narration plays.
- **Covers & video editing are modular**: Render both together, render video without a cover, or generate standalone Single-Image Magazine / 3-Grid Collage thumbnails.

---

## Step 1: Install & Run the 10-Second Test

### 1. Install `FFmpeg` (with `ffprobe`) and `Python 3.9+`
- **Windows**: `winget install Gyan.FFmpeg`
- **macOS**: `brew install ffmpeg`
- **Ubuntu / Debian**: `sudo apt install ffmpeg`

### 2. Clone & install CineVlog
```bash
git clone https://github.com/fulln/cinevlog-agent.git
cd cinevlog-agent
pip install -e .
```

### 3. Verify everything works (no video files or AI models needed!)
```bash
python examples/quickstart_demo.py
```
In ~10 seconds, check the `output_demo/` folder for `Demo_Cover_Magazine.jpg` and `Demo_CineVlog_Output.mp4`!

---

## Step 2: Edit Your Own Videos (Pick Workflow A or B)

### 👉 Workflow A: Zero Manual Tagging — One-Click Auto Edit

#### Option 1: Pure Music Beat-Sync Montage (0 AI models & 0 API keys needed!)
```bash
cinevlog auto --footage "/path/to/raw_videos" --out "./Vlog_BRoll.mp4" --title "Weekend Trip" --mode broll
```

#### Option 2: Full AI Scene Understanding + Subtitles + Voiceover
*(Configure a free Cloud API or local Ollama model in Step 3 first)*
```bash
cinevlog auto --footage "/path/to/raw_videos" --out "./Vlog_AI.mp4" --title "Coastal Odyssey"
```

**Handy flags you can add:**
- `--cover-style none` (video only, skip cover) or `--cover-style triptych` (3-panel collage cover)
- `--no-vo` (keep subtitles & music, mute voiceover narration)
- `--bgm-style lofi_96bpm` (switch from upbeat 120BPM Tropical House to chill 96BPM Lo-Fi Rhodes)
- `--day 2` (edit Day 2 clips when your folder spans multiple days)

---

### 👉 Workflow B: Preview & Annotate in the Web Studio First

```bash
# 1. Group clips by shooting date (Day 1..N) and generate thumbnails
cinevlog scan --footage "/path/to/raw_videos" --workspace "./my_project" --project "Vietnam_Trip"

# 2. Start the Web Studio at http://127.0.0.1:8080 (add --host 0.0.0.0 to access from your phone/tablet on LAN)
cinevlog studio --workspace "./my_project" --port 8080
```
In the browser UI, click thumbnails to stream 4K raw clips instantly, toggle clips on/off, trim `In / Out` times, and type short notes (auto-saved to `./my_project/roadmap.json`). Then ask your AI coding agent (via [`SKILL.md`](./SKILL.md)) or run `cinevlog render` to produce the final cut!

---

## Step 3: Local Models vs. Cloud APIs (Optional)

> Using `--mode broll` requires **zero models and zero API keys**. Configure `.env` only when you want AI scene captioning or TTS voiceovers:

```bash
cp .env.example .env
```

| Module | Local Offline Setup | Switching to Cloud API (edit `.env`) |
| :--- | :--- | :--- |
| **1. Vision (VLM)**<br/>*Watches video frames* | Install [Ollama](https://ollama.com) & run:<br/>`ollama pull qwen2.5vl:7b`<br/>*(auto-connects to `127.0.0.1:11434`)* | Set 3 lines in `.env`:<br/>`VISION_API_URL=https://api.openai.com/v1/chat/completions`<br/>*(or Zhipu free `https://open.bigmodel.cn/api/paas/v4/chat/completions`)*<br/>`VISION_MODEL=gpt-4o` *(or `glm-4.6v-flash`)*<br/>`VISION_API_KEY=your_key` |
| **2. Voiceover (TTS)** | `--tts-backend baocut`<br/>Model: `qwen3-tts-1.7b-customvoice@audio-cpp-q8` | • **Free no-key**: `pip install edge-tts` + `--tts-backend edge-tts`<br/>• **Cloud API**: `--tts-backend openai` + set `OPENAI_BASE_URL`, `OPENAI_TTS_MODEL`, `OPENAI_TTS_VOICE`, `OPENAI_API_KEY` in `.env` |
| **3. Speech (ASR)** | `pip install funasr modelscope torchaudio` or BaoCut `whisper-large-v3-turbo@ggml` | Set `ASR_BASE_URL`, `ASR_MODEL` (e.g. `whisper-1`), and `ASR_API_KEY` in `.env` |
| **4. Music (BGM)** | Built-in royalty-free synth (0 MB, MIT) | Or set `"bgm_wav": "./custom.wav"` in `edl.json` |

Run `cinevlog models` anytime to inspect detected local backends and switching hints. Full download links and commercial license details are in **[MODELS.md](./MODELS.md)**.

---

## 📜 License & Acknowledgments

- MIT License ([LICENSE](./LICENSE)). Third-party external AI model weights follow their upstream licenses ([MODELS.md](./MODELS.md)).
- Proudly acknowledges and supports the **[LINUX DO](https://linux.do/)** open-source developer community for fostering open technical sharing and collaboration.
