"""Run an extracted Discovify build on loopback with disposable data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
HTTP = build_opener(ProxyHandler({}))


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def verify_bundle():
    manifest = ROOT / "SHA256SUMS"
    expected = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        path = ROOT / name
        check(not path.is_symlink() and path.resolve().is_relative_to(ROOT), "Unsafe path in manifest")
        with path.open("rb") as stream:
            check(hashlib.file_digest(stream, "sha256").hexdigest() == digest, f"Bad checksum for {name}")
        expected.add(name)
    actual = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p != manifest}
    check(expected == actual, "Unexpected files in release. Extract into a fresh folder.")
    revision = (ROOT / "REVISION").read_text().strip()
    if os.getenv("GITHUB_SHA"):
        check(revision == os.environ["GITHUB_SHA"], "Artifact is for a different commit")
    print(f"Verified {len(actual)} files for {revision}", flush=True)


def request(url, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(url, data=data, headers=headers or {})
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with HTTP.open(req, timeout=18) as response:
        return response.status, response.headers, response.read()


def api(base, path, body=None):
    result = json.loads(request(base + "/api" + path, body)[2])
    check(result.get("code") == 0, f"API failed: {path}")
    return result["data"]


def smoke(listener, studio):
    for base, title in [(listener, "Discovify"), (studio, "Discovify Studio")]:
        page = request(base + "/")[2].decode()
        check(f"<title>{title}</title>" in page, "Wrong site on " + base)
        script = re.search(r'<script[^>]*src="(/static/[^"]+\.js)"', page)
        check(script and "javascript" in request(base + script[1])[1]["Content-Type"], "Missing JS asset")
        check(api(base, "/catalog/countries") == ["Canada", "Italy", "Japan"], "Wrong database or API route")
        try:
            request(base + "/api/admin/login", {})
        except HTTPError as error:
            check(error.code == 403, "Unexpected preview access policy")
        else:
            raise RuntimeError("Preview exposed a write endpoint")
    check(b'<div id="app"' in request(listener + "/library")[2], "SPA fallback unavailable")
    check(json.loads(request(studio + "/platform-config.json")[2])["Title"] == "Discovify Studio",
          "Missing Studio config")
    library = api(listener, "/song/getAllSongs", {"pageNum": 1, "pageSize": 10})
    check(library["total"] == 45 and len(library["items"]) == 10, "Catalog pagination failed")
    check(api(listener, "/catalog/genres") == [{"name": "Rock", "songs": 45, "playlists": 0}],
          "Genre migration or catalog join failed")
    query = {"intent": "Rock"}
    first = api(listener, "/song/discover", query)
    repeat = api(listener, "/song/discover", query)
    check(first["mode"] == repeat["mode"] == "content", "Ranker unavailable or SQL fallback used")
    check(first["cached"] is False and repeat["cached"] is True, "Redis miss/hit sequence failed")
    check(len({song["songId"] for song in first["songs"]}) == len(first["songs"]) == 10
          and first["songs"] == repeat["songs"], "Invalid or changed recommendations")
    song = first["songs"][0]
    check(song["audioUrl"] == "/tone.wav", "Unexpected media origin")
    status, headers, data = request(listener + song["audioUrl"], headers={"Range": "bytes=0-43"})
    check(status == 206 and headers["Content-Range"].startswith("bytes 0-43/") and len(data) == 44
          and data.startswith(b"RIFF") and data[8:12] == b"WAVE", "Byte range playback failed")
    print("PASS: listener + Studio, assets, routes, access, 45 songs, genres, ranker, Redis, media range.",
          flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="Keep the verified preview open until Ctrl+C")
    args = parser.parse_args()
    verify_bundle()
    ports = [int(os.getenv(name, default)) for name, default in
             [("PREVIEW_LISTENER_PORT", "18090"), ("PREVIEW_STUDIO_PORT", "18089")]]
    check(len(set(ports)) == 2 and all(1024 <= p <= 65535 for p in ports), "Choose distinct unprivileged ports")
    project = "discovify-preview-" + secrets.token_hex(5)
    env = {**os.environ, "PREVIEW_TOKEN": secrets.token_urlsafe(32), "PREVIEW_KEY": secrets.token_hex(24),
           "PREVIEW_LISTENER_PORT": str(ports[0]), "PREVIEW_STUDIO_PORT": str(ports[1])}
    compose = ["docker", "compose", "-p", project, "-f", "preview/compose.yaml"]

    def run(*options, required=True):
        subprocess.run([*compose, *options], env=env, cwd=ROOT, check=required)

    print(f"Starting isolated project {project}", flush=True)
    try:
        run("up", "--build", "--wait", "--wait-timeout", "180")
        sites = [f"http://127.0.0.1:{p}" for p in ports]
        smoke(*sites)
        if args.serve:
            print(f"Listener {sites[0]} | Studio {sites[1]} | Ctrl+C to stop", flush=True)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
    except Exception:
        run("ps", "--all", required=False)
        run("logs", "--tail", "35", "api", "web", "recommender", required=False)
        raise
    finally:
        run("down", "--volumes", "--remove-orphans", "--rmi", "local")


if __name__ == "__main__":
    main()
