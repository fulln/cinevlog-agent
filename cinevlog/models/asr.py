"""
Multi-backend Automatic Speech Recognition (ASR) adapter for raw footage analysis.

Supported backends (Local <-> Cloud switchable):
1. 'baocut' (Local) : Whisper-large-v3-turbo@ggml or MOSS Transcribe via BaoCut CLI
2. 'funasr' (Local) : Alibaba FunASR (`paraformer-zh` + `fsmn-vad` + `ct-punc`)
3. 'whisper' (Local): Python `openai-whisper` (`medium` / `large-v3-turbo`)
4. 'openai' (Cloud) : Any OpenAI-compatible `/v1/audio/transcriptions` API
                      - SiliconFlow: ASR_BASE_URL=https://api.siliconflow.cn/v1, ASR_MODEL=FunAudioLLM/SenseVoiceSmall, ASR_API_KEY=sk-xxx
                      - OpenAI     : ASR_BASE_URL=https://api.openai.com/v1, ASR_MODEL=whisper-1, ASR_API_KEY=sk-xxx
                      - Groq       : ASR_BASE_URL=https://api.groq.com/openai/v1, ASR_MODEL=whisper-large-v3-turbo, ASR_API_KEY=gsk_xxx
5. 'auto'           : Probes baocut -> funasr -> whisper -> openai cloud API
"""

import json
import os
import subprocess
import tempfile
import urllib.request
import uuid
from typing import Any, Dict, List, Optional

from .registry import detect_available_backends, resolve_baocut_bin


def extract_16k_mono_wav(media_path: str, out_wav: str) -> str:
    """Extract 16kHz mono PCM WAV optimal for Whisper / FunASR / BaoCut."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", media_path,
            "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
            out_wav,
        ],
        check=True,
    )
    return out_wav


def _transcribe_baocut(
    wav_path: str,
    model: str = "whisper-large-v3-turbo@ggml",
    language: str = "zh",
) -> List[Dict[str, Any]]:
    baocut_bin = resolve_baocut_bin()
    if not baocut_bin:
        raise RuntimeError("BaoCut CLI not found.")

    cmd = [
        baocut_bin, "transcribe", wav_path,
        "--model", model,
        "--language", language,
        "--json",
    ]
    use_shell = os.name == "nt" and baocut_bin.lower().endswith(".cmd")
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", shell=use_shell)
    if res.returncode != 0:
        raise RuntimeError(f"BaoCut transcribe failed: {res.stderr or res.stdout}")

    json_lines = [l.strip() for l in res.stdout.splitlines() if l.strip().startswith("{")]
    if not json_lines:
        return []

    payload = json.loads(json_lines[-1])
    raw_segs = (
        payload.get("result", {}).get("segments", [])
        or payload.get("segments", [])
    )
    segments: List[Dict[str, Any]] = []
    for seg in raw_segs:
        segments.append({
            "start": round(float(seg.get("start", seg.get("startSec", 0.0))), 2),
            "end": round(float(seg.get("end", seg.get("endSec", 0.0))), 2),
            "text": str(seg.get("text", "")).strip(),
        })
    return segments


def _transcribe_whisper_python(
    wav_path: str,
    model_name: str = "medium",
    language: str = "zh",
) -> List[Dict[str, Any]]:
    import whisper  # type: ignore

    if "@" in model_name:
        model_name = "medium"
    model = whisper.load_model(model_name)
    result = model.transcribe(wav_path, language=language)
    return [
        {
            "start": round(float(s["start"]), 2),
            "end": round(float(s["end"]), 2),
            "text": str(s["text"]).strip(),
        }
        for s in result.get("segments", [])
    ]


def _transcribe_funasr(wav_path: str) -> List[Dict[str, Any]]:
    import warnings
    warnings.filterwarnings("ignore")
    from funasr import AutoModel  # type: ignore

    model = AutoModel(
        model="paraformer-zh",
        vad_model="fsmn-vad",
        punc_model="ct-punc",
        log_level="ERROR",
        disable_update=True,
    )
    result = model.generate(input=wav_path)
    if not result:
        return []

    text = result[0].get("text", "")
    timestamps = result[0].get("timestamp", [])
    if not text or not timestamps:
        return []

    # Aggregate character-level millisecond timestamps into sentence segments by punctuation
    puncs = set("。！？，；,.!?;")
    segments: List[Dict[str, Any]] = []
    chars = list(text)
    current_start = timestamps[0][0] / 1000.0
    current_text = ""

    # Align character list skipping non-timestamped punctuation tokens if lengths differ
    ts_idx = 0
    last_end_ms = timestamps[0][1]
    for i, ch in enumerate(chars):
        current_text += ch
        if ch not in puncs and ts_idx < len(timestamps):
            if current_text.strip() == ch:
                current_start = timestamps[ts_idx][0] / 1000.0
            last_end_ms = timestamps[ts_idx][1]
            ts_idx += 1

        if ch in puncs or i == len(chars) - 1:
            cleaned = current_text.strip()
            if cleaned:
                segments.append({
                    "start": round(current_start, 2),
                    "end": round(last_end_ms / 1000.0, 2),
                    "text": cleaned,
                })
            if ts_idx < len(timestamps):
                current_start = timestamps[ts_idx][0] / 1000.0
            current_text = ""

    return segments


def _transcribe_openai_api(
    wav_path: str,
    model: Optional[str] = None,
    language: str = "zh",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Cloud ASR via OpenAI-compatible `/v1/audio/transcriptions` multipart upload.
    Required env vars when switching from local ASR to cloud ASR:
      - ASR_API_KEY (or OPENAI_API_KEY)
      - ASR_BASE_URL (default: https://api.openai.com/v1; e.g. https://api.siliconflow.cn/v1)
      - ASR_MODEL (default: whisper-1; e.g. FunAudioLLM/SenseVoiceSmall)
    """
    key = api_key or os.environ.get("ASR_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError(
            "Cloud ASR requires ASR_API_KEY (or OPENAI_API_KEY). "
            "Fill in .env: ASR_BASE_URL (e.g. https://api.siliconflow.cn/v1 or https://api.openai.com/v1), "
            "ASR_MODEL (e.g. FunAudioLLM/SenseVoiceSmall or whisper-1), and ASR_API_KEY=sk-xxx."
        )

    url_root = (
        base_url
        or os.environ.get("ASR_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or "https://api.openai.com/v1"
    ).rstrip("/")
    endpoint = f"{url_root}/audio/transcriptions"

    eff_model = model if (model and "@" not in model) else None
    eff_model = eff_model or os.environ.get("ASR_MODEL") or "whisper-1"

    boundary = f"----CineVlogBoundary{uuid.uuid4().hex}"
    with open(wav_path, "rb") as f:
        wav_bytes = f.read()

    parts: List[bytes] = []
    for field_name, field_val in (("model", eff_model), ("language", language), ("response_format", "verbose_json")):
        parts.append(f"--{boundary}\r\n".encode("utf-8"))
        parts.append(f'Content-Disposition: form-data; name="{field_name}"\r\n\r\n{field_val}\r\n'.encode("utf-8"))

    parts.append(f"--{boundary}\r\n".encode("utf-8"))
    parts.append(b'Content-Disposition: form-data; name="file"; filename="audio.wav"\r\n')
    parts.append(b"Content-Type: audio/wav\r\n\r\n")
    parts.append(wav_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "segments" in data and isinstance(data["segments"], list):
        return [
            {
                "start": round(float(s.get("start", 0.0)), 2),
                "end": round(float(s.get("end", 0.0)), 2),
                "text": str(s.get("text", "")).strip(),
            }
            for s in data["segments"]
            if str(s.get("text", "")).strip()
        ]
    txt = str(data.get("text", "")).strip()
    return [{"start": 0.0, "end": 5.0, "text": txt}] if txt else []


def transcribe_media(
    media_path: str,
    backend: str = "auto",
    model: str = "whisper-large-v3-turbo@ggml",
    language: str = "zh",
) -> List[Dict[str, Any]]:
    """
    Transcribe speech in a video/audio file into timestamped sentence segments.
    """
    chosen = backend.lower().strip()
    if chosen == "auto":
        avail = detect_available_backends()
        if avail["baocut_cli"]:
            chosen = "baocut"
        elif avail["funasr_python"]:
            chosen = "funasr"
        elif avail["whisper_python"]:
            chosen = "whisper"
        elif avail["asr_api_key_set"]:
            chosen = "openai"
        else:
            raise RuntimeError(
                "No ASR backend configured.\n"
                "  [Local Option] Install FunASR (`pip install funasr modelscope torchaudio`), Whisper (`pip install openai-whisper`), or BaoCut (`whisper-large-v3-turbo@ggml`).\n"
                "  [Cloud Option] Set ASR_BASE_URL, ASR_MODEL (e.g. FunAudioLLM/SenseVoiceSmall or whisper-1), and ASR_API_KEY in .env."
            )

    with tempfile.TemporaryDirectory(prefix="cinevlog_asr_") as tmp_dir:
        wav_path = os.path.join(tmp_dir, "audio_16k.wav")
        extract_16k_mono_wav(media_path, wav_path)

        if chosen == "baocut":
            return _transcribe_baocut(wav_path, model=model, language=language)
        elif chosen == "funasr":
            return _transcribe_funasr(wav_path)
        elif chosen == "whisper":
            return _transcribe_whisper_python(wav_path, model_name=model, language=language)
        elif chosen in ("openai", "openai-api", "cloud", "api"):
            return _transcribe_openai_api(wav_path, model=model, language=language)
        else:
            raise ValueError(f"Unknown ASR backend: {backend}")
