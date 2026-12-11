"""
Unified AI Model Adapters for CineVlog-Agent:
- TTS (Voiceover synthesis: BaoCut Qwen3-TTS / Edge-TTS / OpenAI-compatible API)
- ASR (Speech transcription: BaoCut Whisper & MOSS / Python Whisper / FunASR / OpenAI API)
- Music (BGM synthesis: Procedural NumPy 120BPM & 96BPM / BaoCut YuE2-3B)
- Vision (Clip visual tagging via OpenAI-compatible VLM APIs)
"""

from .registry import (
    LOCAL_VS_CLOUD_GUIDE,
    MODEL_CATALOG,
    detect_available_backends,
    load_dotenv_if_present,
    resolve_baocut_bin,
)
from .tts import synthesize_speech
from .asr import transcribe_media
from .music import generate_music_track
from .vision import analyze_video_frames_vlm

__all__ = [
    "MODEL_CATALOG",
    "detect_available_backends",
    "resolve_baocut_bin",
    "synthesize_speech",
    "transcribe_media",
    "generate_music_track",
    "analyze_video_frames_vlm",
]
