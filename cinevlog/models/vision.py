"""
OpenAI-Compatible Vision LLM (VLM) keyframe semantic analyzer.
Works with GLM-4.6V-Flash, Qwen-VL, GPT-4o, Gemini OpenAI-compatible endpoints, or local vLLM/Ollama VLMs.
"""

import base64
import json
import os
import subprocess
import tempfile
import urllib.request
from typing import Any, Dict, List, Optional


DEFAULT_VISION_PROMPT = (
    "你是一位专业旅行Vlog剪辑师。请简洁描述这张视频抽帧画面的内容，"
    "并标注：镜头景别(远景/全景/中景/近景/特写)、运镜方式(固定/平稳推进/手持街拍)、画面氛围。"
    "请严格输出JSON对象：{\"description\": \"...\", \"shot_type\": \"...\", \"camera\": \"...\", \"mood\": \"...\"}"
)


def sample_keyframes_720p(video_path: str, duration_sec: float, out_dir: str) -> List[Dict[str, Any]]:
    """
    Adaptive keyframe sampling strategy:
      - <= 20s -> 3 frames (start / middle / end)
      - 20-60s -> 5 frames
      - > 60s  -> every 15s (capped at 8 frames per clip to save tokens)
    """
    if duration_sec <= 20.0:
        n_samples = 3
    elif duration_sec <= 60.0:
        n_samples = 5
    else:
        n_samples = min(8, max(5, int(duration_sec // 15)))

    timestamps = [
        round(duration_sec * (i + 0.5) / n_samples, 1)
        for i in range(n_samples)
    ]

    sampled = []
    for idx, ts in enumerate(timestamps):
        jpg_path = os.path.join(out_dir, f"frame_{idx:02d}.jpg")
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-ss", str(ts),
            "-i", video_path,
            "-vf", "scale=1280:-2",
            "-frames:v", "1",
            "-q:v", "3",
            jpg_path,
        ]
        subprocess.run(cmd, check=False)
        if os.path.isfile(jpg_path):
            sampled.append({"timestamp": ts, "path": jpg_path})
    return sampled


def analyze_video_frames_vlm(
    video_path: str,
    duration_sec: float,
    api_key: Optional[str] = None,
    api_url: Optional[str] = None,
    model: Optional[str] = None,
    prompt: str = DEFAULT_VISION_PROMPT,
) -> List[Dict[str, Any]]:
    """
    Extract 720p keyframes from a video and analyze each frame via an OpenAI-compatible Vision API.
    """
    key = api_key or os.environ.get("VISION_API_KEY") or os.environ.get("OPENAI_API_KEY")
    endpoint = api_url or os.environ.get("VISION_API_URL")
    vlm_model = model or os.environ.get("VISION_MODEL")

    # Auto-fallback to local Ollama OpenAI-compatible endpoint (http://127.0.0.1:11434/v1/chat/completions) if no cloud key is set
    if not key and not endpoint:
        endpoint = "http://127.0.0.1:11434/v1/chat/completions"
        key = "ollama"
        vlm_model = vlm_model or "qwen2.5vl:7b"
    else:
        endpoint = endpoint or "https://open.bigmodel.cn/api/paas/v4/chat/completions"
        key = key or "EMPTY"
        vlm_model = vlm_model or "glm-4.6v-flash"

    results: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="cinevlog_vlm_") as tmp_dir:
        frames = sample_keyframes_720p(video_path, duration_sec, tmp_dir)
        for item in frames:
            with open(item["path"], "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode("ascii")

            payload = {
                "model": vlm_model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
                "max_tokens": 250,
            }

            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    content = body["choices"][0]["message"]["content"].strip()
            except Exception as exc:
                raise RuntimeError(
                    f"Vision VLM request failed ({endpoint}, model={vlm_model}): {exc}\n"
                    "  [Local Model] Run `ollama pull qwen2.5vl:7b` (uses VISION_API_URL=http://127.0.0.1:11434/v1/chat/completions, VISION_MODEL=qwen2.5vl:7b).\n"
                    "  [Switch to Cloud API] Fill in .env:\n"
                    "    - Zhipu Free : VISION_API_URL=https://open.bigmodel.cn/api/paas/v4/chat/completions | VISION_MODEL=glm-4.6v-flash | VISION_API_KEY=<key>\n"
                    "    - DashScope  : VISION_API_URL=https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions | VISION_MODEL=qwen-vl-max | VISION_API_KEY=sk-xxx\n"
                    "    - OpenAI     : VISION_API_URL=https://api.openai.com/v1/chat/completions | VISION_MODEL=gpt-4o | VISION_API_KEY=sk-xxx"
                ) from exc

            parsed: Dict[str, Any] = {"time": item["timestamp"], "raw": content}
            try:
                start_brace = content.find("{")
                end_brace = content.rfind("}")
                if start_brace != -1 and end_brace != -1:
                    parsed.update(json.loads(content[start_brace : end_brace + 1]))
            except Exception:
                parsed["description"] = content

            results.append(parsed)

    return results
