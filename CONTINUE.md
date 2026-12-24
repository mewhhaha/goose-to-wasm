# Continue here

Standing rules are in [AGENTS.md](AGENTS.md).

## Where it stands (2026-12-24)

- The latest release is [`v2026.6-24`](selfhost/results/2026-12-24/snapshot-113/README.md) (Snapshot 113), for upstream Goose `v2026.6`. Its record has the exact release steps. [Release notes](docs/releases) and the [snapshot records](selfhost/results) hold the history of earlier releases.
- Pair it with `wtime-aot` v0.18.44 or later. [`hosts.yml`](.github/workflows/hosts.yml) pins the versions that CI links and runs on x64 Linux, arm64 Linux and macOS.
- [docs/FEATURES.md](docs/FEATURES.md) lists the open differences from upstream.
- Output size: the examples and a drawing and H.264 program [are 10% smaller](selfhost/results/2026-12-24/smaller-wasm/README.md) than in v2026.6-23. `wasm-opt -O1` from Binaryen 134 still removes about 14%, and `-Os` 25%. What is left is spread thin: locals that hold a value for one read, zeroes stored before a first write, tuples passed through a chain of locals, and small functions that are called once.

## Next priorities

1. **Make `-O2` Wasm smaller still** as described above without slowing the compiler or its output. The drawing loop got about 20% slower with `wtime-aot`, whose register allocation decides it.
2. **Track upstream Goose:** Monitor [aardappel/goose](https://github.com/aardappel/goose) for post-`v2026.6` language/stdlib changes and burn down open items in [docs/FEATURES.md](docs/FEATURES.md).
3. **Qualification & release gate:** Run `python3 scripts/qualify.py --output-dir build/qualify --jobs 8` (or `python3 scripts/bootstrap.py --verify`) before pushing compiler/runtime batches.

## Key commands

Always pass `< /dev/null` to compiler/host/test commands.

```sh
# Fast development compiler build (8 split units, unprofiled)
python3 scripts/bootstrap.py --build-dir build/dev --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap < /dev/null

# Full qualification gate
python3 scripts/qualify.py --output-dir build/qualify --jobs 8 < /dev/null

# Unit tests & Rust host tests
python3 -m unittest discover -s tests < /dev/null
cargo test --manifest-path host/rust/Cargo.toml < /dev/null
```
