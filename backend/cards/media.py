"""Uploads: videos go through ffmpeg (H.264/AAC, 360x640, faststart); photos are squared and stripped."""
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_SECONDS = 60


class MediaError(Exception):
    pass


def _probe(path: Path) -> dict:
    out = subprocess.run([settings.FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        raise MediaError("That file isn't a video we can read.")
    return json.loads(out.stdout or "{}")


def process_video(uploaded, keep_audio: bool) -> tuple[ContentFile, float]:
    """Return a small web copy that starts playing at once on phones (moov atom first)."""
    if shutil.which(settings.FFMPEG) is None:
        raise MediaError("Video processing isn't available on this server (ffmpeg missing).")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in"
        with src.open("wb") as f:
            for chunk in uploaded.chunks():
                f.write(chunk)
        info = _probe(src)
        if not any(s.get("codec_type") == "video" for s in info.get("streams", [])):
            raise MediaError("That file has no video in it.")
        duration = float(info.get("format", {}).get("duration") or 0)
        if duration > MAX_SECONDS + 0.5:
            raise MediaError(f"Please keep videos under {MAX_SECONDS} seconds (this one is {duration:.0f}s).")
        out = Path(tmp) / "out.mp4"
        cmd = [settings.FFMPEG, "-v", "error", "-y", "-i", str(src),
               # The hologram reads about 100 dots across, so 360x640 is plenty and keeps phones smooth.
               "-vf", "scale=w=360:h=640:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
               "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
               "-movflags", "+faststart", "-map_metadata", "-1"]
        cmd += ["-c:a", "aac", "-b:a", "96k", "-ac", "2"] if keep_audio else ["-an"]
        cmd.append(str(out))
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if run.returncode != 0 or not out.exists():
            raise MediaError("We couldn't convert that video. Try an MP4 or MOV file.")
        return ContentFile(out.read_bytes(), name="video.mp4"), duration


def process_photo(uploaded) -> ContentFile:
    try:
        img = Image.open(uploaded)
        img = ImageOps.exif_transpose(img).convert("RGB")     # also drops EXIF (location etc.)
    except Exception as e:
        raise MediaError("That file isn't an image we can read.") from e
    img = ImageOps.fit(img, (600, 600), Image.Resampling.LANCZOS, centering=(0.5, 0.35))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85, optimize=True, progressive=True)
    return ContentFile(buf.getvalue(), name="photo.jpg")
