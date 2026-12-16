"""
Zero-Annotation Automatic Vlog Director (`cinevlog auto`).
Turns an unannotated folder of raw MP4/MOV clips into a finished Cinematic Vlog with zero manual tagging:
1. Scans raw clips chronologically & extracts timestamps
2. Runs OpenCV optical-flow & sharpness analysis to pick the steadiest highlight windows automatically
3. Optional AI Multimodal Understanding (if VLM / ASR available):
   - Extracts keyframes -> queries local Ollama (`qwen2.5vl:7b`) or cloud OpenAI-compatible VLM (`GLM-4.6V-Flash` / `Qwen-VL` / `GPT-4o`)
   - Transcribes on-camera speech via local ASR (`Whisper` / `FunASR` / `BaoCut`)
   - Automatically writes bilingual subtitles, chapter cards, and conversational voiceovers
4. Graceful Offline Fallback (`--mode broll` or when no VLM/TTS is configured):
   - Produces a pure offline 120 BPM beat-locked cinematic B-Roll montage with shooting-time Geo-Stamps,
     OpenCV stabilization, 2.35:1 letterbox, and procedural Tropical House / Lo-Fi BGM!
"""

from datetime import datetime
import json
import os
from typing import Any, Dict, List, Optional

from .covers import build_magazine_cover, build_triptych_cover, extract_hd_frame
from .cv_engine import select_best_subwindows
from .models.asr import transcribe_media
from .models.vision import analyze_video_frames_vlm
from .pipeline import render_edl_project, snap_to_beat
from .scanner import scan_footage_directory


def _format_clock_tag(shot_time_str: str, label: str) -> str:
    """Convert '2026-10-30 08:35:12' + label into '08:35 AM · <label>'."""
    try:
        dt = datetime.strptime(shot_time_str.strip(), "%Y-%m-%d %H:%M:%S")
        clock = dt.strftime("%I:%M %p")
        return f"{clock} · {label}"
    except Exception:
        return label


def build_zero_annotation_edl(
    roadmap: Dict[str, Any],
    day: int = 1,
    mode: str = "auto",
    bpm: Optional[float] = None,
    bgm_style: str = "tropical_120bpm",
    shot_dur: float = 3.0,
    enable_vo: bool = True,
    geo_prefix: str = "CINEVLOG 4K",
    episode_title: str = "光影漫游记",
) -> Dict[str, Any]:
    """
    Build a complete `edl.json` automatically from unannotated clips in `roadmap`.
    `mode`:
      - 'auto': Try VLM + ASR understanding first; gracefully fall back to offline CV beat-cut if unavailable
      - 'ai': Require VLM understanding for subtitles & voiceover generation
      - 'broll': 100% offline zero-model-weight CV stabilization + beat-locked B-Roll montage
    """
    days = roadmap.get("days", [])
    if not days:
        raise ValueError("No video clips found in roadmap.")

    day_obj = next((d for d in days if d.get("day") == day), None)
    if day_obj is None:
        raise ValueError(f"Day {day} was not found in the roadmap.")
    clips = [c for c in day_obj.get("clips", []) if c.get("keep", True)]
    if not clips:
        raise ValueError(f"Day {day} has no active clips.")

    style_bpm = 96.0 if any(token in bgm_style.lower() for token in ("lofi", "96", "chill")) else 120.0
    effective_bpm = style_bpm if bpm is None else float(bpm)
    beat_shot_dur = snap_to_beat(shot_dur, bpm=effective_bpm, min_sec=1.5)
    analyzed_items: List[Dict[str, Any]] = []

    use_vlm = mode in ("auto", "ai")

    for idx, clip in enumerate(clips, start=1):
        cid = clip["id"]
        src = clip["sourceFile"]
        dur = max(1.0, float(clip.get("duration", beat_shot_dur)))

        # 1. OpenCV non-shake highlight window selection across full clip
        segs = select_best_subwindows(src, 0.0, dur, target_dur=beat_shot_dur, num_segments=1)
        best = segs[0]

        desc_cn = (clip.get("userDesc") or "").strip()
        shot_type = ""
        mood = ""

        # 2. Zero-annotation VLM visual understanding (cloud VLM or local Ollama Qwen2.5-VL)
        if not desc_cn and use_vlm:
            try:
                vlm_res = analyze_video_frames_vlm(src, dur)
                if vlm_res:
                    mid = vlm_res[len(vlm_res) // 2]
                    desc_cn = str(mid.get("description", "")).strip()
                    shot_type = str(mid.get("shot_type", "")).strip()
                    mood = str(mid.get("mood", "")).strip()
            except Exception as exc:
                if mode == "ai":
                    raise
                if idx == 1:
                    print(f"[Auto-Director] VLM unavailable ({exc}); switching to offline CV B-Roll mode.")
                use_vlm = False

        # 3. Optional ASR speech snippet fallback. ASR remains independent
        # from VLM availability so an unavailable vision service does not
        # suppress a locally available transcription backend.
        asr_line = ""
        if not desc_cn and mode in ("auto", "ai"):
            try:
                asr_segs = transcribe_media(src)
                if asr_segs:
                    asr_line = asr_segs[0].get("text", "").strip()
            except Exception as exc:
                if idx == 1:
                    print(f"[Auto-Director] ASR unavailable ({exc}); continuing without transcript.")

        analyzed_items.append({
            "idx": idx,
            "clip": clip,
            "start": best["start"],
            "score": best["score"],
            "desc_cn": desc_cn or asr_line,
            "shot_type": shot_type,
            "mood": mood,
        })

    vo_blocks: List[Dict[str, Any]] = []
    shots: List[Dict[str, Any]] = []

    # Optional cold-open fast 1.0s highlight montage if we have >= 4 clips
    if len(analyzed_items) >= 4:
        top_highlights = sorted(analyzed_items, key=lambda x: x["score"], reverse=True)[:4]
        top_highlights.sort(key=lambda x: x["idx"])
        for h_i, h_item in enumerate(top_highlights):
            c = h_item["clip"]
            shots.append({
                "cid": c["id"],
                "video": c["sourceFile"],
                "start": h_item["start"],
                "dur": snap_to_beat(1.0, bpm=effective_bpm, min_sec=1.0),
                "tag": f"HIGHLIGHT · 镜头 {h_i + 1:02d}",
                "sub": h_item["desc_cn"][:26] if h_item["desc_cn"] else f"{episode_title} · 高光时刻",
                "en": "HIGHLIGHT MONTAGE · 4K CINEMATIC CUT",
                "chap": (
                    [episode_title, "AI Auto-Edited Cinematic Vlog", f"DAY {day_obj.get('day', 1):02d} // HIGHLIGHTS"]
                    if h_i == 0
                    else None
                ),
                "flash": h_i in (0, 2),
                "punch": True,
                "speed": 1.0,
            })

    # Main chronological timeline
    has_any_semantics = any(bool(x["desc_cn"]) for x in analyzed_items)
    for pos, item in enumerate(analyzed_items):
        c = item["clip"]
        desc = item["desc_cn"]
        short_loc = (item["mood"] or item["shot_type"] or f"SCENE {pos + 1:02d}")[:10]
        tag = _format_clock_tag(c.get("shotTime", ""), short_loc)

        chap = None
        if pos == 0 and len(analyzed_items) < 4:
            chap = [episode_title, f"Day {day_obj.get('day', 1)} Travelogue", f"CHAPTER 01 // {day_obj.get('date', 'JOURNEY')}"]
        elif pos > 0 and pos % 5 == 0:
            act_no = pos // 5 + 1
            chap = [f"第 {act_no} 幕 · 旅途掠影", f"Chapter {act_no:02d} · On The Road", f"CHAPTER {act_no:02d} // JOURNEY"]

        vo_id: Optional[str] = None
        vo_group: Optional[str] = None
        if has_any_semantics and enable_vo and mode != "broll" and desc:
            vo_id = f"auto_vo_{pos + 1:02d}"
            vo_group = f"auto_grp_{pos + 1:02d}"
            vo_blocks.append({"id": vo_id, "text": desc})

        shots.append({
            "cid": c["id"],
            "video": c["sourceFile"],
            "start": item["start"],
            "dur": beat_shot_dur,
            "vo": vo_id,
            "vo_group": vo_group,
            "tag": tag,
            "sub": desc[:34] if desc else "",
            "en": f"SHOT {pos + 1:02d} // {c.get('shotTime', '')}" if desc else "",
            "chap": chap,
            "flash": (pos == 0 or chap is not None),
            "punch": (pos % 2 == 1),
            "speed": 1.0,
        })

    return {
        "title": f"{episode_title} - Day {day_obj.get('day', 1)}",
        "geo_prefix": geo_prefix,
        "bpm": effective_bpm,
        "bgm_style": bgm_style,
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "stabilize": True,
        "vo_blocks": vo_blocks,
        "shots": shots,
    }


def run_zero_annotation_pipeline(
    footage_dir: str,
    workspace_dir: str,
    out_mp4: str,
    day: int = 1,
    mode: str = "auto",
    bpm: Optional[float] = None,
    bgm_style: str = "tropical_120bpm",
    shot_dur: float = 3.0,
    enable_vo: bool = True,
    cover_style: str = "magazine",
    title: str = "光影漫游记",
    geo_prefix: str = "CINEVLOG 4K",
    tts_backend: str = "auto",
    bgm_backend: str = "procedural",
) -> Dict[str, Any]:
    """
    One-command zero-annotation end-to-end Vlog production:
    raw folder -> scan -> CV best-window + optional VLM/ASR -> auto cover -> stabilized beat-synced MP4.
    """
    workspace_abs = os.path.abspath(workspace_dir)
    os.makedirs(workspace_abs, exist_ok=True)

    roadmap = scan_footage_directory(footage_dir=footage_dir, workspace_dir=workspace_abs, project_name=title)
    edl = build_zero_annotation_edl(
        roadmap=roadmap,
        day=day,
        mode=mode,
        bpm=bpm,
        bgm_style=bgm_style,
        shot_dur=shot_dur,
        enable_vo=enable_vo,
        geo_prefix=geo_prefix,
        episode_title=title,
    )

    edl_path = os.path.join(workspace_abs, f"auto_edl_day{day}.json")
    with open(edl_path, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print(f"[Auto-Director] Generated zero-annotation EDL -> {edl_path}")

    # Optional cover generation ('magazine' | 'triptych' | 'none')
    cover_jpg: Optional[str] = None
    c_style = (cover_style or "magazine").lower().strip()
    if c_style != "none":
        cover_jpg = os.path.splitext(os.path.abspath(out_mp4))[0] + "_Cover.jpg"
        shots_list = edl["shots"]
        if c_style == "triptych" and len(shots_list) >= 3:
            s0, s1, s2 = shots_list[0], shots_list[len(shots_list) // 2], shots_list[-1]
            t0, t1, t2 = cover_jpg + ".0.jpg", cover_jpg + ".1.jpg", cover_jpg + ".2.jpg"
            im0 = extract_hd_frame(s0["video"], float(s0["start"]), t0)
            im1 = extract_hd_frame(s1["video"], float(s1["start"]), t1)
            im2 = extract_hd_frame(s2["video"], float(s2["start"]), t2)
            build_triptych_cover(
                img_left=im0,
                img_top_right=im1,
                img_bot_right=im2,
                out_path=cover_jpg,
                badge_str=f"DAY {day:02d} · AUTO 4K",
                main_title=title[:6],
                sub_hook="AI 零标记自动选片 · 光流防抖 · 节拍卡点成片",
                en_hook="Zero-Annotation AI Auto-Edited Cinematic Travelogue",
            )
            for tf in (t0, t1, t2):
                if os.path.exists(tf):
                    os.remove(tf)
        else:
            first_shot = shots_list[0]
            raw_bg = cover_jpg + ".raw.jpg"
            bg_img = extract_hd_frame(first_shot["video"], float(first_shot["start"]), raw_bg)
            build_magazine_cover(
                bg_img=bg_img,
                out_path=cover_jpg,
                badge_str=f"DAY {day:02d} · AUTO 4K",
                main_title=title[:6],
                sub_hook="AI 零标记自动选片 · 光流防抖 · 节拍卡点成片",
                en_hook="Zero-Annotation AI Auto-Edited Cinematic Travelogue",
            )
            if os.path.exists(raw_bg):
                os.remove(raw_bg)

    res = render_edl_project(
        edl_data=edl,
        workspace_dir=workspace_abs,
        out_mp4=out_mp4,
        roadmap_path=os.path.join(workspace_abs, "roadmap.json"),
        tts_backend=tts_backend,
        bgm_backend=bgm_backend,
        cover_jpg=cover_jpg,
    )
    res["cover_jpg"] = cover_jpg
    res["edl_json"] = edl_path
    return res
