# Snapshot 109 (`v2026.6-20`)

This release targets Goose `v2026.6`. It fixes missed lifetime errors and speeds up constant array fills and enum comparisons.

## Changes since `v2026.6-19`

- **Fixed:** with two or more jobs, the compiler could miss a lifetime error inside a recursive cycle (#62).
- **Constant arrays (#61).** `[c; N]` is one `memory.fill` in direct Wasm when every byte of `c` is equal, without a temporary.
- **Enum comparisons (#60).** `==` and `!=` on enums whose variants carry no payload compare the tags in place.
- `--help` said separate memories were the default. It now describes `--portable` correctly.
- The release workflow publishes `docs/releases/<tag>.md` as the release notes when that file exists.

## Large `--wasm-max-pages` budgets

One memory is used only when each stack can have the whole budget. For Wasm64, one budget for each stack, plus one more, has to fit in 262,144 pages (16 GiB). Otherwise the compiler uses separate memories, as every pooled build has since `v2026.6-16`, and picks one at run time for each access.

goose-text's `font_probe` has 27 stacks. It shaped 180,000 characters of Liberation Sans Bold Italic in 200 runs of 900, built with `--wasm-memory64 -O2` and `wtime-aot` v0.18.39 `--backend x64 --guard-pages`. Each time is the fastest of 6 runs of the `v2026.6-19` build. Outputs matched.

| Flags | Memories | Wasm bytes | Run ms |
|---|---|---|---|
| `--wasm-max-pages 65536` | 27 | 497,630 | 171 |
| `--wasm-max-pages 8192` | 1 | 483,893 | 52 |
| `--wasm-max-pages 65536 --wasm-sparse-stacks` | 1 | 488,230 | 56 |
| `--wasm-max-pages 65536 --wasm-fixed-regions` | 1 | 494,675 | 54 |

## Bootstrap

Start from [Snapshot 108](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-19/bootstrap) with the new sources, Clang 23.1.0 and LLVM 23.1.0 on Linux x86-64.

```sh
r=$PWD/build/release109
python3 selfhost/bootstrap.py --verify --cc clang-23 --jobs 4 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
python3 scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata-23 --preview-build "$r/preview" --output "$r/training"
cp "$r/training/bootstrap/"* bootstrap/
```

The compiler came from the official LLVM 23.1.0 archive. A `clang-23` wrapper passed `--target=x86_64-pc-linux-gnu`, the target that the profile names.

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `3643b9a53f9a478016f247292e3fab3f0651445066acb180eae64ed40480eb35`. The profile's SHA-256 is `f07b13dc277d671583606d512f2ece2a8fdd8f7c8e6261b5ddfe5928134bf4c1`. The [release bootstrap](bootstrap-default.json) reports `fixed_point`, `profile_used` and `seed_matches_sources` as true (`goosew` SHA-256 `1a857eeb41a2477ac92d57d918fd4e7d316e9899860aaa6720593578ec06e405`).

## Comparison with the published `v2026.6-19` Linux build

Four-core cloud machine, `-O2`, medians of 15 alternating runs, `wtime-aot` v0.18.39. Times include process start. [Raw data](examples.json)

| Example | Wasm bytes | `wtime-aot` executable bytes | Compile ms | Ahead-of-time run ms |
|---|---|---|---|---|
| `errors` | 17,372 → 17,372 | 53,087 → 53,087 | 9.6 → 10.1 | 0.7 → 0.7 |
| `functions` | 34,672 → 34,672 | 86,744 → 86,744 | 14.4 → 12.8 | 0.8 → 0.7 |
| `life` | 10,616 → 10,616 | 40,867 → 40,867 | 7.5 → 7.7 | 8.0 → 7.9 |
| `maze` | 12,178 → 12,178 | 40,196 → 40,196 | 8.9 → 9.5 | 0.7 → 0.8 |
| `sieve` | 5,977 → 5,753 | 30,399 → 29,850 | 7.0 → 6.9 | 1.1 → 1.1 |
| `sorting` | 33,841 → 33,841 | 78,651 → 78,651 | 14.8 → 13.3 | 74.4 → 73.4 |
| `squares` | 637 → 637 | 21,425 → 21,425 | 4.2 → 4.2 | 0.5 → 0.5 |
| `sudoku` | 6,591 → 6,030 | 31,710 → 30,873 | 7.6 → 6.9 | 11.3 → 11.4 |
| `tour` | 18,682 → 18,497 | 52,504 → 52,027 | 8.3 → 7.0 | 0.7 → 0.6 |
| `vm` | 13,734 → 13,563 | 40,702 → 40,257 | 7.6 → 7.3 | 0.7 → 0.7 |

By geometric mean, Wasm is 1.015× smaller, executables are 1.007× smaller and compiles take 1.04× less time. Run times are the same within noise. Single examples' compile times moved both ways by up to 16%, so treat the compile figure as noise too.

The frozen 82,100-line compiler `aeb051c4` built in 377.3 ms against 383.6 ms (medians of 20), and its Wasm64 module went from 8,316,531 to 8,309,605 bytes.

## Qualification

| Check | Result |
|---|---|
| Direct Wasm32 conformance, `-O0` and `-O2`, Wasmtime | 4,799 / 4,799 passed |
| Direct Wasm64 conformance, `-O0` and `-O2`, Wasmtime | 4,799 / 4,799 passed |
| Unit test files, Node 24.24.0 for the threaded ones | 53 of 57 passed |

`test_aot_wasmtime`, `test_native_wasmtime` and `test_runtime_session` need the C Wasmtime host, and `test_compiler_comparison_charts` needs matplotlib. They were not run here. Native conformance runs in the pull request's qualification job.
