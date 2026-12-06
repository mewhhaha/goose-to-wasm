# Continue here

Standing rules are in [AGENTS.md](AGENTS.md).

## Where it stands (2026-12-06)

- **Latest release: `v2026.5-2` (Snapshot 87, [record](selfhost/results/2026-12-04/snapshot-87/README.md)):**
  - Synced to upstream Goose **`v2026.5`** (`3fcfb2fd`): **`11,489 / 11,491`** conformance (`0` unexpected; only 2 documented frozen wasm32 rows), **`6,712 / 6,712`** (`100.00%`) 3-unit split-native conformance, **`4,773 / 4,779`** memory64 conformance (`0` unexpected), `54` native checks ok, and `222` unit tests ok.
  - Fixed-point C seed (`bootstrap/seed.c.gz`, `c_sha256` `e6d29dab02ca…`) and retrained Clang 23 PGO profile (`bootstrap/profile.profdata`, `6ac010ef4a9c…`, verified executable `403c39e6a275…`).
  - Downstream split `clang-23` `-O0` builds (`f099476`, [report](bench/results/2026-12-04/clang-compile-speed/README.md)): **`2.94×–3.74×`** faster (`146.7k`-LOC `squid-lang` 16u `11.27 → 3.01 s`, `selfhost` 8u `5.56 → 1.53 s`), `-O2` **`−8.3%` to `−12.2%`** faster with zero runtime regression.
  - `goosew` C backend & cold lifetime solver (`caa263b`, [report](bench/results/2026-12-04/goosew-compile-speed/README.md)): `−2.0%` to `−16.2%` wall / `−13.5%` to `−45.0%` C backend / up to `−8.2%` peak RSS across `selfhost` and `squid-lang`.
- **Fresh `v2026.5` head-to-head benchmarks ([report](bench/results/2026-12-06/v2026.5-benchmarks/README.md)):**
  - Everyday `-O2` dev loop (8 examples, CPU 7): **`4.49 ms`** median Direct Wasm (**`18.6×` faster**) and **`14.3 ms`** median zero-Clang `wtime-aot x64` standalone native ELF (**`5.8×` faster native-to-native**) vs **`83.6 ms`** upstream Goose `v2026.5` native Clang.
  - Large codebases (`selfhost` `76.1k` LOC & frozen `squid-lang` `85cd9607` `148.2k` LOC): **`24.2×`** (`0.50 s` vs `12.13 s`) and **`30.4×`** (`1.85 s` vs `56.28 s`) faster single-core `wait4` CPU check vs upstream `v2026.5` with `2.1×–2.8×` less RAM; `selfhost` standalone `wtime-aot x64` ELF builds in **`0.82 s`** (`-O0`) / **`1.07 s`** (`-O2`) (`0.77 s` `aarch64` `-O0`); 8-unit split Clang `-O0` (`1.42 s`) beats monolithic 1-unit Clang (`5.60 s`) by **`3.9×`**; bit-exact resident `--watch` runs in **`115–120 ms`** on `selfhost` and **`376 ms*`** on `squid-lang`.
- **Wasm hosts (`host/rust`, `host/wtime`, `host/wtime-aot`):**
  - Migrated to `squid-lang`'s current `env.squid_*` ABI (`squid_goose_main`, `squid_copy_flat`, `squid_open_regular_sized`, `squid_open_regular_nofollow_sized`, `squid_lstat_kind`, and `squid_emit_pool_*` / `squid_persist_*` single-process stubs).

## Next priorities

1. **Keep sibling checkouts (`../squid-lang`, `../wtime`, upstream Goose) strictly read-only** and measure frozen archived inputs.
2. **Track upstream Goose:** Monitor [aardappel/goose](https://github.com/aardappel/goose) for post-`v2026.5` language/stdlib changes and burn down open items in [docs/FEATURES.md](docs/FEATURES.md).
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
