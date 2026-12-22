# Snapshot 107 (`v2026.6-18`)

This release targets Goose `v2026.6`. It speeds up fixed-width binary writes in `stdlib/binary.goose` and `stdlib-web/binary.goose`, extends Direct Wasm `cg_append_small` to 2–8 byte unaligned stores (ungated from `--wasm-outline`), archives the six-runner `wtime-aot v0.18.35` self-build benchmark (`629.0 ms–1.11 s`, `421–471×`), refreshes the frozen `bootstrap/` seed, and trains a fresh atomic Clang 23 PGO profile.

## Changes since `v2026.6-17`

- **Faster `stdlib/binary.goose` word writes and 8-byte Direct Wasm `cg_append_small` (`c45afad4`):**
  - Replaced byte-by-byte appends in `binary::write_{u16,i16,u32,i32,u64,i64,f32,f64}_{le,be}` (`stdlib/binary.goose` and `stdlib-web/binary.goose`) with packed fixed-size `u8[2]` / `u8[4]` / `u8[8]` `.append([...])` writes (~3× faster on native and Wasm).
  - Extended Direct Wasm `cg_append_small` in `selfhost/codegen.goose` to lower 2–8 byte fixed-array appends into a single unaligned `i32.store` / `i64.store` across `wasm32` and `--wasm-memory64`, ungated from `--wasm-outline`.
  - Added regression coverage in `tests/test_upstream_fixes.py`.
- **Six-runner `wtime-aot v0.18.35` self-build archive and README charts (`afea15dc`):**
  - Archived GitHub Actions run [`51157327261`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51157327261) (`0` rejections, all outputs reproducing `27b5d24d...`) pairing published `goosew v2026.6-17` with official `wtime-aot v0.18.35` (`629.0 ms` / `436×` on `EPYC 9V45`, `733.2 ms` / `464×` on `Xeon 6973P-C`, `803.1 ms` / `471×` on `EPYC 9V74`, and `1.03–1.11 s` / `421–465×` on `Xeon 8573C` and `EPYC 7763`), updating `README.md`, `bench/RESULTS.md`, `bench/ARCHIVE.md`, `CONTINUE.md`, and `bench/charts/self_build_release.svg`.
- **Version, seed, and PGO refresh:**
  - Bumped `GOOSE_TO_WASM_VERSION` to `v2026.6-18`, froze a fresh fixed-point C seed, and trained a fresh atomic Clang 23 PGO profile.

## Bootstrap

Start from [Snapshot 106](https://github.com/mewhhaha/goose-to-wasm/tree/v2026.6-17/bootstrap) with the new sources, Clang 23 and LLVM 23 on Linux x86-64.

```sh
r=$PWD/build/release107
.venv/bin/python selfhost/bootstrap.py --verify --cc clang-23 --jobs 8 \
  --cache-dir build/qualify-cache/bootstrap --output-dir "$r/preview"
.venv/bin/python scripts/train_bootstrap_profile.py --cc clang-23 \
  --profdata llvm-profdata --preview-build "$r/preview" --output "$r/training"
```

[Both C generations](../../../../bootstrap/proof.json) produced SHA-256 `bfcdfac4c9e2ceb88903012f492a5391077677416c7073d3bc5058beb60588fd` with atomic Clang-23 profile SHA-256 `3fa5ed9d192da43447d476bcbcd8fcf63b0ee9422505e3503f63548281dec325`. The [release bootstrap](bootstrap-default.json) verified `fixed_point: true`, `profile_used: true`, and `seed_matches_sources: true` (`goosew` SHA-256 `1a79698095a9e1032c0181ed32970e01efbdebd07881ca9bbe242af5f695069f`).

## Qualification

Pre-release CI on `c45afad4` ([`51141886682`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51141886682), [`51141885707`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51141885707)) and `afea15dc` ([`51160972548`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51160972548), [`51160972666`](https://github.com/mewhhaha/goose-to-wasm/actions/runs/51160972666)) passed `qualify / qualify`, `differential / plan`, `differential / compare (0)`, and `Deploy GitHub Pages`.

The [local qualification report](qualification.json) covers the frozen `v2026.6-18` seed and sources with `CC=clang-23` and `scripts/qualify.py --since v2026.6-17 --jobs 12 --cc clang-23`, plus output equivalence against the published `v2026.6-17` Linux x64 release binary (`5741dc4c...`):

| Check | Result |
|---|---|
| Standard contracts | 11,783 / 11,783 passed (0 failed) |
| Memory64 contracts | 4,797 / 4,797 passed (0 failed) |
| Native runtime checks | 58 / 58 passed |
| Compiler output comparison vs `v2026.6-17` | 10,881 compared, 0 differing (`174.584 s → 169.633 s`, `-2.8%`) |
| `host/rust` Wasmtime unit suite | 11 / 11 passed |
| Local differential `expand` (`--seed 1`) | 160 / 160 passed, 0 disagreements |
| Staged 33-module qualification unit suite | 385 / 385 passed (`5` skipped; [unit-rerun.txt](unit-rerun.txt)) |
| Official `wtime-aot v0.18.35` self-build (`aeb051c4`) | Direct Wasm64 (`8.60 MB`, `c58b3e8d...`) and `aot-x64` (`14.08 MB`, `f1b62d3e...` via `wtime-aot` `bad98984...`) both reproduced reference `27b5d24d...` |

As in Snapshots 104–106, running the unit stage from the 4-level nested `build/release107/qualify/bootstrap/bin/goosew` path prevented CLI runner auto-discovery on 3 runner-lookup test methods (`8` subtests). Running the same 33-module suite against `build/bin/goosew` with `goose-wasmtime`, `wtime-aot` (`v0.18.35`), `wtime-goose`, `run_wasm.mjs`, and `host/web` available resolved all 8 with `385` tests passing and `0` failures ([unit-rerun.txt](unit-rerun.txt)).
