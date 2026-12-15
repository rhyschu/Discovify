"""Assemble an allowlisted build. Never copy a working tree into the artifact."""
import hashlib
import math
import os
from pathlib import Path
import re
import shutil
import struct
import tarfile
import tempfile
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release"
WEB_EXTENSIONS = {".css", ".html", ".js", ".json", ".jpg", ".png", ".svg", ".ico", ".webp", ".woff", ".woff2", ".ttf"}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy(source, target):
    if source.is_symlink() or not source.resolve().is_relative_to(ROOT) or not source.is_file():
        raise ValueError(f"Missing or unsafe input {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def package_site(site, out):
    source = ROOT / site / "dist"
    if not (source / "index.html").is_file():
        raise ValueError(f"Build {site} first")
    for path in source.rglob("*"):
        if path.is_dir() and not path.is_symlink():
            continue
        rel = path.relative_to(source)
        if path.suffix not in WEB_EXTENSIONS or any(p.startswith(".") for p in rel.parts):
            raise ValueError(f"Unexpected web asset {rel}")
        if path.suffix == ".js" and b"http://localhost:8080" in path.read_bytes():
            raise ValueError(f"Local API endpoint in {site}. Build with VITE_API_BASE_URL=/api")
        copy(path, out / site / rel)


def assemble(out):
    for site in ("client", "admin"):
        package_site(site, out)
    jar = ROOT / "server/target/discovify.jar"
    with zipfile.ZipFile(jar) as archive:
        files = archive.namelist()
        if "BOOT-INF/classes/application.yml" not in files or any(
                re.search(r"(^|/)(application-local\..*|\.env.*|.*\.p8|.*\.mp3)$", f) for f in files):
            raise ValueError("Unexpected JAR layout or local settings")
    copy(jar, out / "server/discovify.jar")
    for sql in ("discovify.sql", "migrations/002_listening_events.sql", "migrations/003_library.sql",
                "migrations/004_profiles_and_playlists.sql"):
        copy(ROOT / "server/sql" / sql, out / "server/sql" / sql)
    for folder, names in {
        "recommender": "app.py agent.py schemas.py model_config.py intent.py retrieval.py database.py requirements.lock.txt",
        "tools": "artist_photos.py library.py art.py covers.py genres.py studio.py requirements.txt",
    }.items():
        for name in names.split():
            copy(ROOT / folder / name, out / folder / name)
    for name in ("compose.yaml", "nginx.conf", "recommender.Dockerfile", "run.py"):
        copy(ROOT / "deploy/preview" / name, out / "preview" / name)
    copy(ROOT / "server/src/test/resources/ci-catalog.sql", out / "preview/catalog.sql")
    copy(ROOT / "README.md", out / "README.md")
    for doc in (ROOT / "docs").glob("*.md"):
        copy(doc, out / "docs" / doc.name)
    # Generate one low-volume two-second tone. No library media enters the package.
    with wave.open(str(out / "preview/tone.wav"), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(b"".join(struct.pack("<h", round(900 * math.sin(math.tau * 330 * i / 16000)))
                                 for i in range(32000)))


def main():
    revision = os.environ.get("GITHUB_SHA", "local")
    if not re.fullmatch(r"local|[0-9a-f]{40}", revision):
        raise ValueError("Bad revision")
    OUTPUT.mkdir(exist_ok=True)
    archive = OUTPUT / f"discovify-{revision}.tar.gz"
    with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
        out = Path(tmp) / "bundle"
        assemble(out)
        (out / "REVISION").write_text(revision + "\n", encoding="utf-8")
        paths = sorted(p for p in out.rglob("*") if p.is_file())
        manifest = out / "SHA256SUMS"
        manifest.write_text("".join(f"{checksum(p)}  {p.relative_to(out).as_posix()}\n" for p in paths),
                            encoding="utf-8", newline="\n")
        with tarfile.open(Path(tmp) / archive.name, "w:gz", compresslevel=3) as tar:
            for p in [*paths, manifest]:
                tar.add(p, arcname=p.relative_to(out).as_posix())
        (Path(tmp) / archive.name).replace(archive)
    (OUTPUT / f"{archive.name}.sha256").write_text(f"{checksum(archive)}  {archive.name}\n",
                                                  encoding="ascii", newline="\n")
    print(f"Packaged {len(paths)} checked files in {archive}")


if __name__ == "__main__":
    main()
