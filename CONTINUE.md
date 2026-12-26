# Continue here

Standing rules are in [AGENTS.md](AGENTS.md).

## Where it stands (2026-12-26)

- The latest release is [`v2026.6-30`](selfhost/results/2026-12-26/snapshot-119/README.md) (Snapshot 119), for upstream Goose `v2026.6`. Its record has the exact release steps. The last one is to [refresh the graphs in the README](bench/README.md#the-graphs-in-the-readme) from the benchmark run that the release starts. [Release notes](docs/releases) and the [snapshot records](selfhost/results) hold the history of earlier releases.
- Pair it with `wtime-aot` v0.18.53 or later: older versions make wrong ARM64 code for some `-O2` programs, and older than v0.18.51 wrong x64 code. [`hosts.yml`](.github/workflows/hosts.yml) pins the versions that CI links and runs on x64 Linux, arm64 Linux and macOS.
- [docs/FEATURES.md](docs/FEATURES.md) lists the open differences from upstream.
- Output size: a [clean-up pass over finished bodies](selfhost/results/2026-12-25/tidy-wasm/README.md) makes `-O2` Wasm another 10% smaller. `wasm-opt -O1` from Binaryen 134 still removes about 8%, and `-Os` 19%. What is left: small functions that are called once, arguments that nothing reads, and the hand-written runtime functions, which skip the pass.

## Next priorities

1. **Make `-O2` Wasm smaller still** as described above without slowing the compiler or its output.
2. **Shorten large compiles,** first with several jobs. [The timeline of a self-build](selfhost/results/2026-12-25/snapshot-115/README.md#where-a-large-compile-spends-its-time) shows where the time goes. Since `v2026.6-30` functions are optimized on several threads, in an order that doesn't depend on their number (`opt_plan_units`), and most lifetimes are proven from summaries of functions (`life_mod_*`). Type checking is the largest part left on one thread, about 130 of 320 ms in a self-build, and the rest waits for it. Function bodies are 94 ms of that. Checked in the order of their calls, they would take about 25 ms with four cores and 14 with eight at best, but most of them add types or generic instances to shared tables. Code generation tries first without support for arrays that a function builds beside its result (`cg_map_frame`). `cg_expects_publication` predicts when a program needs it, because a wrong first try generates everything twice. Compare a new release with older ones too, not only with the last: `v2026.6-22` lost its second thread's work, and nobody noticed until `v2026.6-27`. The release benchmark measures earlier releases on the same machines for that.
3. **Track upstream Goose:** Monitor [aardappel/goose](https://github.com/aardappel/goose) for post-`v2026.6` language/stdlib changes and burn down open items in [docs/FEATURES.md](docs/FEATURES.md).
4. **Qualification & release gate:** Run `python3 scripts/qualify.py --output-dir build/qualify --jobs 8` (or `python3 scripts/bootstrap.py --verify`) before pushing compiler/runtime batches.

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
