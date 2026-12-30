import pytest
from projectbrain.local_speech import render, transcribe


def test_local_recording(tmp_path):
    audio, model, output = [tmp_path / name for name in ["speech.wav","local.pt","draft.txt"]]
    audio.touch()
    model.touch()
    calls = []
    class Engine:
        def transcribe(self,path,**kwargs):
            assert path==str(audio) and kwargs["task"]=="transcribe"
            return {"segments":[{"start":1.1,"end":5,"text":" నమస్కారం\n PB-1 "}]}
    def load(path,device):
        calls.append(path)
        return Engine()
    with pytest.raises(ValueError):
        transcribe(audio,model,output,False,load)
    assert not calls and not output.exists()
    transcribe(audio,model,output,True,load)
    assert calls==[str(model.resolve())]
    assert output.read_text()=="00:00:01 – 00:00:05 Unknown: నమస్కారం PB-1"
    assert output.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        transcribe(audio,model,output,True,load)
    assert len(calls)==1


@pytest.mark.parametrize("segments",[[],[dict(start=10,end=1,text="bad")],[dict(start=0,end=1,text=" ")]])
def test_invalid_segments(segments):
    with pytest.raises(ValueError):
        render({"segments":segments})


def test_review_drafts_preserve_original_without_repeating_metadata():
    from projectbrain.adapters.speech import normalize_segments
    from projectbrain.adapters.p2 import parse_meetily, parse_browser_clip
    text = "రేపు PB-1 review"
    rows, mismatch = normalize_segments({"segments": [
        {"start": 0, "end": 3, "speaker": "Ravi", "text": text},
        {"text": "No timestamp"}], "translated_text": "Tomorrow"})
    assert mismatch and rows[1]["start"] is None and rows[1]["end"] is None
    expected = dict(start="00:00:00", end="00:00:03", speaker="Ravi", text=text)
    assert rows[0] == expected
    assert parse_browser_clip("00:00:00 – 00:00:03 Ravi: " + text, True)["segments"] == [expected]
    vtt = f"WEBVTT\n\n00:00.000 --> 00:03.000\n<v Ravi>{text}</v>"
    srt = f"1\r\n00:00:00,000 --> 00:00:03,000\r\nRavi: {text}"
    for sample in (vtt, srt):
        assert parse_meetily(sample.encode(), True)["segments"] == [expected]


def test_reject_malformed_and_truncated_imports():
    import json
    import pytest
    from fastapi import HTTPException
    from projectbrain.adapters.p2 import parse_meetily
    for raw in [b"{", b"\xff", b'{"segments":[{"text":"x","start":5,"end":1}]}',
                json.dumps({"segments": [{"text": "ok"}]*501}).encode()]:
        with pytest.raises(HTTPException) as exc:
            parse_meetily(raw, True)
        assert exc.value.status_code == 422
