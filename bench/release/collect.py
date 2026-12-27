"""Download the samples of a finished "Benchmark a release" run.

Usage: collect.py RUN_ID

Needs the GitHub CLI. Writes them to bench/results/<day of the run>/<goosew>-wtime-<wtime>/.
"""
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "repos/mewhhaha/goose-to-wasm"


def api(path):
    return subprocess.run(["gh", "api", f"{REPO}/{path}"], check=True, capture_output=True).stdout


run = json.loads(api(f"actions/runs/{sys.argv[1]}"))
if run["conclusion"] != "success":
    raise SystemExit(f"The run is {run['conclusion'] or run['status']}, so its samples are incomplete")
files = {}
for artifact in json.loads(api(f"actions/runs/{run['id']}/artifacts?per_page=100"))["artifacts"]:
    number = artifact["name"].removeprefix("runner-")
    with zipfile.ZipFile(io.BytesIO(api(f"actions/artifacts/{artifact['id']}/zip"))) as archive:
        for kind in ("goosew", "upstream"):
            files[f"{kind}-{int(number)}.json"] = archive.read(f"{kind}.json")
if len(files) != 12:
    raise SystemExit(f"Expected the samples of six runners, got {len(files)} files")
tags = {json.dumps({k: json.loads(data)["releases"][k]["tag"] for k in ("goosew", "wtime_aot")})
        for name, data in files.items() if name.startswith("goosew")}
if len(tags) != 1:
    raise SystemExit(f"The runners measured different releases: {tags}")
tags = json.loads(tags.pop())
folder = ROOT / f"bench/results/{run['created_at'][:10]}/{tags['goosew']}-wtime-{tags['wtime_aot']}"
folder.mkdir(parents=True)
for name, data in files.items():
    (folder / name).write_bytes(data)
(folder / "run.json").write_text(json.dumps(dict(url=run["html_url"], commit=run["head_sha"]), indent=1) + "\n")
print(f"Wrote {folder.relative_to(ROOT)}. Now run python3 bench/readme_charts.py")
