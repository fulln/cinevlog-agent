# CineVlog-Agent 🎬

**AI-Driven Cinematic Vlog Editing Engine & Agent Skill (Zero-Annotation Auto-Edit & Web Storyboard Studio)**  
[中文文档 (README.md)](./README.md) · [📥 Model Downloads & Licenses (MODELS.md)](./MODELS.md) · [🤖 Agent Skill Spec (SKILL.md)](./SKILL.md)

`CineVlog-Agent` transforms raw, unannotated handheld camera/phone clips into stabilized, voiceover-synced, beat-locked cinematic Vlogs with kinetic editorial magazine typography, custom 16:9 covers, and royalty-free procedural BGM — powered purely by `FFmpeg + OpenCV + Pillow + NumPy` and pluggable local or cloud AI models.

---

## 🌟 Zero-Annotation One-Click Editing (`cinevlog auto`)

Don't want to manually tag clips or mark In/Out points? Run a single command on any raw video folder:

```bash
# Auto-detects local Ollama VLM (qwen2.5vl:7b) or cloud VISION_API_KEY to write subtitles & VO;
# seamlessly falls back to 100% offline 0-model OpenCV + 120BPM beat-cut B-Roll montage if no VLM is configured!
cinevlog auto --footage /path/to/raw_videos --out ./output/Auto_Vlog.mp4 --title "Coastal Odyssey"

# Or force 100% offline zero-model-weight B-Roll beat-sync mode:
cinevlog auto --footage /path/to/raw_videos --out ./output/BRoll_Vlog.mp4 --mode broll
```

---

## 🖥️ Interactive Web Annotation & Storyboard Studio (`cinevlog studio`)

Prefer curating clips visually and jotting down quick personal travel notes before rendering? Launch the built-in dark-mode Web Studio:

```bash
# 1. Scan raw clips into Day 1..N with thumbnails & roadmap.json
cinevlog scan --footage /path/to/raw_videos --workspace ./my_vlog --project "Vietnam_5Days"

# 2. Launch the Web Studio at http://127.0.0.1:8080 (add --host 0.0.0.0 for LAN mobile/tablet access)
cinevlog studio --workspace ./my_vlog --port 8080
```

- **Instant 4K HTTP 206 Byte-Range Preview**: Click any clip thumbnail to scrub multi-gigabyte 4K raw files directly in the browser modal.
- **Live Auto-Save to `roadmap.json`**: Toggle clip keep/skip, trim `In / Out` timestamps, and write short notes per clip with debounced auto-sync — ready for your AI Agent (`SKILL.md`) or `cinevlog render`.

---

## 📥 Which AI Models Should You Download?

The core repository bundles **0 GB of model weights** and runs `--mode broll` & `examples/quickstart_demo.py` immediately with zero downloads. Download external models only for the AI capabilities you want (full details & licenses in **[MODELS.md](./MODELS.md)**):

| Capability | Recommended Local Open-Source Model | Size | License | Install / Download Command | Zero-Download Alternative |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **1. Vision Understanding**<br/>*(Zero-tag scene captioning)* | **Qwen2.5-VL-7B-Instruct** | 4.7 GB | Apache-2.0 | `ollama pull qwen2.5vl:7b` | Set `VISION_API_KEY` (`GLM-4.6V-Flash` / `GPT-4o` / `Qwen-VL`) |
| **2. Voiceover TTS**<br/>*(Conversational narration)* | **Qwen3-TTS-1.7B-CustomVoice**<br/>*(or Base for Voice Clone)* | 2.6 GB | Apache-2.0 | `baocut models install qwen3-tts-1.7b-customvoice@audio-cpp-q8` | `pip install edge-tts` (0 MB) or OpenAI `/v1/audio/speech` |
| **3. Speech ASR**<br/>*(On-camera dialogue)* | **Whisper-large-v3-turbo**<br/>or **FunASR (paraformer-zh)** | 835 MB<br/>1.1 GB | MIT | `baocut models install whisper-large-v3-turbo@ggml`<br/>or `pip install funasr modelscope torchaudio` | Optional if clips have no speech |
| **4. Background Music** | **Built-in NumPy DSP Synth**<br/>*(Optional: YuE2-3B)* | **0 MB**<br/>*(4.2 GB)* | **MIT**<br/>*(CC-BY-NC-4.0)* | **Built-in (`120BPM Tropical` / `96BPM Lo-Fi`)**<br/>*(Optional: `baocut models install yue2-3b@audio-cpp-q8`)* | Pass any custom `.wav` file |

---

## ⚡ 10-Second Self-Contained Quickstart

```bash
pip install -e .
cinevlog models
python examples/quickstart_demo.py
```

---

## 📜 License

Source code and the built-in procedural NumPy BGM synthesizer are MIT-licensed ([LICENSE](./LICENSE)). See [MODELS.md](./MODELS.md) for upstream model weight licenses.
