"""
Multi-backend Text-to-Speech (TTS) adapter for Vlog voiceover synthesis.

Supported backends:
1. 'baocut': Local Qwen3-TTS-1.7B-Base / CustomVoice via BaoCut CLI
2. 'edge-tts': Free zero-GPU Microsoft Edge Neural TTS (requires `pip install edge-tts`)
3. 'openai': Any OpenAI-compatible `/v1/audio/speech` API
4. 'auto': Tries 'baocut' -> 'edge-tts' -> 'openai'
"""

import json
import os
import subprocess
import urllib.request
from typing import Any, Dict, Optional

from .registry import detect_available_backends, resolve_baocut_bin


def get_audio_duration(filepath: str) -> float:
    """Measure exact audio duration in seconds via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        filepath,
    ]
    out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL).decode("utf-8", errors="replace").strip()
    return round(float(out), 3)


def _synthesize_baocut(
    text: str,
    out_wav: str,
    model: str = "qwen3-tts-1.7b-customvoice@audio-cpp-q8",
    voice: str = "Ryan",
    language: str = "zh",
    instructions: Optional[str] = None,
    seed: int = 42,
    timeout: int = 300,
) -> Dict[str, Any]:
    baocut_bin = resolve_baocut_bin()
    if not baocut_bin:
        raise RuntimeError(
            "BaoCut CLI not found. Set BAOCUT_BIN environment variable, "
            "or switch backend to '--tts-backend edge-tts' or '--tts-backend openai'."
        )

    out_abs = os.path.abspath(out_wav)
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)
    work_dir = os.path.dirname(out_abs) or "."
    out_name = os.path.basename(out_abs)

    # If user passed a library cloned voice (e.g. library:voc_...), default to base model
    if voice.startswith("library:") and "customvoice" in model:
        model = "qwen3-tts-1.7b-base@audio-cpp-q8"

    cmd = [
        baocut_bin, "speak", text,
        "--model", model,
        "--voice", voice,
        "--language", language,
        "--seed", str(seed),
        "--timeout", str(timeout),
        "--json",
    ]
    if instructions and "customvoice" in model:
        cmd.extend(["--instructions", instructions])

    use_shell = os.name == "nt" and baocut_bin.lower().endswith(".cmd")
    res = subprocess.run(
        cmd, cwd=work_dir, capture_output=True, text=True, encoding="utf-8", shell=use_shell
    )
    if res.returncode != 0:
        raise RuntimeError(f"BaoCut TTS failed: {res.stderr or res.stdout}")

    json_lines = [line.strip() for line in res.stdout.splitlines() if line.strip().startswith("{")]
    if not json_lines:
        raise RuntimeError(f"BaoCut TTS returned no JSON payload: {res.stdout}")

    data = json.loads(json_lines[-1])
    outputs = (
        data.get("result", {}).get("outputs", [])
        or data.get("result", {}).get("job", {}).get("outputs", [])
    )
    if not outputs:
        raise RuntimeError(f"BaoCut TTS returned empty outputs: {data}")

    art_id = outputs[0]["artifactId"]
    dur_sec = float(outputs[0].get("media", {}).get("durationSec", 0.0))

    cmd_save = [
        baocut_bin, "artifacts", "save",
        "--artifact-id", art_id,
        "--path", out_name,
        "--overwrite",
        "--json",
    ]
    save_res = subprocess.run(
        cmd_save, cwd=work_dir, capture_output=True, text=True, encoding="utf-8", shell=use_shell
    )
    if save_res.returncode != 0 or not os.path.isfile(out_abs):
        raise RuntimeError(f"BaoCut artifact save failed: {save_res.stderr or save_res.stdout}")

    if dur_sec <= 0:
        dur_sec = get_audio_duration(out_abs)

    return {
        "wav": out_abs,
        "duration": round(dur_sec, 3),
        "backend": "baocut",
        "model": model,
        "voice": voice,
    }


def _synthesize_edge_tts(
    text: str,
    out_wav: str,
    voice: str = "zh-CN-YunxiNeural",
) -> Dict[str, Any]:
    out_abs = os.path.abspath(out_wav)
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)
    temp_mp3 = out_abs + ".edge_tmp.mp3"

    # Map short voice aliases if user left BaoCut voice names
    if voice in ("Ryan", "default", "") or voice.startswith("library:"):
        voice = os.environ.get("EDGE_TTS_VOICE", "zh-CN-YunxiNeural")

    cmd = ["python", "-m", "edge_tts", "--voice", voice, "--text", text, "--write-media", temp_mp3]
    # Try sys.executable so venv python is always used
    import sys
    cmd[0] = sys.executable

    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise RuntimeError(
            f"edge-tts failed (install via `pip install edge-tts`): {res.stderr or res.stdout}"
        )

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", temp_mp3, "-ar", "44100", "-ac", "2", out_abs],
        check=True,
    )
    if os.path.exists(temp_mp3):
        os.remove(temp_mp3)

    dur_sec = get_audio_duration(out_abs)
    return {
        "wav": out_abs,
        "duration": dur_sec,
        "backend": "edge-tts",
        "model": "edge-tts-neural",
        "voice": voice,
    }


def _synthesize_openai_tts(
    text: str,
    out_wav: str,
    model: str = "tts-1",
    voice: str = "alloy",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    key = api_key or os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "OPENAI_API_KEY is required when switching TTS to cloud API (--tts-backend openai).\n"
            "  [Local Model] Use `--tts-backend baocut` with model `qwen3-tts-1.7b-customvoice@audio-cpp-q8` (voice=`Ryan`) or `qwen3-tts-1.7b-base@audio-cpp-q8`.\n"
            "  [Free Cloud Fallback] Use `--tts-backend edge-tts` with voice `zh-CN-YunxiNeural` (no API key needed).\n"
            "  [Commercial Cloud API] Fill in .env:\n"
            "    - OpenAI      : OPENAI_BASE_URL=https://api.openai.com/v1 | OPENAI_TTS_MODEL=gpt-4o-mini-tts | OPENAI_TTS_VOICE=alloy | OPENAI_API_KEY=sk-xxx\n"
            "    - SiliconFlow : OPENAI_BASE_URL=https://api.siliconflow.cn/v1 | OPENAI_TTS_MODEL=FunAudioLLM/CosyVoice2-0.5B | OPENAI_TTS_VOICE=FunAudioLLM/CosyVoice2-0.5B:alex | OPENAI_API_KEY=sk-xxx"
        )

    url_root = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
    endpoint = f"{url_root}/audio/speech"

    if voice in ("Ryan", "") or voice.startswith("library:"):
        voice = os.environ.get("OPENAI_TTS_VOICE", "alloy")
    if "@" in model:
        model = os.environ.get("OPENAI_TTS_MODEL", "tts-1")

    out_abs = os.path.abspath(out_wav)
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)
    temp_audio = out_abs + ".api_tmp.mp3"

    payload = json.dumps({
        "model": model,
        "input": text,
        "voice": voice,
        "response_format": "mp3",
    }).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        audio_bytes = resp.read()

    with open(temp_audio, "wb") as f:
        f.write(audio_bytes)

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", temp_audio, "-ar", "44100", "-ac", "2", out_abs],
        check=True,
    )
    if os.path.exists(temp_audio):
        os.remove(temp_audio)

    dur_sec = get_audio_duration(out_abs)
    return {
        "wav": out_abs,
        "duration": dur_sec,
        "backend": "openai",
        "model": model,
        "voice": voice,
    }


def synthesize_speech(
    text: str,
    out_wav: str,
    backend: str = "auto",
    model: str = "qwen3-tts-1.7b-customvoice@audio-cpp-q8",
    voice: str = "Ryan",
    language: str = "zh",
    instructions: Optional[str] = (
        "像平时跟好朋友随口聊天分享一样，松弛、自然、口语化，不要播音腔，语速轻快自然"
    ),
    seed: int = 42,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Synthesize a voiceover line to WAV and return its exact duration in seconds.
    """
    out_abs = os.path.abspath(out_wav)
    if use_cache and os.path.isfile(out_abs) and os.path.getsize(out_abs) > 1024:
        return {
            "wav": out_abs,
            "duration": get_audio_duration(out_abs),
            "backend": "cached",
            "model": model,
            "voice": voice,
        }

    chosen = backend.lower().strip()
    if chosen == "auto":
        avail = detect_available_backends()
        if avail["baocut_cli"]:
            chosen = "baocut"
        elif avail["edge_tts"]:
            chosen = "edge-tts"
        elif avail["openai_api_key_set"]:
            chosen = "openai"
        else:
            raise RuntimeError(
                "No TTS backend available. Install BaoCut (Qwen3-TTS), "
                "or run `pip install edge-tts`, or set OPENAI_API_KEY."
            )

    if chosen == "baocut":
        return _synthesize_baocut(
            text=text,
            out_wav=out_abs,
            model=model,
            voice=voice,
            language=language,
            instructions=instructions,
            seed=seed,
        )
    elif chosen in ("edge", "edge-tts", "edgetts"):
        return _synthesize_edge_tts(text=text, out_wav=out_abs, voice=voice)
    elif chosen in ("openai", "openai-api", "api"):
        return _synthesize_openai_tts(text=text, out_wav=out_abs, model=model, voice=voice)
    else:
        raise ValueError(f"Unknown TTS backend: {backend}")
