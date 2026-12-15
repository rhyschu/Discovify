"""Run without Docker or the local library."""
import hashlib
import pytest
from deploy import package
from deploy.preview import run


def test_dirty_bundle_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    revision = tmp_path / "REVISION"
    revision.write_bytes(b"local")
    (tmp_path / "SHA256SUMS").write_text(hashlib.sha256(b"local").hexdigest() + "  REVISION\n")
    run.verify_bundle()
    extra = tmp_path / ".env.local"
    extra.touch()
    with pytest.raises(RuntimeError, match="Unexpected files"):
        run.verify_bundle()
    extra.unlink()
    revision.write_bytes(b"modified")
    with pytest.raises(RuntimeError, match="Bad checksum"):
        run.verify_bundle()


@pytest.mark.parametrize("filename,data", [
    ("foo.mp3", b"audio"), (".env.local", b"private"), ("bundle.js", b"http://localhost:8080"),
    ("user.csv", b"records"), ("private.key", b"secret"), ("bundle.js.map", b"source"),
])
def test_web_asset_allowlist(tmp_path, monkeypatch, filename, data):
    monkeypatch.setattr(package, "ROOT", tmp_path)
    site = tmp_path / "client" / "dist"
    site.mkdir(parents=True)
    (site / "index.html").write_bytes(b"<html></html>")
    (site / filename).write_bytes(data)
    with pytest.raises(ValueError):
        package.package_site("client", tmp_path / "output")


def test_smoke_checks_are_not_python_assertions():
    with pytest.raises(RuntimeError, match="unhealthy"):
        run.check(False, "unhealthy")
