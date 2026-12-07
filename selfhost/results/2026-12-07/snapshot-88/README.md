# Snapshot 88 | v2026.5-3

Snapshot 88 freezes the verified fixed-point C seed and Clang 23 PGO profile for `v2026.5-3`, bundling `-O2` native & Wasm runtime parity (`63e6900`, `0f2f1ad`), `11,491 / 11,491` (`0` failures) `forced0` class-keyed lifetime parity (`1926dd6`), plain upstream Goose `v2026.5` self-compilation parity (`8e163ba`), `squid-lang` Wasm host ABI migration (`8396dec`), and fresh `2026-12-07` pinned benchmarks ([report](../../../../bench/results/2026-12-07/v2026.5-benchmarks/README.md)).

## Highlights since `v2026.5-2` (Snapshot 87)

- **`-O2` native & Wasm runtime parity (`63e6900`, `0f2f1ad`, [2026-12-07 report](../../../../bench/results/2026-12-07/v2026.5-benchmarks/README.md)):** Optimized native C loop lowering, signed div/mod emission, bounds-check elimination proofs, and heuristic inlining cost (ignoring AST wrapper nodes while keeping explicit `inline fn` budgets exact). This cut `life` `-O2` by **`−43.4%`** (`4.42 → 2.50 ms` native, `12.29 → 6.50 ms` Wasmtime) and brought all 6 `-O2` native kernels within **`0.5%–6.7%`** of upstream Goose `v2026.5` (`sorting` `+1.2%`, `life` `+3.7%`, `mandelbrot` `+0.5%`), while zero-Clang `wtime-aot x64` beats both native Clang `-O2` builds on 4 of 6 kernels.
- **`11,491 / 11,491` (`0` failures) `forced0` class-keyed lifetime parity (`1926dd6`):** Cleared all 42 remaining `LIFE_CONCRETE_FRAMES = 0` soundness & precision disagreements (`byteview`, non-local `return`, `root struct` components, recursive `index_of` / back-edge aliasing via O(1) `first_back_sig`, class-root holder field kills, and `.isl`/`par_val` assumption serialization).
- **Upstream Goose `v2026.5` self-compilation parity (`8e163ba`):** `selfhost/main.goose` (`76,738` LOC) passes plain upstream Goose `v2026.5 check` (`rc=0`) and `build --cc clang -O2` (`rc=0`) end-to-end into a bit-exact native compiler.
- **`squid-lang` Wasm host ABI migration & `169.7k`-LOC verification (`8396dec`, `a53a0a4`):** Migrated `host/rust`, `host/wtime`, and `host/wtime-aot` to `squid-lang`'s current `env.squid_*` ABI, and verified frozen `squid-lang@c5f37457` (`169.7k` LOC): `67.3×` (`selfhost`) and `18.0×` (`squid-lang`) faster single-core check vs upstream `v2026.5`, bit-exact resident `--watch` (`115–119 ms` on `selfhost`, `366–372 ms` on `squid-lang`), and bit-exact `--jobs 1 == --jobs 8` native C emit (`2.04 s` `-O0` / `2.18 s` `-O2`, 16u split Clang `3.35 s` `-O0` / `14.80 s` `-O2`).

## Bootstrap and qualification

- **Fixed-point C seed (`bootstrap/seed.c.gz`):** `c_sha256` `fcc33d2ef54b79d924f8ff3caf50b1e049211e5088265e0438649a0e19798e2c` (`42,858,698 B` C, `7,851,195 B` gzipped; stage 2 = stage 3 from Snapshot 87 seed `e6d29dab…`; `fixed_point: true`, `seed_matches_sources: true`).
- **Clang 23 PGO profile (`bootstrap/profile.profdata`):** `data_sha256` `5561e332d4a18e46171013c925f9fd9dfe05007bf72f46dd94758f6382108477`, trained via `scripts/train_bootstrap_profile.py` (excluding timed benchmark programs). Verified default profiled bootstrap executable SHA-256: `addefb3e213a6b68d147a5b7892b4d3bb731d1e351663d6bc10a556109b1ee86` (`profile_used: true`, `fixed_point: true`, `seed_matches_sources: true`). [Default bootstrap receipt](bootstrap-default.json)
- **Qualification (`503.2 s`, `--since v2026.5-2 --jobs 8 --units-pass always`):**
  - Default conformance: **`11,489 / 11,491`** (`0` unexpected; only 2 documented frozen wasm32 `5e21f78e5a` rows).
  - 3-unit split-native conformance: **`6,712 / 6,712`** (**100.00%**, `0` failures).
  - Memory64 conformance: **`4,773 / 4,779`** (`0` unexpected; 6 documented 32-bit capacity rows).
  - Native runtime checks: **`54`** steps ok.
  - Unit tests: **`224`** ok (`skipped=2`), plus **`8 / 8`** `host/rust` (`cargo +1.99.1 test`) tests ok and plain upstream Goose `v2026.5 check selfhost/main.goose` exit `0`.
  - Release smoke tests: native `--run`, Direct Wasm (`--run` + Node), `host/web/demo/demo.goose`, and self-hosted portable Wasm64 `goosew.wasm` verified via `scripts/run_wasmtime.py`.
  - Equivalence vs `v2026.5-2`: `10,526` compared (`46.782 → 46.223 s`), `444` expected codegen diffs (`218` `native2`, `155` `native0`, `71` `wasm2`), **`0` `wasm0`/`check` diffs**, and **`0` exit/stdout/stderr mismatches**. [Qualification summary](qualification.json)
