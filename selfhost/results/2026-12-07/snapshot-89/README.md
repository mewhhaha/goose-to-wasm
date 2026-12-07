# Snapshot 89 | v2026.5-4

Snapshot 89 freezes the verified fixed-point C seed and Clang 23 PGO profile for `v2026.5-4`, landing a **`−9,455` LOC (`−12.3%`)** compiler cleanup across `selfhost/` (`76,738 → 67,283` LOC over 8 commits `52318f3..7832a1e`), fixing macOS Mach-O symbol prefixing for direct `extern fn` and `export fn` C `__asm__` labels (`G_ASM_SYM`), and shrinking the frozen fixed-point C seed by **`−19.0%`** (`42.86 → 34.71 MB` C, `7.85 → 6.83 MB` gzipped) and the profiled `goosew` binary by **`−8.3%`** (`7.61 → 6.97 MB`) with full upstream Goose `v2026.5` conformance and runtime/compile-speed parity preserved.

## Highlights since `v2026.5-3` (Snapshot 88)

- **Lifetimes engine cleanup & `root struct` conversion (`4213d03`, `bd06203`, `7832a1e`, `−4,341` LOC):** Removed the obsolete concrete-frame lifetime mode and dead caches (standardizing on the `11,491 / 11,491`-verified class-keyed engine), unified lifetimes fingerprinting, `.isl` serialization, Tarjan SCCs, and parallel helpers, converted `Lifetimes` itself to a `root struct`, and replaced O(N) scans in `watch_chk_record_fn` with O(1) stamp arrays.
- **Native C backend cleanup, smaller output & macOS Mach-O symbol fix (`d0bb69b` + `G_ASM_SYM`):** Simplified native C lowering and eliminated redundant generated code, cutting emitted C size by `18%–24%` (bringing the frozen Snapshot 89 seed C down from `42.86 MB` to `34.71 MB`) with `6,712 / 6,712` (`100%`) 3-unit split-native conformance, and wrapped direct `extern fn` / `export fn` C `__asm__` labels in a portable `G_ASM_SYM` (`__USER_LABEL_PREFIX__`) macro in `native/storage.h` so Mach-O (`_`-prefixed) targets on macOS arm64 and x64 link cleanly.
- **Wasm backend, optimizer & frontend deduplication (`7bc531a`, `81ac80b`):** Removed dead code, duplicate B+ trees, and LICM/index/array duplication in `codegen.goose`, and trimmed optimizer monomorphization, BCE duplication, and frontend boilerplate.
- **Checker & resident `--watch` unification (`52318f3`, `8841fca`, `−2,058` LOC):** Removed the dead `check_body` prechecker, unified validation, deduplicated the watch and core checkers, and fixed `watch_wasm` replay.

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `73aba3bbfa775eeaeae78ecfb92022da868191d4e4f38177f8961edf3664a047` (`34,714,090 B` C [`−19.0%` vs Snapshot 88], `6,825,470 B` gzipped [`−13.1%`]; stage 1 `e8a802558047…`, stage 2 = stage 3; `fixed_point: true`, `seed_matches_sources: true`). Source bundle `bootstrap/sources.tar.gz`: `d5cdd1d45642a5a43710f6dcaf564fbab6b5316761cbe299edaea09b48cf0c49` (`919,988 B`, `59` files).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `a03214db667f7d7ff6acb9982045949903dc7c2c9a6cd424f684e3779e76f03d` (`1,154,344 B`, `−9.4%`), trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `aa1bdca19e01d59c19e89253804da5e0801dc251ef5739fa89f47368d9d86751` (`6,970,640 B`, `−8.3%`; `profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`613.6 s`, `--baseline build/baselines/v2026.5-3/goosew --since v2026.5-3 --jobs 8 --units-pass always`):**
  - Default conformance: **`11,489 / 11,491`** (`0` unexpected; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - 3-unit split-native conformance: **`6,712 / 6,712`** (**100.00%**, `0` failures).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Native runtime checks: **`54`** steps ok.
  - Unit tests: **`224`** ok (`skipped=2`), plus **`4 / 4`** `tests.test_native_c_codegen`, **`8 / 8`** `host/rust` (`cargo +1.99.1 test`) tests ok, and plain upstream Goose `v2026.5 check selfhost/main.goose` exit `0`.
  - Release smoke tests: native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` (`7,827,592 B`) verified bit-exact via `scripts/run_wasmtime.py`.
  - Equivalence vs `v2026.5-3`: `10,526` compared, **`0` exit/stdout mismatches**, **`0` `wasm0` diffs**; `2,842` expected native C diffs (`1,421` `native0`, `1,421` `native2` from `d0bb69b` + `G_ASM_SYM`), `786` expected `wasm2` diffs (from `7bc531a`/`81ac80b`), and `190` `check` + `2` rejected error fixtures' class-mode diagnostic formatting diffs (`exit 1 == 1` from `4213d03`). [Qualification summary](qualification.json)
