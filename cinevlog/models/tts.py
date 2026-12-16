"""
Multi-backend Text-to-Speech (TTS) adapter for Vlog voiceover synthesis.

Supported backends:
1. 'baocut': Local Qwen3-TTS-1.7B-Base / CustomVoice via BaoCut CLI
2. 'edge-tts': Free zero-GPU Microsoft Edge Neural TTS (requires `pip install edge-tts`)
3. 'openai': Any OpenAI-compatible `/v1/audio/speech` API
4. 'auto': Tries 'baocut' -> 'edge-tts' -> 'openai'
"""

import hashlib
import importlib.util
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
    if importlib.util.find_spec("edge_tts") is None:
        raise RuntimeError(
            "edge-tts is not installed in the Python environment running CineVlog. "
            "Install it with `python -m pip install edge-tts`."
        )

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=120)
    except subprocess.TimeoutExpired as exc:
        if os.path.exists(temp_mp3):
            os.remove(temp_mp3)
        raise RuntimeError(
            "edge-tts request timed out after 120 seconds. "
            "Check network access to Microsoft TTS, or use `--tts-backend baocut` / `openai`."
        ) from exc
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip()
        if os.path.exists(temp_mp3):
            os.remove(temp_mp3)
        raise RuntimeError(
            "edge-tts request failed after the package was found. "
            "Check network access to Microsoft TTS, or use `--tts-backend baocut` / `openai`. "
            f"Details: {detail}"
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

    A sidecar metadata file binds a cache entry to its text and synthesis
    parameters, so reusing a VO id cannot silently reuse stale narration.
    Automatic mode tries every detected backend until one succeeds.
    """
    out_abs = os.path.abspath(out_wav)
    meta_path = out_abs + ".meta.json"
    requested_backend = backend.lower().strip()
    cache_payload = {
        "text": text,
        "backend": requested_backend,
        "model": model,
        "voice": voice,
        "language": language,
        "instructions": instructions,
        "seed": seed,
        "edge_voice_env": os.environ.get("EDGE_TTS_VOICE", ""),
        "openai_base_url": os.environ.get("OPENAI_BASE_URL", ""),
        "openai_model_env": os.environ.get("OPENAI_TTS_MODEL", ""),
        "openai_voice_env": os.environ.get("OPENAI_TTS_VOICE", ""),
        "baocut_bin": os.environ.get("BAOCUT_BIN", ""),
    }
    available = detect_available_backends() if requested_backend == "auto" else None
    if available is not None:
        cache_payload["auto_backends"] = {
            key: bool(available.get(key))
            for key in ("baocut_cli", "edge_tts", "openai_api_key_set")
        }
    cache_key = hashlib.sha256(
        json.dumps(cache_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    if use_cache and os.path.isfile(out_abs) and os.path.getsize(out_abs) > 1024:
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            if meta.get("cache_key") == cache_key:
                return {
                    "wav": out_abs,
                    "duration": get_audio_duration(out_abs),
                    "backend": "cached",
                    "model": model,
                    "voice": voice,
                }
        except (OSError, ValueError, TypeError):
            pass

    def run_backend(selected: str) -> Dict[str, Any]:
        if selected == "baocut":
            return _synthesize_baocut(
                text=text,
                out_wav=out_abs,
                model=model,
                voice=voice,
                language=language,
                instructions=instructions,
                seed=seed,
            )
        if selected in ("edge", "edge-tts", "edgetts"):
            return _synthesize_edge_tts(text=text, out_wav=out_abs, voice=voice)
        if selected in ("openai", "openai-api", "api"):
            return _synthesize_openai_tts(text=text, out_wav=out_abs, model=model, voice=voice)
        raise ValueError(f"Unknown TTS backend: {selected}")

    if requested_backend == "auto":
        avail = detect_available_backends()
        candidates = []
        if avail["baocut_cli"]:
            candidates.append("baocut")
        if avail["edge_tts"]:
            candidates.append("edge-tts")
        if avail["openai_api_key_set"]:
            candidates.append("openai")
        if not candidates:
            raise RuntimeError(
                "No TTS backend available. Install BaoCut (Qwen3-TTS), "
                "or run `pip install edge-tts`, or set OPENAI_API_KEY."
            )
        errors = []
        result = None
        for candidate in candidates:
            try:
                result = run_backend(candidate)
                break
            except Exception as exc:
                errors.append(f"{candidate}: {exc}")
        if result is None:
            raise RuntimeError("All automatic TTS backends failed: " + " | ".join(errors)) from None
    else:
        result = run_backend(requested_backend)

    os.makedirs(os.path.dirname(meta_path) or ".", exist_ok=True)
    temp_meta = meta_path + ".tmp"
    with open(temp_meta, "w", encoding="utf-8") as f:
        json.dump({"cache_key": cache_key, "duration": result.get("duration")}, f, ensure_ascii=False)
    os.replace(temp_meta, meta_path)
    return result
