"""Видео: кадры через ffmpeg (Whisper в тестах подменяется — модель весит 1,6 ГБ)."""

import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import reklama.media as media  # noqa: E402
from reklama.llm import LLMResult, LLMViolation  # noqa: E402
from reklama.pipeline import Analyzer  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


@pytest.fixture(scope="module")
def video(tmp_path_factory) -> bytes:
    out = tmp_path_factory.mktemp("v") / "ad.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-shortest", "-pix_fmt", "yuv420p", str(out)],
                   check=True)
    return out.read_bytes()


def test_extract_frames_and_speech(video, monkeypatch):
    monkeypatch.setattr(media, "transcribe", lambda wav: ("Kazino bonus 200 foiz", "uz"))
    vc = media.extract_video(video, n_frames=3)
    assert len(vc.frames) == 3 and all(f[:2] == b"\xff\xd8" for f in vc.frames)  # JPEG
    assert vc.duration == pytest.approx(3, abs=0.5) and vc.transcript == "Kazino bonus 200 foiz"


def test_video_too_large_rejected():
    with pytest.raises(ValueError):
        media.extract_video(b"0" * (media.MAX_VIDEO_BYTES + 1))


def test_pipeline_video_speech_offline_and_frames_to_llm(video, monkeypatch):
    monkeypatch.setattr(media, "transcribe", lambda wav: ("Mostbet orqali sport stavka qiling", "uz"))
    off = Analyzer(ml_path=None, use_llm=False).analyze("", video=video)
    assert any(v.category == "gambling" for v in off.violations)          # речь проверена правилами без LLM
    assert "video_frames" in off.errors and off.status != "clean"

    an = Analyzer(ml_path=None, use_llm=False)
    an.llm = MagicMock()
    an.llm.analyze.return_value = LLMResult(violations=[LLMViolation("gambling", "stavka", "ставки", [46], 0.9)],
                                            is_ad=True, model="m")
    res = an.analyze("", video=video)
    frames = an.llm.analyze.call_args.kwargs["images"]
    assert len(frames) == media.N_FRAMES and res.status == "violation"


def test_transcribe_retries_as_uzbek_when_language_misdetected(monkeypatch, tmp_path):
    """Whisper путает узбекскую речь с персидской (вязь) — тогда распознаём заново с language='uz'."""
    import types

    from reklama import media
    calls = []

    def fake(path, path_or_hf_repo, language=None):
        calls.append(language)
        return {"text": "Bu video aynan siz uchun", "language": "uz"} if language == "uz" else {"text": "بو ویدیو", "language": "fa"}
    monkeypatch.setitem(sys.modules, "mlx_whisper", types.SimpleNamespace(transcribe=fake))
    assert media.transcribe(tmp_path / "a.wav") == ("Bu video aynan siz uchun", "uz") and calls == [None, "uz"]
    calls.clear()
    monkeypatch.setitem(sys.modules, "mlx_whisper", types.SimpleNamespace(
        transcribe=lambda *a, **k: calls.append(k.get("language")) or {"text": "Скидка", "language": "ru"}))
    assert media.transcribe(tmp_path / "a.wav")[1] == "ru" and calls == [None]      # русский не трогаем
