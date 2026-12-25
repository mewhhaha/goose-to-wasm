# Continue here

Standing rules are in [AGENTS.md](AGENTS.md).

## Where it stands (2026-12-25)

- The latest release is [`v2026.6-24`](selfhost/results/2026-12-24/snapshot-113/README.md) (Snapshot 113), for upstream Goose `v2026.6`. Its record has the exact release steps. [Release notes](docs/releases) and the [snapshot records](selfhost/results) hold the history of earlier releases.
- Pair it with `wtime-aot` v0.18.44 or later. [`hosts.yml`](.github/workflows/hosts.yml) pins the versions that CI links and runs on x64 Linux, arm64 Linux and macOS.
- [docs/FEATURES.md](docs/FEATURES.md) lists the open differences from upstream.
- Output size: a [clean-up pass over finished bodies](selfhost/results/2026-12-25/tidy-wasm/README.md) makes `-O2` Wasm another 10% smaller. Release it after `wtime-aot` v0.18.52, which it needs to keep its speed. `wasm-opt -O1` from Binaryen 134 still removes about 8%, and `-Os` 19%. What is left: small functions that are called once, arguments that nothing reads, and the hand-written runtime functions, which skip the pass.

## Next priorities

1. **Make `-O2` Wasm smaller still** as described above without slowing the compiler or its output.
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
