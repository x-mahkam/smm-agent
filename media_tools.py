"""Yuklangan media bilan ishlash: saqlash, videoga musiqa qo'shish.

ffmpeg alohida o'rnatilmaydi — imageio-ffmpeg paketi o'zi bilan olib keladi.
"""

import logging
import subprocess
import uuid
from pathlib import Path

import config

log = logging.getLogger(__name__)

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus"}


def is_video(path: str | Path) -> bool:
    return Path(path).suffix.lower() in VIDEO_EXT


def save_upload(filename: str, content: bytes) -> Path:
    """Yuklangan faylni media/ papkasiga xavfsiz nom bilan saqlaydi."""
    suffix = Path(filename or "fayl").suffix.lower() or ".bin"
    if suffix not in VIDEO_EXT | IMAGE_EXT | AUDIO_EXT:
        raise ValueError(
            f"Bu turdagi fayl qabul qilinmaydi: {suffix}. "
            "Rasm (jpg/png), video (mp4/mov) yoki musiqa (mp3/m4a) yuklang."
        )
    path = config.MEDIA_DIR / f"upload-{uuid.uuid4().hex[:10]}{suffix}"
    path.write_bytes(content)
    return path


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def ensure_mp4(path: str | Path) -> Path:
    """Telegram/Instagram faqat mp4 ni yaxshi qabul qiladi — boshqa formatlarni aylantiradi."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in {".mp4", ".mov"} or suffix not in VIDEO_EXT:
        return p
    out = config.MEDIA_DIR / f"conv-{uuid.uuid4().hex[:10]}.mp4"
    cmd = [
        _ffmpeg(), "-y", "-i", str(p),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0 or not out.exists():
        log.error("ffmpeg konvertatsiya xatosi: %s", proc.stderr[-2000:])
        raise RuntimeError("Video mp4 ga aylantirilmadi — faylni mp4 qilib qayta yuklab ko'ring")
    return out


def add_music(video_path: str | Path, audio_path: str | Path) -> Path:
    """Videoga musiqa qo'shadi (asl ovoz o'rniga). Yangi fayl qaytaradi.

    Musiqa video'dan qisqa bo'lsa boshidan takrorlanadi; video tugaganda kesiladi.
    """
    out = config.MEDIA_DIR / f"music-{uuid.uuid4().hex[:10]}.mp4"
    cmd = [
        _ffmpeg(), "-y",
        "-i", str(video_path),
        "-stream_loop", "-1", "-i", str(audio_path),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0 or not out.exists():
        log.error("ffmpeg xatosi: %s", proc.stderr[-2000:])
        raise RuntimeError(f"Musiqa qo'shilmadi: {proc.stderr.strip().splitlines()[-1] if proc.stderr else 'ffmpeg xatosi'}")
    return out
