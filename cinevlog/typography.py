"""
Cinematic Editorial Typography & Kinetic HUD Renderer:
- 2.35:1 Anamorphic Widescreen Letterbox Bars + Bottom Soft Gradient Scrim
- Top-Left Minimalist Editorial Geo-Stamp (Warm Gold Accent Bar + Tracked Metadata + Serif Location)
- Netflix / Documentary Bilingual Tracked Subtitles with Optical Drop Shadow
- Center Magazine Poster Chapter Title Cards with Smooth Float-Up Entrance
- Beat-Accurate White Flash & Spring Zoom Punch-In Effects
"""

import math
import os
import subprocess
from typing import Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .cv_engine import compute_stabilization_corrections, warp_stabilized_frame
from .fonts import load_editorial_font


def draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font,
    fill,
    tracking: int = 0,
    stroke_width: int = 0,
    stroke_fill=None,
) -> None:
    """Draw text with custom character letter-spacing (tracking) for cinematic editorial styling."""
    if tracking == 0:
        draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
        return
    cur_x = x
    for ch in text:
        draw.text((cur_x, y), ch, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
        bbox = draw.textbbox((0, 0), ch, font=font)
        cur_x += (bbox[2] - bbox[0]) + tracking


def measure_tracked_text(draw: ImageDraw.ImageDraw, text: str, font, tracking: int = 0) -> Tuple[int, int]:
    if not text:
        return 0, 0
    total_w = 0
    max_h = 0
    for i, ch in enumerate(text):
        bbox = draw.textbbox((0, 0), ch, font=font)
        total_w += bbox[2] - bbox[0]
        if i < len(text) - 1:
            total_w += tracking
        max_h = max(max_h, bbox[3] - bbox[1])
    return total_w, max_h


def render_cinematic_hud_layers(
    width: int,
    height: int,
    tag_text: str = "",
    sub_text: str = "",
    en_sub_text: str = "",
    chapter_info: Optional[Tuple[str, str, str]] = None,
    geo_prefix: str = "CINEVLOG 4K",
) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    """
    Pre-render 3 separate transparent RGBA layers for per-frame Remotion-style spring animation:
      1. top_hud_rgba: Top-left editorial magazine geo-stamp
      2. bottom_sub_rgba: Bottom bilingual documentary subtitle
      3. center_chap_rgba: Center editorial chapter poster card (optional)
    """
    # --- 1. Top-Left Editorial Magazine Geo-Stamp ---
    top_img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if tag_text:
        font_meta = load_editorial_font("meta", 17)
        font_loc = load_editorial_font("serif", 28, variation="SemiBold")

        parts = [p.strip() for p in tag_text.split("·")]
        if len(parts) >= 2:
            meta_str = f"{geo_prefix}  //  {parts[0]}"
            loc_str = " · ".join(parts[1:])
        else:
            meta_str = f"{geo_prefix}  //  TRAVELOGUE"
            loc_str = tag_text

        shadow_top = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow_top)
        x0, y0 = 72, 66
        sdraw.rectangle([x0, y0 + 2, x0 + 3, y0 + 58], fill=(0, 0, 0, 180))
        draw_tracked_text(sdraw, x0 + 18, y0, meta_str, font_meta, fill=(0, 0, 0, 200), tracking=3)
        draw_tracked_text(sdraw, x0 + 18, y0 + 24, loc_str, font_loc, fill=(0, 0, 0, 220), tracking=4)
        shadow_top = shadow_top.filter(ImageFilter.GaussianBlur(radius=5))
        top_img = Image.alpha_composite(top_img, shadow_top)

        tdraw = ImageDraw.Draw(top_img)
        tdraw.rectangle([x0, y0 + 2, x0 + 3, y0 + 58], fill=(245, 158, 11, 245))
        tdraw.ellipse([x0 + 18, y0 + 5, x0 + 26, y0 + 13], fill=(245, 158, 11, 255))
        draw_tracked_text(tdraw, x0 + 34, y0, meta_str, font_meta, fill=(226, 232, 240, 230), tracking=3)
        draw_tracked_text(tdraw, x0 + 18, y0 + 23, loc_str, font_loc, fill=(255, 255, 255, 250), tracking=4)

    # --- 2. Bottom Cinematic Bilingual Subtitle ---
    sub_img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if sub_text:
        font_cn = load_editorial_font("sans", 36, variation="Medium")
        font_en = load_editorial_font("italic", 20)

        sdraw = ImageDraw.Draw(sub_img)
        cn_w, cn_h = measure_tracked_text(sdraw, sub_text, font_cn, tracking=3)
        en_w, _ = measure_tracked_text(sdraw, en_sub_text, font_en, tracking=1) if en_sub_text else (0, 0)

        cx_cn = (width - cn_w) // 2
        cy_cn = height - 118
        cx_en = (width - en_w) // 2
        cy_en = cy_cn + cn_h + 10

        shadow_sub = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sh_draw = ImageDraw.Draw(shadow_sub)
        draw_tracked_text(
            sh_draw, cx_cn, cy_cn + 3, sub_text, font_cn,
            fill=(0, 0, 0, 235), tracking=3, stroke_width=4, stroke_fill=(0, 0, 0, 220),
        )
        if en_sub_text:
            draw_tracked_text(
                sh_draw, cx_en, cy_en + 2, en_sub_text, font_en,
                fill=(0, 0, 0, 220), tracking=1, stroke_width=3, stroke_fill=(0, 0, 0, 200),
            )
        shadow_sub = shadow_sub.filter(ImageFilter.GaussianBlur(radius=6))
        sub_img = Image.alpha_composite(sub_img, shadow_sub)

        sdraw = ImageDraw.Draw(sub_img)
        draw_tracked_text(
            sdraw, cx_cn, cy_cn, sub_text, font_cn,
            fill=(255, 255, 255, 252), tracking=3, stroke_width=1, stroke_fill=(15, 23, 42, 190),
        )
        if en_sub_text:
            draw_tracked_text(sdraw, cx_en, cy_en, en_sub_text, font_en, fill=(253, 230, 138, 235), tracking=1)

    # --- 3. Center Editorial Magazine Chapter Title Card ---
    chap_img = None
    if chapter_info and len(chapter_info) >= 3:
        chap_cn, chap_en, chap_num = chapter_info[0], chapter_info[1], chapter_info[2]
        chap_img = Image.new("RGBA", (width, height), (0, 0, 0, 0))

        font_num = load_editorial_font("meta", 20)
        font_big_cn = load_editorial_font("serif", 68, variation="Bold")
        font_big_en = load_editorial_font("italic", 28)

        sh_chap = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        cdraw_sh = ImageDraw.Draw(sh_chap)

        num_w, _ = measure_tracked_text(cdraw_sh, chap_num, font_num, tracking=8)
        cn_w, cn_h = measure_tracked_text(cdraw_sh, chap_cn, font_big_cn, tracking=14)
        en_w, _ = measure_tracked_text(cdraw_sh, chap_en, font_big_en, tracking=3)

        y_mid = height // 2 - 55
        draw_tracked_text(cdraw_sh, (width - num_w) // 2, y_mid - 38, chap_num, font_num, fill=(0, 0, 0, 220), tracking=8)
        draw_tracked_text(
            cdraw_sh, (width - cn_w) // 2, y_mid, chap_cn, font_big_cn,
            fill=(0, 0, 0, 240), tracking=14, stroke_width=6, stroke_fill=(0, 0, 0, 200),
        )
        draw_tracked_text(cdraw_sh, (width - en_w) // 2, y_mid + cn_h + 22, chap_en, font_big_en, fill=(0, 0, 0, 220), tracking=3)
        sh_chap = sh_chap.filter(ImageFilter.GaussianBlur(radius=10))
        chap_img = Image.alpha_composite(chap_img, sh_chap)

        cdraw = ImageDraw.Draw(chap_img)
        nx = (width - num_w) // 2
        cdraw.line([(nx - 70, y_mid - 27), (nx - 16, y_mid - 27)], fill=(245, 158, 11, 230), width=2)
        cdraw.line([(nx + num_w + 16, y_mid - 27), (nx + num_w + 70, y_mid - 27)], fill=(245, 158, 11, 230), width=2)
        draw_tracked_text(cdraw, nx, y_mid - 38, chap_num, font_num, fill=(253, 230, 138, 245), tracking=8)
        draw_tracked_text(cdraw, (width - cn_w) // 2, y_mid, chap_cn, font_big_cn, fill=(255, 255, 255, 255), tracking=14)
        draw_tracked_text(cdraw, (width - en_w) // 2, y_mid + cn_h + 22, chap_en, font_big_en, fill=(241, 245, 249, 235), tracking=3)

    return np.array(top_img), np.array(sub_img), (np.array(chap_img) if chap_img is not None else None)


def composite_animated_layer(
    bgr_frame: np.ndarray,
    rgba_layer: Optional[np.ndarray],
    y_band: Tuple[int, int],
    opacity: float = 1.0,
    dx: int = 0,
    dy: int = 0,
) -> np.ndarray:
    """Alpha-blend an RGBA band onto a BGR video frame with pixel translation (dx, dy) and opacity."""
    if rgba_layer is None or opacity <= 0.01:
        return bgr_frame
    h, w = bgr_frame.shape[:2]
    y0, y1 = max(0, y_band[0]), min(h, y_band[1])

    src_y0 = max(0, y0 - dy)
    src_y1 = min(h, y1 - dy)
    dst_y0 = src_y0 + dy
    dst_y1 = src_y1 + dy
    if src_y1 <= src_y0 or dst_y1 <= dst_y0 or dst_y1 > h or dst_y0 < 0:
        return bgr_frame

    src_x0 = max(0, -dx)
    src_x1 = min(w, w - dx)
    dst_x0 = src_x0 + dx
    dst_x1 = src_x1 + dx
    if src_x1 <= src_x0 or dst_x1 <= dst_x0:
        return bgr_frame

    sub_rgba = rgba_layer[src_y0:src_y1, src_x0:src_x1]
    alpha = (sub_rgba[:, :, 3:4].astype(np.float32) / 255.0) * float(opacity)
    if np.max(alpha) <= 0.005:
        return bgr_frame

    sub_bgr = bgr_frame[dst_y0:dst_y1, dst_x0:dst_x1].astype(np.float32)
    sub_rgb = sub_rgba[:, :, :3][:, :, ::-1].astype(np.float32)
    bgr_frame[dst_y0:dst_y1, dst_x0:dst_x1] = (sub_bgr * (1.0 - alpha) + sub_rgb * alpha).astype(np.uint8)
    return bgr_frame


def apply_cinematic_bars_and_scrim(bgr_frame: np.ndarray, bar_h: int = 40) -> np.ndarray:
    """Apply 2.35:1 widescreen letterbox bars and subtle bottom gradient vignette."""
    h = bgr_frame.shape[0]
    grad_h = min(150, max(10, h - bar_h * 2 - 10))
    y_start = h - bar_h - grad_h
    if y_start > bar_h:
        grad = np.linspace(1.0, 0.58, grad_h, dtype=np.float32).reshape((grad_h, 1, 1))
        bgr_frame[y_start : h - bar_h] = (
            bgr_frame[y_start : h - bar_h].astype(np.float32) * grad
        ).astype(np.uint8)
    if bar_h > 0:
        bgr_frame[:bar_h, :] = 0
        bgr_frame[h - bar_h :, :] = 0
    return bgr_frame


def ease_out_cubic(x: float) -> float:
    x = float(np.clip(x, 0.0, 1.0))
    return 1.0 - (1.0 - x) ** 3


def _atempo_chain(speed_factor: float) -> str:
    """Build an FFmpeg atempo chain whose product equals the requested speed."""
    if not math.isfinite(speed_factor) or speed_factor <= 0:
        raise ValueError(f"speed_factor must be a positive finite number, got {speed_factor!r}")
    factors = []
    remaining = float(speed_factor)
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    if abs(remaining - 1.0) > 1e-6:
        factors.append(remaining)
    return ",".join(f"atempo={factor:.8g}" for factor in factors) or "anull"


def render_cinematic_segment(
    video_path: str,
    start_sec: float,
    target_dur: float,
    out_mp4: str,
    tag_text: str = "",
    sub_text: str = "",
    en_sub_text: str = "",
    chapter_info: Optional[Tuple[str, str, str]] = None,
    geo_prefix: str = "CINEVLOG 4K",
    speed_factor: float = 1.0,
    white_flash: bool = False,
    punch_in: bool = False,
    stabilize: bool = True,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    ambient_vol: Optional[float] = None,
) -> bool:
    """
    Decode, OpenCV-stabilize, animate editorial HUD & subtitles, apply beat effects,
    and encode a single Vlog shot segment to `out_mp4`.
    """
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)) or ".", exist_ok=True)
    target_dur = float(target_dur)
    speed_factor = float(speed_factor)
    if not math.isfinite(target_dur) or target_dur <= 0:
        raise ValueError(f"target_dur must be positive and finite, got {target_dur!r}")
    if not math.isfinite(speed_factor) or speed_factor <= 0:
        raise ValueError(f"speed_factor must be positive and finite, got {speed_factor!r}")
    target_frames = max(1, int(round(target_dur * fps)))
    raw_fetch_dur = target_dur * speed_factor + 0.3

    vf_chain = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    if abs(speed_factor - 1.0) > 1e-6:
        vf_chain = f"setpts=PTS/{speed_factor:.8g}," + vf_chain

    cmd_dec = [
        "ffmpeg", "-v", "quiet",
        "-ss", str(start_sec), "-t", str(raw_fetch_dur),
        "-i", video_path,
        "-vf", vf_chain,
        "-r", str(fps),
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    proc = subprocess.Popen(cmd_dec, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_bytes = width * height * 3
    frame_store_path = out_mp4 + ".frames.tmp"
    frame_store = np.memmap(
        frame_store_path,
        dtype=np.uint8,
        mode="w+",
        shape=(target_frames, height, width, 3),
    )
    decoded_frames = 0
    while proc.stdout is not None and decoded_frames < target_frames:
        buf = proc.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        frame_store[decoded_frames] = np.frombuffer(buf, dtype=np.uint8).reshape((height, width, 3))
        decoded_frames += 1
    if proc.stdout is not None:
        proc.stdout.close()
    proc.wait()

    if decoded_frames == 0:
        del frame_store
        if os.path.exists(frame_store_path):
            os.remove(frame_store_path)
        return False
    while decoded_frames < target_frames:
        frame_store[decoded_frames] = frame_store[decoded_frames - 1]
        decoded_frames += 1
    frame_store.flush()

    frames = frame_store
    n_frames = target_frames
    diff = (
        compute_stabilization_corrections(frames)
        if (stabilize and n_frames > 5)
        else np.zeros((max(1, n_frames - 1), 3), dtype=np.float32)
    )

    top_rgba, sub_rgba, chap_rgba = render_cinematic_hud_layers(
        width, height, tag_text, sub_text,
        en_sub_text=en_sub_text, chapter_info=chapter_info, geo_prefix=geo_prefix,
    )

    temp_video_only = out_mp4 + ".vid.mp4"
    cmd_enc = [
        "ffmpeg", "-y", "-v", "quiet",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{width}x{height}", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-x264-params", "bframes=0",
        "-pix_fmt", "yuv420p",
        temp_video_only,
    ]
    enc_proc = subprocess.Popen(cmd_enc, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

    bar_h = max(0, int(round(height * 40 / 1080.0)))
    base_zoom = 1.045 if stabilize else 1.0

    for i in range(n_frames):
        frame = frames[i]
        punch_boost = 0.07 * ((6 - i) / 6.0) ** 2 if (punch_in and i < 6) else 0.0
        if i < n_frames - 1:
            dx_raw, dy_raw, da_raw = float(diff[i][0]), float(diff[i][1]), float(diff[i][2])
        else:
            dx_raw, dy_raw, da_raw = 0.0, 0.0, 0.0

        if stabilize or punch_boost > 0:
            stab_frame = warp_stabilized_frame(
                frame, dx_raw, dy_raw, da_raw, base_zoom=base_zoom, punch_boost=punch_boost
            )
        else:
            stab_frame = frame.copy()

        stab_frame = apply_cinematic_bars_and_scrim(stab_frame, bar_h=bar_h)

        p_in = ease_out_cubic(min(1.0, (i + 1) / 10.0))
        p_out = ease_out_cubic(min(1.0, (n_frames - i) / 7.0))
        hud_op = min(p_in, p_out)
        hud_dx = int(round((1.0 - p_in) * -28))
        sub_dy = int(round((1.0 - p_in) * 18))

        stab_frame = composite_animated_layer(stab_frame, top_rgba, (bar_h, min(height, 175)), opacity=hud_op, dx=hud_dx, dy=0)
        stab_frame = composite_animated_layer(stab_frame, sub_rgba, (max(0, height - 185), height - bar_h), opacity=hud_op, dx=0, dy=sub_dy)

        if chap_rgba is not None and i < 68:
            cp_in = ease_out_cubic(min(1.0, (i + 1) / 12.0))
            cp_out = ease_out_cubic(min(1.0, (68 - i) / 12.0))
            c_op = min(cp_in, cp_out)
            c_dy = int(round((1.0 - cp_in) * 24))
            stab_frame = composite_animated_layer(
                stab_frame, chap_rgba, (max(0, height // 2 - 150), min(height, height // 2 + 130)), opacity=c_op, dx=0, dy=c_dy
            )

        if white_flash and i < 3:
            flash_alpha = (3 - i) / 4.5
            stab_frame = (stab_frame.astype(np.float32) * (1.0 - flash_alpha) + 255.0 * flash_alpha).astype(np.uint8)

        if enc_proc.stdin is not None:
            enc_proc.stdin.write(stab_frame.tobytes())

    if enc_proc.stdin is not None:
        enc_proc.stdin.close()
    enc_proc.wait()

    if ambient_vol is None:
        vol_val = 0.0 if "HIGHLIGHT" in tag_text.upper() else 0.22
    else:
        vol_val = ambient_vol

    # Check if input video has an audio stream; if not, generate silent stereo track so concat always succeeds
    probe_audio = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=index", "-of", "csv=p=0", video_path,
        ],
        capture_output=True,
        text=True,
    )
    if probe_audio.returncode != 0:
        raise RuntimeError(
            f"Could not inspect audio streams in {video_path}: "
            f"{probe_audio.stderr.strip() or 'ffprobe exited with a non-zero status'}"
        )
    has_audio = bool(probe_audio.stdout.strip())

    if has_audio:
        cmd_mux = [
            "ffmpeg", "-y", "-v", "quiet",
            "-i", temp_video_only,
            "-ss", str(start_sec), "-t", str(raw_fetch_dur),
            "-i", video_path,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-af", f"{_atempo_chain(speed_factor)},volume={vol_val:.2f},afade=t=in:st=0:d=0.10,afade=t=out:st={max(0.05, target_dur-0.12):.2f}:d=0.10,apad",
            "-ar", "44100", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
            "-t", f"{target_dur:.4f}",
            out_mp4,
        ]
    else:
        cmd_mux = [
            "ffmpeg", "-y", "-v", "quiet",
            "-i", temp_video_only,
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{target_dur:.4f}",
            out_mp4,
        ]

    subprocess.run(cmd_mux, check=True)
    if os.path.exists(temp_video_only):
        os.remove(temp_video_only)
    del frame_store
    if os.path.exists(frame_store_path):
        os.remove(frame_store_path)
    return True
