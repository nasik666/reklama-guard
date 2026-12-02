"""Видео: кадры и речь -> то, что умеет анализировать пайплайн (картинки + текст).

ffmpeg вытаскивает N кадров равномерно по длительности и звук 16 кГц моно; речь распознаёт локальный Whisper
(mlx-whisper на Apple Silicon, без интернета и без оплаты). Кадры отдаются Claude как изображения: он читает
текст на кадрах и видит образы. Без LLM анализируется только речь (правила + ML).

    REKLAMA_WHISPER_MODEL  по умолчанию mlx-community/whisper-large-v3-turbo (~1,6 ГБ, скачивается при первом вызове)
    REKLAMA_VIDEO_FRAMES   сколько кадров брать (по умолчанию 4)
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("reklama.media")
WHISPER_MODEL = os.getenv("REKLAMA_WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo")
N_FRAMES = int(os.getenv("REKLAMA_VIDEO_FRAMES", "4"))
MAX_VIDEO_BYTES = 50 * 1024 * 1024
FRAME_WIDTH = 1024
EXPECTED_LANGS = {"uz", "ru", "en"}


@dataclass
class VideoContent:
    frames: list[bytes] = field(default_factory=list)  # JPEG
    transcript: str = ""
    duration: float = 0.0
    speech_lang: str | None = None
    errors: dict[str, str] = field(default_factory=dict)


def _run(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, timeout=timeout, check=True)  # без shell: аргументы не интерпретируются


def _duration(path: Path) -> float:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    try:
        return float(out.stdout.decode().strip())
    except ValueError:
        return 0.0


def transcribe(wav: Path) -> tuple[str, str | None]:
    import mlx_whisper  # тяжёлый импорт — только когда реально нужен

    r = mlx_whisper.transcribe(str(wav), path_or_hf_repo=WHISPER_MODEL)
    if r.get("language") not in EXPECTED_LANGS:
        # автоопределение путает узбекскую речь с персидской/турецкой и пишет вязью — для рекламы в Узбекистане
        # такой результат почти всегда ошибка, поэтому распознаём заново как узбекский
        r = mlx_whisper.transcribe(str(wav), path_or_hf_repo=WHISPER_MODEL, language="uz")
    return (r.get("text") or "").strip(), r.get("language")


def extract_video(data: bytes, n_frames: int = N_FRAMES, with_speech: bool = True) -> VideoContent:
    if len(data) > MAX_VIDEO_BYTES:
        raise ValueError(f"video too large (max {MAX_VIDEO_BYTES // 1024 // 1024} MB)")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not installed")
    vc = VideoContent()
    with tempfile.TemporaryDirectory(prefix="rg_video_") as tmp:
        src = Path(tmp) / "in.bin"
        src.write_bytes(data)
        vc.duration = _duration(src)
        # кадры: равномерно по длительности, не в самом начале и не в конце
        times = [vc.duration * (i + 1) / (n_frames + 1) for i in range(n_frames)] if vc.duration > 0 else [0.0]
        for i, t in enumerate(times):
            dst = Path(tmp) / f"f{i}.jpg"
            try:
                _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
                      "-vf", f"scale='min({FRAME_WIDTH},iw)':-2", "-q:v", "4", str(dst)])
                if dst.exists() and dst.stat().st_size:
                    vc.frames.append(dst.read_bytes())
            except subprocess.SubprocessError as e:
                vc.errors["frames"] = f"{type(e).__name__}"
        if with_speech:
            wav = Path(tmp) / "audio.wav"
            try:
                _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav)])
                vc.transcript, vc.speech_lang = transcribe(wav)
            except subprocess.CalledProcessError:
                vc.errors["speech"] = "в видео нет звуковой дорожки"
            except ImportError:
                vc.errors["speech"] = "mlx-whisper не установлен — речь не распознана"
            except Exception as e:  # распознавание не должно ронять анализ кадров
                log.warning("whisper failed: %s", e)
                vc.errors["speech"] = f"распознавание речи не удалось: {type(e).__name__}"
    return vc
