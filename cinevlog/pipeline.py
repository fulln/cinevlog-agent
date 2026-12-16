"""
Audio-Driven VO-Synced & Beat-Locked EDL Rendering Pipeline:
1. Synthesize (or reuse cached) Voiceover WAVs via any configured TTS backend
2. Automatically snap single-shot or multi-shot scene durations to musical beats (e.g. 0.5s @ 120 BPM)
   while guaranteeing `scene_duration >= vo_duration + breathing_margin` so narration is never clipped
3. Render every stabilized + kinetic-HUD shot segment
4. Concatenate segments, synthesize/load BGM, apply 3-track dynamic ducking mix
   (ambient audio + frame-accurate auto-ducked BGM + EQ/compressed voiceover + limiter),
   and attach optional custom Magazine Cover (`attached_pic`).
"""

import hashlib
import json
import math
import os
import subprocess
from typing import Any, Dict, List, Optional
import numpy as np

from .cv_engine import fmt_mmss
from .models.music import generate_music_track
from .models.tts import get_audio_duration, synthesize_speech
from .typography import render_cinematic_segment


def snap_to_beat(duration_sec: float, bpm: float = 120.0, min_sec: float = 2.0) -> float:
    """Snap a duration upward to an exact beat multiple (e.g. 0.5s at 120 BPM)."""
    bpm = float(bpm)
    duration_sec = float(duration_sec)
    min_sec = float(min_sec)
    if not np.isfinite(bpm) or bpm <= 0:
        raise ValueError(f"bpm must be positive and finite, got {bpm!r}")
    if not np.isfinite(duration_sec) or not np.isfinite(min_sec) or min_sec < 0:
        raise ValueError("duration_sec and min_sec must be finite; min_sec cannot be negative")
    beat_unit = 60.0 / bpm
    val = max(min_sec, duration_sec)
    steps = int(np.ceil((val - 1e-6) / beat_unit))
    return round(steps * beat_unit, 3)


def _build_vo_timeline(
    shots: List[Dict[str, Any]],
    vo_durs: Dict[str, float],
    vo_wavs: Dict[str, str],
    start_offset_sec: float = 0.15,
) -> List[Dict[str, Any]]:
    """Place each voice block once, preserving intentional repeats without groups."""
    timeline: List[Dict[str, Any]] = []
    active_group = None
    active_vo_id = None
    cur_t = 0.0

    for idx, shot in enumerate(shots):
        group_id = shot.get("vo_group")
        vo_id = shot.get("vo")
        if group_id:
            if group_id != active_group:
                active_group = group_id
                active_vo_id = None
            if active_vo_id is None and vo_id in vo_wavs:
                timeline.append({
                    "id": vo_id,
                    "start_sec": round(cur_t + start_offset_sec, 2),
                    "duration": vo_durs[vo_id],
                    "wav": vo_wavs[vo_id],
                })
                active_vo_id = vo_id
        else:
            active_group = None
            active_vo_id = None
            if vo_id in vo_wavs:
                timeline.append({
                    "id": vo_id,
                    "start_sec": round(cur_t + start_offset_sec, 2),
                    "duration": vo_durs[vo_id],
                    "wav": vo_wavs[vo_id],
                })
        cur_t += float(shot.get("dur", 3.0))

    return timeline


def render_edl_project(
    edl_data: Dict[str, Any],
    workspace_dir: str,
    out_mp4: str,
    roadmap_path: Optional[str] = None,
    tts_backend: str = "auto",
    bgm_backend: str = "procedural",
    cover_jpg: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute a complete declarative EDL JSON project into a finished cinematic MP4.

    Expected `edl_data` schema:
    {
      "title": "Episode 01",
      "geo_prefix": "SAIGON 10.82°N",
      "bpm": 120.0,
      "bgm_style": "tropical_120bpm",
      "bgm_wav": null,                 # Optional path to existing BGM wav
      "width": 1920,
      "height": 1080,
      "fps": 30,
      "stabilize": true,
      "tts": {
        "backend": "auto",
        "model": "qwen3-tts-1.7b-customvoice@audio-cpp-q8",
        "voice": "Ryan",
        "language": "zh",
        "instructions": "..."
      },
      "vo_blocks": [
        {"id": "vo_01", "text": "...", "wav": null}
      ],
      "shots": [
        {
          "video": "path/to/clip.mp4", # Or "cid": "DJI_0775" resolved via roadmap.json
          "start": 18.0,
          "dur": 3.5,                  # Minimum/default shot duration
          "vo": "vo_01",               # Optional VO id; consecutive shots in same vo_group auto-expand to cover VO!
          "vo_group": "g1",            # Optional group id sharing one VO across multiple shots
          "tag": "11:21 AM · 粉红教堂",
          "sub": "中文电影字幕",
          "en": "English documentary subtitle",
          "chap": ["章节主标题", "English Subtitle", "CHAPTER 01"],
          "flash": true,
          "punch": false,
          "speed": 1.0
        }
      ]
    }
    """
    workspace_abs = os.path.abspath(workspace_dir)
    out_abs = os.path.abspath(out_mp4)
    os.makedirs(workspace_abs, exist_ok=True)
    os.makedirs(os.path.dirname(out_abs) or ".", exist_ok=True)

    temp_dir = os.path.join(workspace_abs, "_temp_render")
    vo_dir = os.path.join(workspace_abs, "_vo_cache")
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(vo_dir, exist_ok=True)

    # Optional clip lookup from roadmap.json
    clips_by_id: Dict[str, Dict[str, Any]] = {}
    if roadmap_path and os.path.isfile(roadmap_path):
        with open(roadmap_path, "r", encoding="utf-8") as f:
            rm = json.load(f)
        for d in rm.get("days", []):
            for c in d.get("clips", []):
                clip_id = c.get("id")
                if not clip_id:
                    raise ValueError("Roadmap clip is missing an id.")
                if clip_id in clips_by_id:
                    raise ValueError(f"Roadmap contains duplicate clip id: {clip_id}")
                clips_by_id[clip_id] = c

    bgm_style = str(edl_data.get("bgm_style", "tropical_120bpm"))
    default_bpm = 96.0 if any(token in bgm_style.lower() for token in ("lofi", "96", "chill")) else 120.0
    bpm = float(edl_data.get("bpm", default_bpm))
    if not math.isfinite(bpm) or bpm <= 0:
        raise ValueError(f"EDL bpm must be positive and finite, got {bpm!r}")
    geo_prefix = str(edl_data.get("geo_prefix", "CINEVLOG 4K"))
    width = int(edl_data.get("width", 1920))
    height = int(edl_data.get("height", 1080))
    fps = int(edl_data.get("fps", 30))
    stabilize = bool(edl_data.get("stabilize", True))

    tts_cfg = edl_data.get("tts", {})
    eff_tts_backend = tts_cfg.get("backend", tts_backend)
    vo_blocks = edl_data.get("vo_blocks", [])

    # 1. Synthesize or load Voiceover blocks
    vo_durs: Dict[str, float] = {}
    vo_wavs: Dict[str, str] = {}
    for vb in vo_blocks:
        vid = vb["id"]
        preset_wav = vb.get("wav")
        if preset_wav:
            target_wav = os.path.abspath(os.path.join(workspace_abs, preset_wav))
        else:
            cache_name = str(vid)
            if not cache_name or cache_name in {".", ".."} or any(
                not (ch.isalnum() or ch in "._-") for ch in cache_name
            ):
                cache_name = hashlib.sha256(cache_name.encode("utf-8")).hexdigest()[:24]
            target_wav = os.path.join(vo_dir, f"{cache_name}.wav")
        try:
            if preset_wav and os.path.isfile(target_wav):
                info = {
                    "wav": target_wav,
                    "duration": get_audio_duration(target_wav),
                    "backend": "file",
                }
            else:
                info = synthesize_speech(
                    text=vb["text"],
                    out_wav=target_wav,
                    backend=eff_tts_backend,
                    model=tts_cfg.get("model", "qwen3-tts-1.7b-customvoice@audio-cpp-q8"),
                    voice=tts_cfg.get("voice", "Ryan"),
                    language=tts_cfg.get("language", "zh"),
                    instructions=tts_cfg.get("instructions"),
                )
        except Exception as exc:
            if str(eff_tts_backend).lower().strip() != "auto":
                raise
            print(f"[VO] {vid}: unavailable ({exc}); continuing without this voiceover.")
            continue
        vo_durs[vid] = float(info["duration"])
        vo_wavs[vid] = info["wav"]
        print(f"[VO] {vid}: {vo_durs[vid]:.2f}s ({info['backend']}) - {vb['text']}")

    shots: List[Dict[str, Any]] = [dict(s) for s in edl_data.get("shots", [])]
    if not shots:
        raise ValueError("EDL contains no shots.")

    # 2. VO-Synced Beat-Snap Duration Planning:
    # Group shots by `vo_group` (or each shot with `vo` starts a group until next `vo` if `vo_group` is omitted)
    groups: Dict[str, List[int]] = {}
    for idx, s in enumerate(shots):
        grp = s.get("vo_group")
        if grp:
            groups.setdefault(grp, []).append(idx)
        elif s.get("vo"):
            groups.setdefault(f"_auto_{s['vo']}_{idx}", []).append(idx)

    for grp_key, indices in groups.items():
        vo_id = next((shots[i].get("vo") for i in indices if shots[i].get("vo")), None)
        if not vo_id or vo_id not in vo_durs:
            continue
        base_sum = sum(float(shots[i].get("dur", 3.0)) for i in indices)
        breathing = float(edl_data.get("vo_breathing_sec", 0.75))
        needed = snap_to_beat(max(base_sum, vo_durs[vo_id] + breathing), bpm=bpm, min_sec=2.0)
        if needed > base_sum:
            ratio = needed / max(0.1, base_sum)
            allocated = 0.0
            for pos, s_idx in enumerate(indices):
                if pos < len(indices) - 1:
                    d_i = round(float(shots[s_idx].get("dur", 3.0)) * ratio, 2)
                    shots[s_idx]["dur"] = d_i
                    allocated += d_i
                else:
                    shots[s_idx]["dur"] = round(max(0.5, needed - allocated), 2)

    # 3. Render every shot with OpenCV stabilization & kinetic magazine HUD
    seg_files: List[str] = []
    vo_timeline = _build_vo_timeline(shots, vo_durs, vo_wavs)
    scenes_summary: List[Dict[str, Any]] = []
    cur_t = 0.0

    for idx, item in enumerate(shots):
        video_src = item.get("video")
        cid = item.get("cid", f"SHOT_{idx+1:02d}")
        if not video_src and cid in clips_by_id:
            video_src = clips_by_id[cid]["sourceFile"]
        if not video_src:
            raise FileNotFoundError(f"Shot #{idx+1} ({cid}) missing 'video' path.")
        if not os.path.isabs(video_src):
            cand = os.path.join(workspace_abs, video_src)
            if os.path.exists(cand):
                video_src = cand

        dur = float(item.get("dur", 3.0))
        start_s = float(item.get("start", item.get("s", 0.0)))

        chap = tuple(item["chap"]) if item.get("chap") else None
        out_seg = os.path.join(temp_dir, f"seg_{idx:03d}.mp4")
        print(f"[{idx+1}/{len(shots)}] Rendering {cid} @ {fmt_mmss(start_s)} ({dur:.2f}s) -> t={cur_t:.2f}s")
        ok = render_cinematic_segment(
            video_path=video_src,
            start_sec=start_s,
            target_dur=dur,
            out_mp4=out_seg,
            tag_text=item.get("tag", ""),
            sub_text=item.get("sub", ""),
            en_sub_text=item.get("en", ""),
            chapter_info=chap,  # type: ignore
            geo_prefix=geo_prefix,
            speed_factor=float(item.get("speed", 1.0)),
            white_flash=bool(item.get("flash", False)),
            punch_in=bool(item.get("punch", False)),
            stabilize=bool(item.get("stabilize", stabilize)),
            width=width,
            height=height,
            fps=fps,
        )
        if not ok:
            raise RuntimeError(f"Failed to decode/render shot #{idx+1}: {video_src}")

        seg_files.append(out_seg)
        scenes_summary.append({
            "order": idx + 1,
            "clipId": cid,
            "timeRange": f"{fmt_mmss(start_s)} - {fmt_mmss(start_s + dur)} ({dur:.1f}s)",
            "tag": item.get("tag", ""),
            "subtitle": item.get("sub", ""),
        })
        cur_t += dur

    total_dur = round(cur_t, 2)

    # 4. Concatenate segments
    concat_txt = os.path.join(temp_dir, "concat_list.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for sf in seg_files:
            safe_p = sf.replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{safe_p}'\n")

    joined_mp4 = os.path.join(temp_dir, "joined_no_bgm.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", joined_mp4],
        check=True,
    )

    # 5. Prepare BGM track
    bgm_wav = edl_data.get("bgm_wav")
    if bgm_wav and not os.path.isabs(bgm_wav):
        bgm_wav = os.path.join(workspace_abs, bgm_wav)
    if not bgm_wav or not os.path.isfile(bgm_wav):
        bgm_wav = os.path.join(temp_dir, "generated_bgm.wav")
        generate_music_track(
            out_wav=bgm_wav,
            duration_sec=total_dur + 4.0,
            backend=edl_data.get("bgm_backend", bgm_backend),
            style=bgm_style,
            bpm=bpm,
        )

    # 6. Master Audio Mix (with optional 3-track VO Auto-Ducking)
    mixed_mp4 = os.path.join(temp_dir, "master_mixed.mp4")
    fade_out_v = max(0.2, total_dur - 1.0)
    fade_out_a = max(0.2, total_dur - 1.5)

    if vo_timeline:
        vo_inputs: List[str] = []
        delay_filters: List[str] = []
        mix_labels: List[str] = []
        duck_terms: List[str] = []

        for i, vt in enumerate(vo_timeline):
            vo_inputs.extend(["-i", vt["wav"]])
            s = vt["start_sec"]
            e = s + vt["duration"]
            delay_ms = int(round(s * 1000))
            delay_filters.append(
                f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=1.75,adelay={delay_ms}|{delay_ms}[vo{i}]"
            )
            mix_labels.append(f"[vo{i}]")
            duck_terms.append(f"between(t,{max(0.0, s-0.12):.2f},{e+0.18:.2f})")

        full_vo_wav = os.path.join(temp_dir, "full_vo_master.wav")
        vo_filter = (
            ";".join(delay_filters)
            + f";{''.join(mix_labels)}amix=inputs={len(vo_timeline)}:normalize=0,apad,atrim=0:{total_dur:.2f}[vo_master]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                *vo_inputs,
                "-filter_complex", vo_filter,
                "-map", "[vo_master]",
                "-ar", "44100", "-ac", "2",
                full_vo_wav,
            ],
            check=True,
        )

        is_speaking_expr = "+".join(duck_terms)
        bgm_vol_expr = f"if(gt({is_speaking_expr},0), 0.16, 0.48)"

        cmd_final = [
            "ffmpeg", "-y", "-v", "error",
            "-i", joined_mp4,
            "-i", bgm_wav,
            "-i", full_vo_wav,
            "-filter_complex",
            f"[0:v]eq=saturation=1.12:contrast=1.04:brightness=0.01,fade=t=in:st=0:d=0.4,fade=t=out:st={fade_out_v:.2f}:d=1.0[vout];"
            f"[0:a]volume=0.35[orig];"
            f"[1:a]volume='{bgm_vol_expr}':eval=frame,afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_a:.2f}:d=1.5[bgm_ducked];"
            f"[2:a]highpass=f=85,acompressor=threshold=-18dB:ratio=3.5:makeup=6dB,volume=1.35[vo_clean];"
            f"[orig][bgm_ducked][vo_clean]amix=inputs=3:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.96[aout]",
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total_dur:.2f}",
            "-movflags", "+faststart",
            mixed_mp4,
        ]
    else:
        cmd_final = [
            "ffmpeg", "-y", "-v", "error",
            "-i", joined_mp4,
            "-i", bgm_wav,
            "-filter_complex",
            f"[0:v]eq=saturation=1.12:contrast=1.04:brightness=0.01,fade=t=in:st=0:d=0.4,fade=t=out:st={fade_out_v:.2f}:d=1.0[vout];"
            f"[0:a]volume=0.55[orig];"
            f"[1:a]volume=0.65,afade=t=in:st=0:d=0.5,afade=t=out:st={fade_out_a:.2f}:d=1.5[bgm];"
            f"[orig][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.96[aout]",
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total_dur:.2f}",
            "-movflags", "+faststart",
            mixed_mp4,
        ]

    subprocess.run(cmd_final, check=True)

    # 7. Embed optional custom cover picture
    eff_cover = cover_jpg or edl_data.get("cover_jpg")
    if eff_cover and not os.path.isabs(eff_cover):
        eff_cover = os.path.join(workspace_abs, eff_cover)

    if eff_cover and os.path.isfile(eff_cover):
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", mixed_mp4, "-i", eff_cover,
                "-map", "0", "-map", "1",
                "-c", "copy", "-c:v:1", "mjpeg", "-disposition:v:1", "attached_pic",
                "-movflags", "+faststart",
                out_abs,
            ],
            check=True,
        )
    else:
        import shutil
        shutil.copy2(mixed_mp4, out_abs)

    print(f"[Done] Rendered Cinematic Vlog ({total_dur:.2f}s) -> {out_abs}")
    return {
        "output_mp4": out_abs,
        "duration_sec": total_dur,
        "shot_count": len(shots),
        "vo_count": len(vo_timeline),
        "scenes": scenes_summary,
    }
