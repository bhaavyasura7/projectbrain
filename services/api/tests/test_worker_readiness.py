import asyncio
import threading
from types import SimpleNamespace

from projectbrain import extraction
from projectbrain.worker import healthy


def test_queue_marker_missing_stale_and_recovered(tmp_path):
    marker = tmp_path / "ready"
    assert not healthy(marker, 0)
    marker.touch()
    now = marker.stat().st_mtime
    assert healthy(marker, now + 5)
    assert not healthy(marker, now + 90)
    assert not healthy(marker, now - 1)


def test_busy_model_cannot_block_event_loop_or_overrun_queue_window(monkeypatch):
    provider = SimpleNamespace(kind="local", approved_for_real_data=True, base_url_env=None)
    candidate = SimpleNamespace(provider="local", id="test")
    cfg = SimpleNamespace(
        providers={"local": provider}, route=lambda _: [candidate, candidate],
        limits=SimpleNamespace(timeout_seconds=120, max_retries=1),
    )
    release = threading.Event()
    calls = []

    def request(parsed, body, timeout):
        calls.append(timeout)
        release.wait(1)
        return None

    monkeypatch.setattr(extraction, "load_model_config", lambda: cfg)
    monkeypatch.setattr(extraction, "MODEL_WINDOW_SECONDS", 0.08)
    monkeypatch.setattr(extraction, "_request_local", request)
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://localhost:11434/v1")

    async def run():
        try:
            async with asyncio.timeout(0.5):
                result = await extraction._try_local_model_extract(
                    SimpleNamespace(key="meeting", revision=1),
                    [SimpleNamespace(line=1, text="Review")], [],
                )
            assert result is None
            assert len(calls) == 1 and 0 < calls[0] <= 0.08
        finally:
            release.set()

    asyncio.run(run())
