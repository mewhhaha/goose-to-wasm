# Snapshot 89 | v2026.5-4

Snapshot 89 freezes the verified fixed-point C seed and Clang 23 PGO profile for `v2026.5-4`, landing a **`−9,455` LOC (`−12.3%`)** compiler cleanup across `selfhost/` (`76,738 → 67,283` LOC over 8 commits `52318f3..7832a1e`) while shrinking the frozen fixed-point C seed by **`−19.0%`** (`42.86 → 34.71 MB` C, `7.85 → 6.83 MB` gzipped) and the profiled `goosew` binary by **`−8.1%`** (`7.61 → 6.99 MB`) with full upstream Goose `v2026.5` conformance and runtime/compile-speed parity preserved.

## Highlights since `v2026.5-3` (Snapshot 88)

- **Lifetimes engine cleanup & `root struct` conversion (`4213d03`, `bd06203`, `7832a1e`, `−4,341` LOC):** Removed the obsolete concrete-frame lifetime mode and dead caches (standardizing on the `11,491 / 11,491`-verified class-keyed engine), unified lifetimes fingerprinting, `.isl` serialization, Tarjan SCCs, and parallel helpers, converted `Lifetimes` itself to a `root struct`, and replaced O(N) scans in `watch_chk_record_fn` with O(1) stamp arrays.
- **Native C backend cleanup & smaller output (`d0bb69b`, `−595` selfhost LOC):** Simplified native C lowering and eliminated redundant generated code, cutting emitted C size by `18%–24%` (bringing the frozen Snapshot 89 seed C down from `42.86 MB` to `34.71 MB`) with `6,712 / 6,712` (`100%`) 3-unit split-native conformance.
- **Wasm backend, optimizer & frontend deduplication (`7bc531a`, `81ac80b`):** Removed dead code, duplicate B+ trees, and LICM/index/array duplication in `codegen.goose`, and trimmed optimizer monomorphization, BCE duplication, and frontend boilerplate.
- **Checker & resident `--watch` unification (`52318f3`, `8841fca`, `−2,058` LOC):** Removed the dead `check_body` prechecker, unified validation, deduplicated the watch and core checkers, and fixed `watch_wasm` replay.

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `93dcd5a2e758e13a4ac2493b1a27ab1d818d4226ca1256e96a6f65f4daddb77e` (`34,713,463 B` C [`−19.0%` vs Snapshot 88], `6,825,254 B` gzipped [`−13.1%`]; stage 1 `c105ee679f1d…`, stage 2 = stage 3 from Snapshot 88 seed `fcc33d2ef54b…`; `fixed_point: true`, `seed_matches_sources: true`). Source bundle `bootstrap/sources.tar.gz`: `3d66efdaf7e29b9c3e7f6f7c6eaad34b527160da552a86c1d84ce21acf8dd429` (`919,904 B`, `59` files).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `907870780e22a6f68072f6fc2e79d155d60cdb6ad3feba9f43f6f75a0451a69a` (`1,154,344 B`, `−9.4%`), trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `616ed292b3efbe10b17fc88de5a73d502fb5dadabcd2759df86834807992ac97` (`6,987,048 B`, `−8.1%`; `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`494.4 s`, `--baseline build/baselines/v2026.5-3/goosew --since v2026.5-3 --jobs 8 --units-pass always`):**
  - Default conformance: **`11,489 / 11,491`** (`0` unexpected; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - 3-unit split-native conformance: **`6,712 / 6,712`** (**100.00%**, `0` failures).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Native runtime checks: **`54`** steps ok.
  - Unit tests: **`224`** ok (`skipped=2`), plus **`8 / 8`** `host/rust` (`cargo +1.99.1 test`) tests ok and plain upstream Goose `v2026.5 check selfhost/main.goose` exit `0`.
  - Release smoke tests: native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` (`7,827,339 B`) verified bit-exact via `scripts/run_wasmtime.py`.
  - Equivalence vs `v2026.5-3`: `10,526` compared, **`0` exit/stdout mismatches**, **`0` `wasm0` diffs**; `2,842` expected native C diffs (`1,421` `native0`, `1,421` `native2` from `d0bb69b`), `786` expected `wasm2` diffs (from `7bc531a`/`81ac80b`), and `190` `check` + `2` rejected error fixtures' class-mode diagnostic formatting diffs (`exit 1 == 1` from `4213d03`). [Qualification summary](qualification.json)
