# Continue here

Standing rules are in [AGENTS.md](AGENTS.md).

## Where it stands (2026-12-27)

- The latest release is [`v2026.6-38`](selfhost/results/2027-01-01/snapshot-127/README.md) (Snapshot 127), for upstream Goose `v2026.6`. Its record has the exact release steps. The last one is to [refresh the graphs in the README](bench/README.md#the-graphs-in-the-readme) from the benchmark run that the release starts. [Release notes](docs/releases) and the [snapshot records](selfhost/results) hold the history of earlier releases.
- Pair it with `wtime-aot` v0.18.59 or later, except v0.18.60 (it stops with an error on some valid programs): older versions can change a float during a call on x64, and before v0.18.53 they make wrong ARM64 code for some `-O2` programs. [`hosts.yml`](.github/workflows/hosts.yml) pins the versions that CI links and runs on x64 Linux, arm64 Linux and macOS.
- [docs/FEATURES.md](docs/FEATURES.md) lists the open differences from upstream.
- Output size: a [clean-up pass over finished bodies](selfhost/results/2026-12-25/tidy-wasm/README.md) makes `-O2` Wasm another 10% smaller. `wasm-opt -O1` from Binaryen 134 still removes about 8%, and `-Os` 19%. What is left: small functions that are called once, arguments that nothing reads, and the hand-written runtime functions, which skip the pass.

## Next priorities

1. **Make `-O2` Wasm smaller still** as described above without slowing the compiler or its output.
2. **Shorten large compiles,** first with several jobs. [The timeline of a self-build](selfhost/results/2026-12-25/snapshot-115/README.md#where-a-large-compile-spends-its-time) shows where the time goes. Since `v2026.6-30` functions are optimized on several threads, in an order that doesn't depend on their number (`opt_plan_units`), and most lifetimes are proven from summaries of functions (`life_mod_*`). Since `v2026.6-31` function bodies are checked on several threads too (`selfhost/checker_threads.goose`): circles of functions that name each other are units, a unit is checked after what it names, and each function records what it needed. The records are then followed from the roots of the program, which gives the order one thread would have had. The numbers of types, symbols and nodes differ from run to run with threads, so nothing after the checker may depend on them. An error, and a few rare cases, start the check again on one thread. A program with one very large circle of functions, such as goose-surf's host, stays on one thread there (`CHECK_WORTH`). To look for races, compile the compiler's C output with `-fsanitize=thread` and set `CHECK_SHARE_NODES` to 1, so that small programs use the threads. Code generation tries first without support for arrays that a function builds beside its result (`cg_map_frame`). `cg_expects_publication` predicts when a program needs it, because a wrong first try generates everything twice. Compare a new release with older ones too, not only with the last: `v2026.6-22` lost its second thread's work, and nobody noticed until `v2026.6-27`. The release benchmark measures earlier releases on the same machines for that. Every thread that emits bodies gets room for its share of the program. A function that needs more, such as one with a large text, is emitted again into room of its own (`cg_give_room`), so make sure that this stays rare in real programs. The lifetime check first proves functions from summaries, on several threads (`life_mod_verify_one`). A function that it can't prove goes through the full check on one thread, and so does everything that calls it, so one such function can cost half of a large compile. A walk that sets a reference again in a loop is repeated with all that the reference may lead to, until nothing changes. Errors always come from the full check, so a message never depends on what was proven.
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
