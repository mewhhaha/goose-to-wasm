# Lazy `g_pool_init` Virtual Region Mapping (`2026-12-03`)

## Summary

`g_initialize()` previously called `g_pool_init` for every global slice/value pool in a native Goose executable, eagerly mapping **2** virtual 2 GiB regions per pool (owner + freelist). On `squidc` (`583` global pools), every process invocation performed **`1,166` eager 2 GiB region mappings (`4,668` `mmap`/`mprotect`/`madvise`/`munmap` syscalls)** before `main()` even ran — costing `7.58 ms` just for `squidc --help` and ~16% of wall time on small-to-medium compilations.

This change makes pool virtual region mapping lazy in [`native/pools.h`](../../../native/pools.h):

1. **`g_pool_init`:** Records `owner = g_region_slot(slot)` and `freelist = g_region_slot(slot + 1)` without mapping either region (`0` regions mapped on startup).
2. **`g_pool_require`:** Lazily calls `g_region_map(region)` on first non-empty write/read, and restores `region->entry = region->stack.top` if a watermark restore cleared `entry`.
3. **`g_pool_slice_resize`:** Fast-returns on empty-to-empty (`!count && !old.len`), maps only the owner region (`g_array_place`) for fresh growth (`owner->free_count == 0`) or tail regrow, and maps `freelist` lazily only on actual frees or freelist reuse.
4. **`g_pool_image_read`:** Skips `g_pool_require` when `bytes == 0`.
5. **Unit coverage:** Extended [`native/tests/lazy_regions.c`](../../../native/tests/lazy_regions.c) to verify zero-region `g_pool_init`, zero-len resize, owner-only first allocation, lazy freelist mapping on first free, and watermark-restore + re-free safety under ASan/UBSan.

## Environment & Pinned Inputs

| Item | Identity |
|---|---|
| Host | AMD Ryzen 7 7800X3D (8C/16T), Linux `7.3.5-2-cachyos`, `/usr/bin/clang-23` (`clang version 23.1.5`) |
| Baseline (`v2026.4-15`) | `goosew` `v2026.4-15` (`975fdaa45240…`) compiling frozen `squid-lang` `22baae793b7b` to native C + `clang-23 -O2` |
| Candidate (Batch 2) | Qualified `goosew` (`c_sha256: 4a46ade7d70d…`, `fixed_point: true`) compiling the identical frozen `squid-lang` `22baae793b7b` with the same `clang-23 -O2` flags |
| Workload & raw data | Frozen `squid-lang` `22baae793b7b` (`squidc --help`, 15 rounds; 7 `.sq` benchmarks, 7 alternating paired rounds each). Raw data: [`results.json`](results.json). Host loadavg `13.67 → 12.73`. |

## Results: `squidc` Process Wall Time & VM Syscalls

All 7 compiled `.wasm` outputs were **100% SHA-256 bit-identical** between baseline and candidate `squidc`.

| Workload | `v2026.4-15` Wall | Batch 2 Wall | Wall Δ | Mapped 2 GiB Regions (`mmap` = `munmap` = `mprotect` = `madvise`) |
|---|---:|---:|---:|---:|
| `squidc --help` (15 rounds) | `7.58 ms` | **`1.20 ms`** | **`−84.2%` (`6.34×`)** | `1,167 → 5` (**`−99.6%`**, `4,668 → 20` syscalls) |
| `benchmarks/idiomatic/fibonacci.sq` | `28.56 ms` | **`24.73 ms`** | **`−13.4%`** | `1,314 → 514` (**`−60.9%`**) |
| `benchmarks/case-studies/pack.sq` | `34.08 ms` | **`28.82 ms`** | **`−15.4%`** | — |
| `benchmarks/plb/squid/secp256k1.sq` | `46.17 ms` | **`40.83 ms`** | **`−11.6%`** | — |
| `benchmarks/plb/squid/json_serde.sq` | `55.43 ms` | **`49.05 ms`** | **`−11.5%`** | — |
| `examples/ecs.sq` | `35.71 ms` | **`32.17 ms`** | **`−9.9%`** | — |
| `benchmarks/ripgrep/scan.sq` | `54.67 ms` | **`51.12 ms`** | **`−6.5%`** | — |
| `benchmarks/case-studies/csv311.sq` | `64.11 ms` | **`60.17 ms`** | **`−6.1%`** | `1,321 → 537` (**`−59.3%`**) |

> [!NOTE]
> `squidc`'s internal `main()` timer increases by `~0.5–2.1 ms` (e.g. `18.73 → 20.45 ms` on `fibonacci.sq`) because the ~509 regions actually used are now mapped on first touch inside `main()` instead of inside `g_initialize()` before `main()` starts, while ~657–800 unused pool/freelist regions (`~2,600–3,200` VM syscalls) are eliminated altogether, cutting end-to-end process wall time by `−3.55` to `−6.38 ms` across all 7 projects.

## Qualification (`scripts/qualify.py --jobs 8`, `1,903.1 s`)

- `bootstrap --verify`: exit `0`, `fixed_point: true` (`c_sha256: 4a46ade7d70d…`)
- `conformance`: `10,790 / 10,801` (`0` unexpected, `11` open known gaps)
- `conformance-native-units-3`: `6,015 / 6,022` (`0` unexpected, `7` open known gaps)
- `conformance-memory64`: `4,771 / 4,779` (`0` unexpected, `8` open known gaps)
- `native-checks`: `54 steps ok` (`18.5 s`, including `lazy_regions.c` under ASan/UBSan)
- `equivalence` vs `v2026.4-15`: `10,061` compared, **`0` non-native diffs** (`native0`: `1,421`, `native2`: `1,421` from `native/pools.h` + Batch 1 C changes)
- `unit-tests`: `217 / 217` OK (`skipped=2`)
