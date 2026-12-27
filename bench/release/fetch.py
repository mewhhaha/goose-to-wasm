"""Download the published Linux builds of goosew and wtime-aot and check them.

Usage: fetch.py GOOSEW_TAG WTIME_TAG FOLDER

A tag can be "latest". Also gets the goosew releases to compare with: BASE and the
three before the tag.
"""
import hashlib
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

# The fastest release for this benchmark before the slower ones after it.
BASE = "v2026.6-18"


def get(url):
    with urllib.request.urlopen(url) as reply:
        return reply.read()


def resolve(repo, tag):
    if tag != "latest":
        return tag
    with urllib.request.urlopen(f"https://github.com/mewhhaha/{repo}/releases/latest") as reply:
        return reply.geturl().rsplit("/", 1)[1]


def archive(repo, tag, name):
    base = f"https://github.com/mewhhaha/{repo}/releases/download/{tag}"
    listed = {line.split()[-1].lstrip("*"): line.split()[0] for line in get(f"{base}/SHA256SUMS.txt").decode().splitlines() if line}
    data = get(f"{base}/{name}")
    sha = hashlib.sha256(data).hexdigest()
    if sha != listed[name]:
        raise SystemExit(f"{name} doesn't match its published checksum")
    return data, dict(tag=tag, archive=name, sha256=sha)


def unpack(data, folder):
    folder.mkdir(parents=True)
    path = folder.with_suffix(".tar.gz")
    path.write_bytes(data)
    with tarfile.open(path) as tar:
        tar.extractall(folder, filter="data")
    path.unlink()


goosew, wtime = resolve("goose-to-wasm", sys.argv[1]), resolve("wtime", sys.argv[2])
folder = Path(sys.argv[3])


def compiler(tag, dest):
    data, entry = archive("goose-to-wasm", tag, f"goose-to-wasm-{tag}-linux-x64.tar.gz")
    unpack(data, folder / "unpacked")
    dest.parent.mkdir(parents=True, exist_ok=True)
    (folder / "unpacked" / f"goose-to-wasm-{tag}-linux-x64").rename(dest)
    (folder / "unpacked").rmdir()
    return entry


first = compiler(goosew, folder / "goosew")
series, number = re.fullmatch(r"(.*-)(\d+)", goosew).groups()
tags = [BASE] + [f"{series}{n}" for n in range(int(number) - 3, int(number))]
earlier = [compiler(tag, folder / "earlier" / tag) for tag in dict.fromkeys(tags) if tag != goosew]
data, second = archive("wtime", wtime, f"wtime-aot-{wtime}-x86_64-unknown-linux-gnu.tar.gz")
unpack(data, folder / "wtime")
(folder / "wtime/wtime-aot").rename(folder / "wtime-aot")
(folder / "releases.json").write_text(json.dumps(dict(goosew=first, wtime_aot=second, earlier=earlier), indent=1) + "\n")
