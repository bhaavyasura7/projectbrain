"""Build a deterministic, source-only extension archive for the local workspace."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json

apps = Path(__file__).resolve().parents[1] / "apps"
root = apps / "meeting-capture"
version = json.loads((root / "manifest.json").read_text())["version"]
target = apps / "web" / "public" / "projectbrain-captions.zip"
files = ("manifest.json", "capture.js", "lines.js", "panels.js", "popup.html",
         "popup.js", "receiver.js", "worker.js", "README.md")
with ZipFile(target.with_suffix(".tmp"), "w") as archive:
    for name in files:
        info = ZipInfo(name)
        info.external_attr = 0o100644 << 16
        archive.writestr(info, (root / name).read_bytes(), compress_type=ZIP_DEFLATED)
target.with_suffix(".tmp").replace(target)
print(f"Packaged Caption Capture {version} ({len(files)} files)")
