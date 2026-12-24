# Snapshot 111 (`v2026.6-22`)

This release targets Goose `v2026.6`. It adds a Linux host written in Goose, a warning about slow memory layouts, and faster indexing for large sparse data stacks.

## Changes since `v2026.6-21`

- **Linux host (#67, #70, #71).** `host/linux` ships in the release bundles, with Unix sockets, UDP, TCP servers, netlink, shared memory and polling. It needs `wtime-aot` v0.18.43 for `--host`. `linux_poll` was renamed to `linux_poll_us` when its unit changed to microseconds, so a mismatched `linux.goose` fails to link.
- **Layout warning (#69).** `goosew` warns when `--wasm-max-pages` forces separate memories, and names the largest budget that fits.
- **Large sparse stacks (#66).** With at least 256 MiB reserved for each stack, global growable arrays are indexed from constants. Records of a few scalar fields pass between internal functions in locals. `--wasm-names` and `--unsafe-no-index-checks` are new, and off by default.

## Bootstrap

Start from [Snapshot 110](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-21/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release111
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
python3 selfhost/bootstrap.py --verify --cc clang-23 --output-dir "$r/default"
```

The compiler came from the official LLVM 23.1.0 archive. A `clang-23` wrapper passed `--target=x86_64-pc-linux-gnu`, the target that the profile names.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `95e79e3b8521a68c253bc8382cd4fe8463bb4803ad05276444651a3f565e636e`. The profile's SHA-256 is `f4b02bec0a61e7425c233627194569d39bd3bf06bba967c2dd10887f4ec4b641`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `5f7225ebef97b23e87c489df70b75f05ba7eecf685705cbe0c06bc94d1c17d86`).

## Comparison with the published `v2026.6-21` Linux build

Four-core cloud machine, `-O2`, medians of 15 alternating runs. Times include process start. All ten Wasm files are byte-identical, so their run times were not measured. [Raw data](examples.json)

| Example | Wasm bytes | Compile ms |
|---|---|---|
| `errors` | 17,372 | 7.5 → 7.1 |
| `functions` | 34,672 | 9.8 → 9.8 |
| `life` | 10,616 | 5.5 → 5.6 |
| `maze` | 12,178 | 7.0 → 6.9 |
| `sieve` | 5,753 | 5.7 → 5.6 |
| `sorting` | 33,841 | 9.3 → 9.2 |
| `squares` | 637 | 4.1 → 3.6 |
| `sudoku` | 6,030 | 5.7 → 6.1 |
| `tour` | 18,497 | 6.1 → 6.0 |
| `vm` | 13,563 | 5.8 → 5.5 |

Compile times are the same within noise.

## Qualification

`scripts/qualify.py` ran on the release's compiler sources with Node 24, Wasmtime and `wtime-aot` v0.18.43.

| Check | Result |
|---|---|
| Bootstrap fixed point | passed |
| Conformance | 11,787 / 11,787 passed |
| Direct Wasm64 conformance | 4,799 / 4,799 passed |
| Native checks | 58 passed |
| Unit tests | 395 run, 12 skipped. Four failed because of the test setup and passed when rerun |
| Output compared with `v2026.6-21` | 9 of 10,885 builds differ, all Wasm at `-O2`. They are 25 to 48% smaller and behave the same in Wasmtime |
| Sparse stacks with 256 MiB each | 75 programs behave the same as with the default layout, built with `wtime-aot` |

Three of the four unit test failures needed a `.venv` that the worktree didn't have. The fourth looked for `scripts/run_wasm.mjs` near a compiler in an unusually deep build directory.

`tests/test_linux_host.py` passes on x64 and for arm64 under qemu. IPv6 and real arm64 hardware were not tested.
