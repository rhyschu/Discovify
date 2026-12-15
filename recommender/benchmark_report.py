"""Local benchmark evidence. Publish a complete run only, replacing its predecessor."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def publish(filename, report, sources):
    report.update(timestamp_utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
                  platform=platform.platform(), source_sha256={p: digest((HERE / p).read_bytes()) for p in sources})
    REPORTS.mkdir(exist_ok=True)
    destination = REPORTS / filename
    temporary = destination.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                             encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Evidence: {destination}")
