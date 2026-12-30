"""B27 Consented transcription boundary (local Whisper / Sarvam batch / manual degrade)."""
from __future__ import annotations

from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import tempfile
from typing import Protocol
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException

from ..integrations import record_upload
from .transcript import editable
from ..models import Audit
from starlette.concurrency import run_in_threadpool


class SpeechEngine(Protocol):
    def transcribe_bytes(self, filename: str, raw: bytes) -> dict: ...


def normalize_segments(result: dict) -> tuple[list[dict], bool]:
    """Build original-language editable segment objects; never substitute translation for quote."""
    parsed = editable(result["segments"])
    draft_text = "\n".join(s["text"] for s in parsed)
    translated_mismatch = bool(result.get("translated_text") and result["translated_text"].strip() not in draft_text)
    return parsed, translated_mismatch


async def transcribe_upload(
    db,
    project_id: str,
    actor_id: str,
    filename: str,
    raw: bytes,
    consent: bool,
    *,
    engine: SpeechEngine | None = None,
) -> dict:
    """Process consented audio/caption bytes, record expiring recording metadata, and return original segments."""
    if not consent:
        raise HTTPException(422, "Explicit participant consent is required before transcription")
    if not raw or len(raw) > 25 * 1024 * 1024:
        raise HTTPException(422, "Nonempty recording within 25 MiB required")
    if engine is None:
        # T10 graceful degradation: keep manual text entry working when transcriber is unavailable.
        raise HTTPException(
            503,
            "Speech engine unavailable in this environment; upload original text in Standups manually",
        )

    try:
        result = await run_in_threadpool(engine.transcribe_bytes, filename, raw)
        segments, translation_differs = normalize_segments(result)
    except (KeyError, AttributeError, ValueError, TypeError, RuntimeError, OSError) as exc:
        raise HTTPException(503, "No usable transcript. Enter original text manually.") from exc
    recording = await record_upload(db, project_id, actor_id, filename)
    db.add(Audit(
        id=str(uuid4()),
        project_id=project_id,
        actor_id=actor_id,
        at=datetime.now(timezone.utc).isoformat(),
        action=f"Transcribed consented audio ({recording['id'][:8]}, {len(segments)} segments)",
    ))
    await db.flush()
    return {
        "recording_id": recording["id"],
        "segments": segments,
        "translation_differs": translation_differs,
        "original_language_enforced": True,
    }


class LocalWhisperSpeechEngine:
    """Offline Whisper SpeechEngine backed by a configured .pt checkpoint."""

    def __init__(self, model_path: str, device: str = "cpu"):
        self.model_path = Path(model_path).resolve()
        self.device = device
        self._model = None

    def transcribe_bytes(self, filename: str, raw: bytes) -> dict:
        if not self.model_path.is_file() or self.model_path.suffix != ".pt":
            raise HTTPException(503, "Configured Whisper checkpoint unavailable; enter original text manually")
        try:
            from whisper import load_model
        except ImportError:
            raise HTTPException(503, "Whisper runtime not installed; enter original text manually") from None
        if self._model is None:
            self._model = load_model(str(self.model_path), device=self.device)
        suffix = Path(filename or "audio.wav").suffix[:12] or ".wav"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(raw)
            tmp.flush()
            result = self._model.transcribe(tmp.name, task="transcribe", fp16=False, verbose=None)
        return {"segments": list(result.get("segments") or [])}


class SarvamSpeechEngine:
    """Opt-in hosted Sarvam Saaras STT client enforcing original-language text."""

    def __init__(self, api_key: str, *, base_url: str = "https://api.sarvam.ai/speech-to-text", model: str = "saaras:v4"):
        self.api_key = api_key
        self.base_url = base_url.strip() or "https://api.sarvam.ai/speech-to-text"
        self.model = model.strip() or "saaras:v4"

    def transcribe_bytes(self, filename: str, raw: bytes) -> dict:
        boundary = f"pb-{uuid4().hex}"
        safe_name = Path(filename or "audio.wav").name.replace('"', "")[:80] or "audio.wav"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="model"\r\n\r\n{self.model}\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + raw + f"\r\n--{boundary}--\r\n".encode("utf-8")
        parsed = urlparse(self.base_url)
        conn_cls = http.client.HTTPConnection if parsed.scheme == "http" else http.client.HTTPSConnection
        conn = conn_cls(parsed.netloc, timeout=45)
        try:
            conn.request(
                "POST",
                parsed.path or "/speech-to-text",
                body,
                {
                    "Content-Type": f"multipart/form-data; boundary={boundary}",
                    "api-subscription-key": self.api_key,
                },
            )
            resp = conn.getresponse()
            if resp.status != 200:
                raise HTTPException(503, "Speech service unavailable; upload original text manually")
            data = json.loads(resp.read(262144).decode("utf-8"))
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, "Speech service unavailable; upload original text manually") from None
        finally:
            conn.close()
        transcript = str(data.get("transcript") or "").strip()
        timestamps = data.get("timestamps") or {}
        words = timestamps.get("words") or []
        starts = timestamps.get("start_time_seconds") or []
        ends = timestamps.get("end_time_seconds") or []
        if words and len(words) == len(starts) == len(ends):
            segs = [{"start": float(starts[0]), "end": float(ends[-1]), "text": " ".join(str(w) for w in words)}]
        elif transcript:
            segs = [{"text": transcript}]
        else:
            segs = []
        return {"segments": segs}


def engine_from_env() -> SpeechEngine | None:
    """Return a configured speech engine when explicitly enabled and provisioned, else None."""
    if os.environ.get("PB_ENABLE_SPEECH") != "1":
        return None
    whisper_path = os.environ.get("PB_WHISPER_MODEL_PATH", "").strip()
    if whisper_path and Path(whisper_path).is_file():
        device = os.environ.get("PB_WHISPER_DEVICE", "cpu").strip() or "cpu"
        return LocalWhisperSpeechEngine(whisper_path, device=device)
    sarvam_key = os.environ.get("SARVAM_API_KEY", "").strip()
    if os.environ.get("PB_SARVAM_STT_ENABLED") == "1" and sarvam_key:
        return SarvamSpeechEngine(
            sarvam_key,
            base_url=os.environ.get("PB_SARVAM_STT_URL", "https://api.sarvam.ai/speech-to-text"),
            model=os.environ.get("PB_SARVAM_STT_MODEL", "saaras:v4"),
        )
    return None


def validate_quote_against_original(original_text: str, quote: str) -> bool:
    """T26 guarantee: citations must match original-language transcript text, never translated text."""
    return bool(quote.strip()) and quote in original_text
