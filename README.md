# CineVlog-Agent 🎬

**AI 驱动的电影感 Vlog 自动剪辑引擎 & Agent Skill（支持“零标记全自动成片”与“Web 分镜精剪”双模式）**  
[English Documentation (README_EN.md)](./README_EN.md) · [📥 模型下载清单与许可证 (MODELS.md)](./MODELS.md) · [🤖 Agent 技能规范 (SKILL.md)](./SKILL.md)

`CineVlog-Agent` 是一套从真实多日 4K 旅行 Vlog 生产实践中提炼并脱敏开源的**全栈视频剪辑引擎与 AI Agent 技能包**。无需剪映 / Premiere 等封闭项目文件，仅依靠 `FFmpeg + OpenCV + Pillow + NumPy` 与可插拔的本地/云端 AI 模型，即可把一堆刚从相机/手机导出的原始视频素材自动剪辑为**带光流增稳、电影杂志风动态双语字幕、口语化 AI 旁白严格音画同步、120BPM 卡点自动闪避配乐及 16:9 杂志大片封面**的成片。

---

## 🌟 两种工作流：不打任何标记也能一键自动剪！

### 模式一：零人工标记 · 一键全自动成片 (`cinevlog auto`)
**“我只想扔进去一个原始视频文件夹，不想手写任何描述，也不想标出入点，能直接剪吗？” —— 完全可以！**

```bash
# 一行命令：自动按时间归档 -> OpenCV 全片挑最稳高光窗口 -> 自动看画面写字幕配旁白(或纯离线卡点) -> 生成封面与增稳成片
cinevlog auto --footage /path/to/raw_videos --out ./output/Auto_Vlog.mp4 --title "山海漫游记"
```

- **智能三级自适应（取决于你配置了哪些模型）**：
  1. **全血 AI 编剧模式**（本地已装 `Ollama qwen2.5vl:7b` 或配置了免费 `GLM-4.6V-Flash` / `Qwen-VL` API）：OpenCV 自动剔除抖动和拍天废片选出最佳时间窗 -> 视觉模型自动看懂每段拍了什么 -> ASR 提取现场原声 -> 自动生成片头高光混剪、章节卡、双语字幕与口语化旁白 -> `VO-Sync` 严格音画同步合成！
  2. **纯离线零模型 B-Roll 卡点模式**（加 `--mode broll`，或未配置视觉模型时自动无缝降级）：**0 MB 模型下载、完全断网可用**！自动提取拍摄时间生成左上角时间印记（如 `08:30 AM · SCENE 01`），OpenCV 截取每条视频最稳精华并防抖，严格踩在内置 `120 BPM Tropical House` 鼓点上完成白闪/缩放卡点快剪！

### 模式二：Web 可视化标记与分镜工作台 (`cinevlog studio`) + AI 精剪
适合你希望亲自预览镜头、勾选去留或补充真实旅行细节（比如“这家店是 AI 推荐的”、“粉红教堂刚好在维修”）：

```bash
# 第一步：扫描原始视频目录，自动按拍摄日期归为 Day 1 ~ Day N，抽帧生成缩略图并初始化 roadmap.json
cinevlog scan --footage /path/to/raw_videos --workspace ./my_vlog --project "越南五日游"

# 第二步：启动同款暗黑风 Web 标记工作台（本机访问 http://127.0.0.1:8080 ；加 --host 0.0.0.0 可在局域网手机/iPad 上边看边标！）
cinevlog studio --workspace ./my_vlog --port 8080
```

- **网页标记工作台（`cinevlog/studio/index.html`）内置能力**：
  - **按天自动分栏 (`Day 1 ~ Day N`)**：实时统计每天已标注进度与选用片段总时长；
  - **4K 原片秒开拖拽预览**：内置多线程 `HTTP 206 Range` 流媒体服务，点击任意片段缩略图即可弹窗流畅播放数 GB 的 4K 原片；
  - **片段筛选与出入点裁剪**：支持一键勾选/剔除片段（`选用该片段`）、填写保留入点/出点（`In / Out`，如 `01:10` - `02:30`）；
  - **400ms 防抖实时自动保存**：随手输入的片段描述与本日行程印象自动同步写回 `<workspace>/roadmap.json`，无需担心刷新丢失；
  - **成片与分镜回显**：渲染完成后，网页顶部自动展开成片播放器、MP4 下载按钮与完整 AI 分镜时间轴对照表。
- 标完几句备注后，既可以直接让 AI Agent（配合 [`SKILL.md`](./SKILL.md)）读取 `roadmap.json` 自动编排精剪，也可以运行 `cinevlog analyze` + `cinevlog render` 一键生成成片。

---

## 📥 需要下载哪些模型？（按需选装）

**代码仓库本身 0 大模型捆绑，哪怕不下载任何模型也能跑通 `quickstart_demo.py` 和 `--mode broll` 卡点快剪！**  
若想开启本地离线 AI 看片、语音识别与自然口语旁白，按需下载以下开源模型（完整镜像地址与商用许可详见 **[MODELS.md](./MODELS.md)**）：

| 功能角色 | 推荐开源模型 | 体积 | 许可证 | 一键下载 / 启用方式 | 免下载轻量替代方案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **1. 视觉看片**<br/>*(零标记看懂画面)* | **Qwen2.5-VL-7B-Instruct** | 4.7 GB | Apache-2.0 (可商用) | `ollama pull qwen2.5vl:7b` | 配置智谱免费 `GLM-4.6V-Flash` API Key |
| **2. 旁白配音**<br/>*(松弛口语化 TTS)* | **Qwen3-TTS-1.7B-CustomVoice**<br/>*(或 Base 音色克隆版)* | 2.6 GB | Apache-2.0 (可商用) | `baocut models install qwen3-tts-1.7b-customvoice@audio-cpp-q8` | `pip install edge-tts` (0 MB) 或 OpenAI 兼容 TTS API |
| **3. 语音识别**<br/>*(提取现场同期声)* | **FunASR (paraformer-zh)**<br/>或 **Whisper-large-v3-turbo** | 1.1 GB<br/>835 MB | MIT (可商用) | `pip install funasr modelscope torchaudio` (首次运行自动从魔搭满速下载)<br/>或 `baocut models install whisper-large-v3-turbo@ggml` | 无同期声素材可不装 |
| **4. 背景配乐**<br/>*(节拍网格 BGM)* | **内置 NumPy DSP 合成器**<br/>*(可选 YuE2-3B AI 音乐)* | **0 MB**<br/>*(4.2 GB)* | **MIT (可商用)**<br/>*(CC-BY-NC-4.0 非商用)* | **已内置，免下载**（支持 `120BPM Tropical House` / `96BPM Lo-Fi`）<br/>*(可选：`baocut models install yue2-3b@audio-cpp-q8`)* | 直接传入任意自有 `.wav` 配乐 |

> 运行 `cinevlog models` 可随时查看你电脑上已检测到的模型后端与商用合规状态。

---

## 🔄 本地模型 ↔ 云端 API 切换对照表（要改什么、填什么？）

项目根目录提供了开箱即用的 **[`.env.example`](./.env.example)** 模板，复制为 `.env`（`cp .env.example .env`）即可自动生效。各个接入点**从本地模型切换到云端 API** 所需填写的具体字段如下：

| 接入模块 | 本地离线用什么模型 & 怎么填？ | 切换到云端 API 用什么模型 & 要填哪些参数？ |
| :--- | :--- | :--- |
| **1. 视觉看片 (VLM)**<br/>*代码位置: `cinevlog/models/vision.py`* | **本地模型**：`Qwen2.5-VL-7B` (通过 Ollama 启动)<br/>• `VISION_API_URL` = `http://127.0.0.1:11434/v1/chat/completions`<br/>• `VISION_MODEL` = `qwen2.5vl:7b`<br/>• `VISION_API_KEY` = `ollama` *(默认免填自动连本机)* | **改填以下 3 项环境变量（写入 `.env`）**：<br/>• **智谱免费推荐**：<br/>  `VISION_API_URL` = `https://open.bigmodel.cn/api/paas/v4/chat/completions`<br/>  `VISION_MODEL` = `glm-4.6v-flash` \| `VISION_API_KEY` = `<你的智谱Key>`<br/>• **阿里云百炼**：<br/>  `VISION_API_URL` = `https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions`<br/>  `VISION_MODEL` = `qwen-vl-max` \| `VISION_API_KEY` = `sk-xxx`<br/>• **OpenAI / 硅基流动**：<br/>  `VISION_API_URL` = `https://api.openai.com/v1/chat/completions`<br/>  `VISION_MODEL` = `gpt-4o` \| `VISION_API_KEY` = `sk-xxx` |
| **2. 旁白配音 (TTS)**<br/>*代码位置: `cinevlog/models/tts.py`*<br/>*或 `edl.json` 的 `"tts"` 块* | **本地模型**：BaoCut `Qwen3-TTS-1.7B`<br/>• CLI 传 `--tts-backend baocut`<br/>• **口语指令模型**：`model` = `qwen3-tts-1.7b-customvoice@audio-cpp-q8`，`voice` = `Ryan`<br/>• **音色克隆模型**：`model` = `qwen3-tts-1.7b-base@audio-cpp-q8`，`voice` = `library:voc_你的音色ID` | **方案 A（免 Key 零配置云端）**：<br/>• CLI 传 `--tts-backend edge-tts`<br/>• `EDGE_TTS_VOICE` = `zh-CN-YunxiNeural` (男声) 或 `zh-CN-XiaoxiaoNeural` (女声)<br/><br/>**方案 B（商业云 API，CLI 传 `--tts-backend openai`）**：<br/>• **硅基流动 (云端 CosyVoice2)**：<br/>  `OPENAI_BASE_URL` = `https://api.siliconflow.cn/v1`<br/>  `OPENAI_TTS_MODEL` = `FunAudioLLM/CosyVoice2-0.5B`<br/>  `OPENAI_TTS_VOICE` = `FunAudioLLM/CosyVoice2-0.5B:alex`<br/>  `OPENAI_API_KEY` = `sk-xxx`<br/>• **OpenAI 官方**：<br/>  `OPENAI_BASE_URL` = `https://api.openai.com/v1`<br/>  `OPENAI_TTS_MODEL` = `gpt-4o-mini-tts` \| `OPENAI_TTS_VOICE` = `alloy`<br/>  `OPENAI_API_KEY` = `sk-xxx` |
| **3. 语音识别 (ASR)**<br/>*代码位置: `cinevlog/models/asr.py`* | **本地模型**（三选一）：<br/>• **魔搭 FunASR**：`--asr-backend funasr`（自动加载 `paraformer-zh`）<br/>• **BaoCut 本地**：`--asr-backend baocut`（模型 `whisper-large-v3-turbo@ggml`）<br/>• **Python Whisper**：`--asr-backend whisper`（模型 `medium`） | **切换云端 API（CLI/代码传 `backend="openai"`，写入 `.env`）**：<br/>• **硅基流动 (SenseVoice 极速中文)**：<br/>  `ASR_BASE_URL` = `https://api.siliconflow.cn/v1`<br/>  `ASR_MODEL` = `FunAudioLLM/SenseVoiceSmall` \| `ASR_API_KEY` = `sk-xxx`<br/>• **OpenAI / Groq**：<br/>  `ASR_BASE_URL` = `https://api.openai.com/v1`<br/>  `ASR_MODEL` = `whisper-1` \| `ASR_API_KEY` = `sk-xxx` |
| **4. 背景配乐 (BGM)**<br/>*代码位置: `cinevlog/models/music.py`* | **本地生成**（二选一）：<br/>• **内置无版权合成**：`--bgm-backend procedural`，`--bgm-style tropical_120bpm` 或 `lofi_96bpm`<br/>• **本地 AI 音乐模型**：`--bgm-backend baocut-yue2`（模型 `yue2-3b@audio-cpp-q8`） | **使用云端音乐平台（如 Suno / Udio）导出的音频**：<br/>• 在 `edl.json` 中直接填入：`"bgm_wav": "./my_cloud_music.wav"` |

---

## ✨ 六大核心技术亮点

1. **🎯 OpenCV 智能高光选窗与 2D 仿射光流防抖 (`cinevlog.cv_engine`)**
   - 融合拉普拉斯清晰度方差（Laplacian Variance）、画面上半部过曝拍天惩罚与 Lucas-Kanade 金字塔光流抖动惩罚，在几分钟的 4K 长素材中秒级定位最稳高光片段；再以滑动核平滑相机轨迹 + `tanh` 柔性限幅消除手持抖动且不露黑边。
2. **🎞️ 电影杂志风动态字幕 HUD 与封面引擎 (`cinevlog.typography` & `cinevlog.covers`)**
   - 2.35:1 宽银幕遮幅 + 底部暗角渐变 + Remotion 风格三次缓动滑入动画（左上角琥珀金竖线地理时间戳 Geo-Stamp、底部字距微调中英双语纪录片字幕、居中杂志章节海报卡、鼓点白闪与弹簧 Punch-in），并支持生成单图杂志风（Style A）/ 三宫格（Style B）封面。
3. **🎵 旁白驱动节拍锁定 (`VO-Sync + Beat-Snap`) + 三轨闪避混音 (`cinevlog.pipeline`)**
   - 先测量每段 TTS 旁白真实时长，自动将该组镜头总长向上对齐到节拍网格（如 `120 BPM` 下 `0.5s` 整数倍并预留呼吸气口），**既严格踩在鼓点切镜头、又绝不截断任何一句旁白**；FFmpeg 帧级动态表达式在人声响起时自动压低 BGM（Auto-Ducking）。
4. **🎹 纯代码无版权 BGM 合成器 (`cinevlog.bgm`)**
   - 纯 NumPy DSP 合成带侧链抽吸律动（Sidechain Pump）与马林巴旋律的 `120 BPM Tropical House` 及 `96 BPM Lo-Fi Jazz Rhodes`，在 B 站 / YouTube / 小红书发布 100% 零版权纠纷。
5. **🗂️ 4K 流式 Web 分镜工作台 (`cinevlog.studio`)**
   - 多线程 HTTP Range (206 Partial Content) 视频流服务，浏览器点击缩略图即刻拖拽预览 4K 原片并自动持久化至 `roadmap.json`。
6. **🚀 Playwright CDP B站自动投稿扩展 (`cinevlog.publishers.bilibili`)**
   - 复用本机已登录 Chrome 调试端口（零密码/Cookie 落盘），自动投递视频、自定义杂志封面、标签与章节时间轴简介。

---

## 🏗️ 架构流程图

```mermaid
flowchart LR
    A["原始视频文件夹<br/>(无需任何人工标记)"] --> B["cinevlog scan & cv_engine<br/>时间归档 + OpenCV光流选最稳片段"]
    B --> C{"是否有 VLM / 人工标注?"}
    C -- "有本地 Qwen2.5-VL / 云端 VLM / Web备注" --> D["自动生成双语字幕、章节与旁白<br/>VO-Sync 旁白驱动节拍锁定"]
    C -- "纯离线 0 模型 (--mode broll)" --> E["拍摄时间印记 + 120BPM 纯鼓点编排"]
    D --> F["cinevlog render<br/>2D光流防抖 + 动态杂志HUD + 三轨闪避混音"]
    E --> F
    G["cinevlog cover<br/>自动抽取高分帧生成 16:9 杂志封面"] --> F
    F --> H["电影感成片 MP4"]
```

---

## ⚡ 10 秒极速体验（零视频素材、零大模型下载！）

确保系统已安装 `ffmpeg`（含 `ffprobe`）与 Python 3.9+：

```bash
# 1. 安装核心依赖（仅需 numpy, opencv-python, Pillow）并注册 cinevlog 命令
pip install -e .

# 2. 检查当前机器环境与模型清单
cinevlog models

# 3. 运行自包含体验脚本（自动生成带模拟手抖的测试视频 -> CV选窗防抖 -> 生成杂志封面 -> 合成120BPM配乐 -> 渲染成片）
python examples/quickstart_demo.py
```

运行后直接打开 `output_demo/Demo_Cover_Magazine.jpg` 与 `output_demo/Demo_CineVlog_Output.mp4` 查看效果！

---

## 🛠️ CLI 常用命令速查（封面与内容剪辑可自由组合或单独运行）

封面生成与内容剪辑**完全解耦、按需任选**：你可以**只出封面**、**只剪视频不带封面**，也可以自由切换**不同封面版式**与**不同剪辑风格**：

```bash
# 1. 一键全自动剪辑（通过 --mode 选内容风格，通过 --cover-style 选封面风格或跳过封面）
cinevlog auto --footage /path/to/raw_videos --out ./my_vlog/Auto_Day1.mp4 --title "海岸漫游记" \
  --mode auto \                  # 可选: auto (智能探测) | ai (双语字幕+旁白) | broll (纯音乐卡点无旁白)
  --cover-style magazine \       # 可选: magazine (单图杂志大片) | triptych (三宫格拼贴) | none (不生成封面)
  --bgm-style tropical_120bpm    # 可选: tropical_120bpm (120BPM热带卡点) | lofi_96bpm (96BPM舒缓电钢琴)
  # 加 --no-vo 可仅保留双语字幕+BGM，关闭语音旁白

# 2. 只剪视频、不要封面
cinevlog auto --footage /path/to/raw_videos --out ./my_vlog/Video_Only.mp4 --cover-style none

# 3. 只做封面、不剪视频（支持单图 magazine 或三宫格 triptych）
cinevlog cover --style magazine --video /path/to/hero.mp4 --sec 3.5 --title "山海漫游" --out ./my_vlog/cover_a.jpg
cinevlog cover --style triptych --video a.mp4 --video2 b.mp4 --video3 c.mp4 --title "胡志明暴走" --out ./my_vlog/cover_b.jpg

# 4. 分步精细化工作流（render 时不传 --cover 即纯视频，传 --cover 即封装自选封面）
cinevlog scan --footage /path/to/raw_videos --workspace ./my_vlog --project "Coast_Trip"
cinevlog studio --workspace ./my_vlog --port 8080
cinevlog analyze --roadmap ./my_vlog/roadmap.json --target-dur 5.0 --vlm
cinevlog render --edl ./examples/sample_edl.json --roadmap ./my_vlog/roadmap.json --workspace ./my_vlog --out ./my_vlog/Final.mp4
```

---

## 🤖 作为 AI Agent Skill 使用（Antigravity / Claude Code / Cursor）

将仓库根目录的 [`SKILL.md`](./SKILL.md) 放入你的 AI Agent 技能目录，直接对 AI 说：
- **零标记全自动**：“帮我直接把 `D:\Videos\PhuQuoc` 里的视频自动剪成一期 120BPM 旅行 Vlog，我不写备注了，你自己看画面配口语化旁白、双语杂志字幕和封面。”
- **交互式半自动**：“先扫描 `D:\Videos\PhuQuoc` 启动网页分镜台让我挑一下片段，等我填完几句备注你再剪。”

---

## 🙏 致谢与开源协议

- 仓库源码与内置 NumPy BGM 合成器采用 **[MIT License](./LICENSE)** 开源，可自由商用；第三方模型权重请遵循各自上游协议（详见 **[MODELS.md](./MODELS.md)**）。
- 旅行 Vlog 三幕式叙事与 FunASR/Whisper 素材分析经验部分参考了开源社区 [@znyupup (nyx研究所)](https://github.com/znyupup) 的分享，特此致谢。
