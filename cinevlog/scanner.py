"""
Universal Raw Footage Scanner & Day-by-Day Storyboard Initializer.
Supports DJI (Osmo Pocket / Action / Mavic), GoPro, Insta360, iPhone, and generic MP4/MOV clips:
- Extracts shooting date & time from filename patterns or ffprobe metadata / filesystem mtime
- Generates 480p JPEG thumbnails via FFmpeg
- Outputs a structured `roadmap.json` ready for the Web Storyboard Studio or AI Agent editing.
"""

from datetime import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple


VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv"}

FILENAME_PATTERNS = [
    # DJI: DJI_20261030112101_0775_D.MP4
    re.compile(r"DJI_(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})_(\d+)"),
    # Android / Action Cam: VID_20261030_112101.mp4 or PXL_20261030_112101
    re.compile(r"(?:VID|PXL|IMG|MOV)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})"),
    # Generic 14-digit timestamp: 20261030112101
    re.compile(r"(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})"),
]


def probe_video_meta(filepath: str) -> Tuple[float, Optional[str]]:
    """Return (duration_sec, creation_time_iso) via ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-print_format", "json",
        "-show_format",
        filepath,
    ]
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.PIPE).decode("utf-8", errors="replace")
        data = json.loads(out)
        fmt = data.get("format", {})
        dur = round(float(fmt.get("duration", 0.0)), 1)
        ctime = fmt.get("tags", {}).get("creation_time")
        return dur, ctime
    except (OSError, subprocess.CalledProcessError, ValueError, TypeError, KeyError) as exc:
        details = getattr(exc, "stderr", b"")
        if isinstance(details, bytes):
            details = details.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Could not probe video metadata for {filepath}: {details or exc}") from exc


def extract_timestamp_and_id(filepath: str, idx: int, creation_time: Optional[str]) -> Tuple[str, str, str]:
    """Return (date_yyyy_mm_dd, datetime_display, short_clip_id)."""
    fname = os.path.basename(filepath)
    stem = os.path.splitext(fname)[0]

    for pat in FILENAME_PATTERNS:
        m = pat.search(fname)
        if m:
            groups = m.groups()
            yyyy, mm, dd, hh, mn, ss = groups[:6]
            date_iso = f"{yyyy}-{mm}-{dd}"
            dt_str = f"{yyyy}-{mm}-{dd} {hh}:{mn}:{ss}"
            clip_id = f"CLIP_{groups[6]}" if len(groups) >= 7 else f"CLIP_{idx:03d}"
            return date_iso, dt_str, clip_id

    if creation_time:
        try:
            clean = creation_time.replace("Z", "+00:00")
            dt = datetime.fromisoformat(clean)
            return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%d %H:%M:%S"), f"CLIP_{idx:03d}_{stem[:10]}"
        except Exception:
            pass

    dt = datetime.fromtimestamp(os.path.getmtime(filepath))
    return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m-%d %H:%M:%S"), f"CLIP_{idx:03d}_{stem[:10]}"


def make_thumbnail(filepath: str, thumb_dir: str, thumb_name: str, duration: float) -> str:
    out_path = os.path.join(thumb_dir, thumb_name)
    if os.path.isfile(out_path):
        return f"/thumbs/{thumb_name}"
    seek_sec = min(1.0, max(0.0, duration * 0.2))
    try:
        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{seek_sec:.2f}",
            "-i", filepath,
            "-frames:v", "1",
            "-vf", "scale=480:-2",
            "-q:v", "5",
            out_path,
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        if os.path.isfile(out_path):
            return f"/thumbs/{thumb_name}"
    except Exception:
        pass
    return ""


def scan_footage_directory(
    footage_dir: str,
    workspace_dir: str,
    project_name: str = "CineVlog_Project",
) -> Dict[str, Any]:
    """
    Scan `footage_dir` for video clips, group chronologically by shooting date into Day 1..N,
    generate preview thumbnails in `<workspace_dir>/thumbs`, and write `<workspace_dir>/roadmap.json`.
    """
    ffprobe_path = shutil.which("ffprobe")
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffprobe_path or not ffmpeg_path:
        missing = [name for name, path in (("ffprobe", ffprobe_path), ("ffmpeg", ffmpeg_path)) if not path]
        raise RuntimeError(f"Required media tools are not on PATH: {', '.join(missing)}")
    footage_abs = os.path.abspath(footage_dir)
    workspace_abs = os.path.abspath(workspace_dir)
    thumb_dir = os.path.join(workspace_abs, "thumbs")
    roadmap_file = os.path.join(workspace_abs, "roadmap.json")
    os.makedirs(workspace_abs, exist_ok=True)
    os.makedirs(thumb_dir, exist_ok=True)

    old_by_source: Dict[str, Dict[str, Any]] = {}
    old_by_name: Dict[str, Dict[str, Any]] = {}
    old_day_fields: Dict[str, Dict[str, Any]] = {}
    reserved_ids: set[str] = set()
    if os.path.isfile(roadmap_file):
        try:
            with open(roadmap_file, "r", encoding="utf-8") as f:
                previous = json.load(f)
            for day in previous.get("days", []):
                if not isinstance(day, dict):
                    continue
                date_key = str(day.get("date", ""))
                if date_key:
                    old_day_fields[date_key] = {
                        key: day[key]
                        for key in ("title", "summary", "scenes", "outputVideo")
                        if key in day
                    }
                for old_clip in day.get("clips", []):
                    if not isinstance(old_clip, dict):
                        continue
                    old_id = old_clip.get("id")
                    if isinstance(old_id, str) and old_id:
                        reserved_ids.add(old_id)
                    source = old_clip.get("sourceFile")
                    if isinstance(source, str) and source:
                        old_by_source[os.path.normcase(os.path.realpath(source))] = old_clip
                    name = old_clip.get("fileName")
                    if isinstance(name, str) and name:
                        old_by_name[name] = old_clip
        except (OSError, ValueError, TypeError):
            pass

    files = sorted(os.listdir(footage_abs))
    by_date: Dict[str, List[Dict[str, Any]]] = {}
    used_ids: set[str] = set()

    def unique_id(candidate: str, source: str, preserve: bool = False) -> str:
        """Keep existing IDs reserved even if new footage sorts first."""
        if candidate not in used_ids and (preserve or candidate not in reserved_ids):
            used_ids.add(candidate)
            return candidate
        digest = hashlib.sha1(os.path.realpath(source).encode("utf-8")).hexdigest()[:10]
        unique = f"{candidate}_{digest}"
        suffix = 2
        while unique in used_ids or unique in reserved_ids:
            unique = f"{candidate}_{digest}_{suffix}"
            suffix += 1
        used_ids.add(unique)
        return unique

    clip_counter = 1
    for fname in files:
        ext = os.path.splitext(fname)[1].lower()
        if ext not in VIDEO_EXTS:
            continue
        full_path = os.path.join(footage_abs, fname)
        if not os.path.isfile(full_path):
            continue

        size_mb = round(os.path.getsize(full_path) / (1024 * 1024), 1)
        try:
            dur, ctime = probe_video_meta(full_path)
        except RuntimeError as exc:
            print(f"[Scan] Skipping unreadable video {fname}: {exc}")
            continue
        date_iso, dt_display, short_id = extract_timestamp_and_id(full_path, clip_counter, ctime)
        source_url = full_path.replace("\\", "/")
        old_clip = old_by_source.get(os.path.normcase(os.path.realpath(full_path))) or old_by_name.get(fname)
        old_id = old_clip.get("id") if old_clip else None
        if isinstance(old_id, str) and old_id:
            clip_id = unique_id(old_id, full_path, preserve=True)
        else:
            clip_id = unique_id(short_id, full_path)
        if re.fullmatch(r"[A-Za-z0-9._-]+", clip_id) and clip_id not in {".", ".."}:
            thumb_key = clip_id
        else:
            thumb_key = hashlib.sha1(os.path.realpath(full_path).encode("utf-8")).hexdigest()[:16]
        thumb_name = f"{thumb_key}_{date_iso}.jpg"
        thumb_url = make_thumbnail(full_path, thumb_dir, thumb_name, dur)

        clip_item = {
            "id": clip_id,
            "fileName": fname,
            "sourceFile": source_url,
            "shotTime": dt_display,
            "duration": dur,
            "sizeMB": size_mb,
            "thumb": thumb_url,
            "userDesc": old_clip.get("userDesc", "") if old_clip else "",
            "aiScenePlan": old_clip.get("aiScenePlan", "") if old_clip else "",
            "inPoint": old_clip.get("inPoint", "00:00") if old_clip else "00:00",
            "outPoint": old_clip.get("outPoint", f"{int(dur // 60):02d}:{int(dur % 60):02d}" if dur > 0 else "00:05") if old_clip else (f"{int(dur // 60):02d}:{int(dur % 60):02d}" if dur > 0 else "00:05"),
            "keep": old_clip.get("keep", True) if old_clip else True,
        }
        by_date.setdefault(date_iso, []).append(clip_item)
        clip_counter += 1

    days_list: List[Dict[str, Any]] = []
    for day_idx, date_iso in enumerate(sorted(by_date.keys()), start=1):
        day_clips = sorted(by_date[date_iso], key=lambda x: x["shotTime"])
        day_item = {
            "day": day_idx,
            "date": date_iso,
            "title": f"Day {day_idx} · {date_iso} 素材库",
            "summary": "请为下方实拍片段填写简单描述或出入点，随后交由 AI 或 EDL 渲染器自动成片",
            "clips": day_clips,
            "scenes": [],
        }
        day_item.update(old_day_fields.get(date_iso, {}))
        days_list.append(day_item)

    roadmap = {
        "project": project_name,
        "workspace": workspace_abs.replace("\\", "/"),
        "repoDir": footage_abs.replace("\\", "/"),
        "days": days_list,
    }

    encoded = json.dumps(roadmap, ensure_ascii=False, indent=2).encode("utf-8")
    fd, temp_path = tempfile.mkstemp(prefix=".roadmap.", suffix=".tmp", dir=workspace_abs)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(encoded)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, roadmap_file)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    print(
        f"[Scan] Found {clip_counter - 1} clips across {len(days_list)} day(s). "
        f"Saved roadmap -> {roadmap_file}"
    )
    return roadmap
