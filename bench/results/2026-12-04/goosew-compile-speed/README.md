# `goosew` Compile-Time Breakthrough (`2026-12-04`, Batch 6)

## Summary

Sub-phase profiling of `goosew` (after Batch 5 `f099476`) on `146.7k`-LOC `squid-lang` (`9fe2ce135ffd`), `79.0k`-LOC frozen `blot2-head-probe`, and `selfhost/main.goose` showed two primary compile-time bottlenecks:

- **Native C backend (`selfhost/codegen_c.goose`):** Three separate full-AST walks (`cc_collect_captures`, `mark_located_functions`, and `cc_compute_needs_env`) plus repeated `out.append(...)` reallocations during final C assembly accounted for >60% of `--jobs 8` `backend_ns` (`152 ms` serial overhead vs `35 ms` parallel emit on `squid-lang`).
- **Cold lifetime checker (`selfhost/checker_lifetimes.goose`, ~70% of total compile time):** Unconditional post-scans over all `2.26M` AST nodes (`life_check_defer_named_results` and `life_check_named_result_conversions`), redundant hashing/re-probing in `life_intern_pair` and bulk `assume_slots` hydration, per-wave copying of ~7+ MB of read-only arrays (`node_flags`, `hold_flags`, `sym_flags`, `type_flags`, `scope_has_cell`, `type_exact_canon`, `holder_glob_idx`, `index_types`, plus dead `size_classes`/`relative_storage` copies) per parallel validation worker, and 5 global discovery passes caused by uncertified local frames and recursive SCCs converging one global pass at a time.

Four changes across [`selfhost/codegen_c.goose`](../../../selfhost/codegen_c.goose) and [`selfhost/checker_lifetimes.goose`](../../../selfhost/checker_lifetimes.goose) address these bottlenecks with **100% SHA-256 bit-exact outputs (`0 / 10,526` equivalence diffs vs Batch 5 `f099476`)**:

1. **Fused single-pass native C capture/location/env analysis + pre-sized C assembly (`selfhost/codegen_c.goose`):** Replaces the three separate AST walks with `cc_analyze_tree` / `cc_analyze_functions` + compact `(edge_caller, edge_callee)` capture-edge fixpoint (also fixing a latent `changed = cc_capture_call(...)` overwrite), and pre-sizes the final C buffer once with `gp_grow_u8(out, final_out_len)` + `copy_from(...)`.
2. **Guarded lifetime post-scans + zero-overhead solver micro-wins (`selfhost/checker_lifetimes.goose`):** Guards `life_check_defer_named_results` with `if !l.any_defer { return; }` iterating `all_fns[..]` instead of `p.nodes`, guards `life_check_named_result_conversions` via a fast scan of `p.types` for self-relative refs, memoizes `life_typed_set` in `life_class_answer`, eliminates duplicate hashing/L1 probes in `life_intern_pair` / `life_intern_list_miss`, and directly populates `assume_l1` on bulk `assume_slots` inserts.
3. **Zero-copy read-only `const [>..]&` references in `Lifetimes` / `LifeParValCtx` (`selfhost/checker_lifetimes.goose`):** Shares `type_flags`, `sym_flags`, `node_flags`, `scope_has_cell`, `hold_flags`, `type_exact_canon`, `holder_glob_idx`, and `index_types` zero-copy across `life_par_val_worker` invocations (mutated only during prep via `LifePrepBufs`), eliminates dead `size_classes` / `relative_storage` worker copies via `l.type_flags`, and tunes `life_par_validate` slabs with zero bucket overflows across all workloads (`−2.0%` to `−8.2%` peak RSS on `--jobs 8`).
4. **In-place local frame and closed-SCC fixpoint settlement in `life_class_eval` (`selfhost/checker_lifetimes.goose`):** Bounds local retry (`settle_iter < 2`) for non-cyclic frames failing `can_cert_clean` and bounded local SCC fixpoint iteration (`settle_iter < 4`) at closed SCC heads (`child_min_back == my_chain`), tracking `scc_members` (including global-root-dependent and uncertified callees) and per-iteration `disc_w0`/`outer_dw0` work accounting. Drops discovery passes from `5 → 4` on `squid-lang`/`blot2` and `4 → 3` on `selfhost`.

## Environment & Pinned Inputs

| Item | Identity |
|---|---|
| Host | AMD Ryzen 7 7800X3D (8C/16T), Linux `x86_64`, `clang version 23.1.5` |
| Build mode | Matched single-TU unprofiled `clang-23 -std=gnu11 -O2 -pthread -lm` (`profile_used: false`) |
| `v2026.5-1` reference | Single-TU unprofiled `v2026.5-1`, binary SHA-256 `3cd6b37bf2a4…` |
| `b5` baseline (`f099476`) | Qualified single-TU unprofiled Batch 5, binary SHA-256 `b62359235de1…` |
| `b6` candidate (Batch 6) | Qualified single-TU unprofiled Batch 6 (`fixed_point: true`), binary SHA-256 `42d5842ac7ca…` |
| Workloads | Frozen read-only `squid-lang` `9fe2ce135ffd` (`146.7k` LOC, `--header`), frozen `blot2-head-probe` (`79.0k` LOC, `--header`), `selfhost/main.goose` (`--target c` & `--target wasm-direct --wasm-memory64`). Raw data: [`results.json`](results.json). |

## Paired Results (5 Alternating Rounds, Median, ms)

All 10 workloads verified **100% SHA-256 bit-identical** (`b5 == b6` on every C and Wasm64 workload, `v2026.5-1 == b6` on `selfhost-wasm64`, and `--jobs 1 == --jobs 8`).

| Workload | `b5` wall | `b6` wall | Wall Δ | `b5` CPU | `b6` CPU | CPU Δ | `b5` life | `b6` life | Life Δ | `b5` be | `b6` be | Backend Δ | `v2026.5-1` wall | `b6 / v2026.5-1` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`squid-c-O0-j8`** | `2,823.1` | **`2,767.4`** | **`−2.0%`** | `4,430.3` | **`4,146.5`** | **`−6.4%`** | `1,852.6` | `1,856.5` | `+0.2%` | `300.0` | **`188.6`** | **`−37.1%`** | `2,893.3` | **`−4.4%`** |
| **`squid-c-O0-j1`** | `3,339.8` | **`2,798.6`** | **`−16.2%`** | `3,249.0` | **`2,706.6`** | **`−16.7%`** | `2,173.9` | **`1,847.0`** | **`−15.0%`** | `450.1` | **`314.8`** | **`−30.1%`** | `3,228.3` | **`−13.3%`** |
| **`squid-c-O2-j8`** | `3,205.6` | **`2,825.8`** | **`−11.8%`** | `4,903.4` | **`4,238.3`** | **`−13.6%`** | `2,131.3` | **`1,763.2`** | **`−17.3%`** | `277.1` | **`239.8`** | **`−13.5%`** | `3,160.4` | **`−10.6%`** |
| **`blot2-c-O0-j8`** | `1,932.8` | **`1,780.1`** | **`−7.9%`** | `3,183.5` | **`2,851.0`** | **`−10.4%`** | `1,289.2` | **`1,243.4`** | **`−3.6%`** | `188.1` | **`103.4`** | **`−45.0%`** | `1,981.8` | **`−10.2%`** |
| **`blot2-c-O0-j1`** | `2,160.5` | **`2,050.2`** | **`−5.1%`** | `2,099.4` | **`2,006.3`** | **`−4.4%`** | `1,404.5` | **`1,318.9`** | **`−6.1%`** | `281.1` | **`217.4`** | **`−22.7%`** | `2,112.2` | **`−2.9%`** |
| **`blot2-c-O2-j8`** | `2,052.3` | **`1,861.8`** | **`−9.3%`** | `3,322.7` | **`3,002.6`** | **`−9.6%`** | `1,391.2` | **`1,215.3`** | **`−12.6%`** | `187.8` | **`122.3`** | **`−34.9%`** | `2,068.0` | **`−10.0%`** |
| **`selfhost-c-O0-j8`** | `633.2` | **`601.2`** | **`−5.1%`** | `1,227.2` | **`1,121.4`** | **`−8.6%`** | `384.6` | **`341.7`** | **`−11.2%`** | `54.8` | **`43.8`** | **`−20.2%`** | `691.2` | **`−13.0%`** |
| **`selfhost-c-O0-j1`** | `767.1` | **`709.2`** | **`−7.5%`** | `752.1` | **`697.5`** | **`−7.3%`** | `454.6` | **`408.2`** | **`−10.2%`** | `113.5` | **`98.0`** | **`−13.7%`** | `749.6` | **`−5.4%`** |
| **`selfhost-c-O2-j8`** | `816.1` | **`696.3`** | **`−14.7%`** | `1,441.3` | **`1,318.1`** | **`−8.5%`** | `449.4` | **`347.7`** | **`−22.6%`** | `109.3` | **`77.5`** | **`−29.1%`** | `780.9` | **`−10.8%`** |
| **`selfhost-wasm64-O0-j8`** | `646.4` | **`549.5`** | **`−15.0%`** | `1,294.4` | **`1,098.9`** | **`−15.1%`** | `394.2` | **`333.1`** | **`−15.5%`** | `29.4` | **`29.1`** | `−1.1%` | `665.0` | **`−17.4%`** |

- **Peak RSS (`--jobs 8` medians):** `squid-c-O0-j8` `1,656.4 → 1,520.9 MB` (**`−8.2%`**, `−135.5 MB`), `blot2-c-O0-j8` `1,277.7 → 1,212.2 MB` (**`−5.1%`**), `selfhost-wasm64-O0-j8` `483.1 → 463.4 MB` (**`−4.1%`**), `blot2-c-O2-j8` `1,369.0 → 1,317.9 MB` (**`−3.7%`**), `squid-c-O2-j8` `1,650.1 → 1,600.6 MB` (**`−3.0%`**).

## Preserved Rejected Experiments

1. **Inflated L1 hash caches + `3×` load factor + `LifeAssume.slot` (`huge_l1`):** Scaling `list_l1`/`assume_l1`/`summary_l1` to `65536` and `list2_l1`/`atom_l1` to `32768` for `p.nodes.len >= 131072`, raising `list_slots`/`atom_slots` load headroom to `3×`, and adding an `i32 slot` field to `LifeAssume` helped `squid-O0-j1` (`life −46.2 ms`), but regressed `selfhost-O0-j8` (`life +24.4 ms`, `+6.9%`; wall `+8.7%`), `squid-O0-j8` (`life +39.9 ms`, `+2.2%`), and `blot2-O0-j1` (`life +26.5 ms`, `+2.2%`) due to ~6 MB L1 zeroing overhead, L2 cache thrashing, and breaking `LifeAssume` 32-byte packing. Reverted while keeping the zero-overhead wins (`life_typed_set` memoization, `life_intern_pair` no-rehash, direct `assume_l1` population).
2. **Over-tightened `life_par_validate` output slabs (`s3c`):** Cutting `g_cap` to `1024`, `a_cap` to `4096`, and `e_cap` to `l.effects.len / max_buckets + 2048` caused 2 bucket overflows on `squid` wave 4 and 1 each on `selfhost` waves 2 and 3, spilling those buckets to serial validation. Restored safe zero-overflow capacities (`g_cap=8192`, `a_cap=8192`, `e_cap=(l.effects.len * 3) / (max_buckets * 2) + 4096`), verified `0` overflows across all 6 waves on all 3 workloads.
3. **Keying local SCC settlement on sticky `rec1 != 0` with `settle_iter < 6` (`s3d`):** Treating every frame with sticky `recursive_call == true` as an SCC head caused unnecessary re-iterations on non-cyclic calls to previously recursive frames (`squid-O0-j1` `3,117.0 ms` vs `2,948.5 ms` CPU, `blot2-O0-j8` `3,261.3 ms` vs `3,047.8 ms` CPU). Replaced with exact `child_min_back == my_chain` and `settle_iter < 4`.

## Qualification (`scripts/qualify.py --since f099476 --jobs 8`, `380.2 s`)

- `bootstrap --verify`: exit `0`, **`fixed_point: true`** (`d97cf3acaeb2…`), `profile_used: false`
- `conformance`: `11,489 / 11,491` (`0` unexpected)
- `conformance-native-units-3`: **`6,712 / 6,712`** (`0` unexpected)
- `conformance-memory64`: `4,773 / 4,779` (`0` unexpected)
- `native-checks`: `54 steps ok` (ASan/UBSan clean)
- `output_equivalence` vs Batch 5 (`f099476`): **`0 / 10,526` differing** (`100%` bit-exact across Wasm, memory64, check, and native C)
- `output_equivalence` vs `v2026.5-1`: **`0` non-native diffs** (`1,421` `native0` + `1,421` `native2` from Batch 5)
- `unit-tests`: **`222 / 222` ok**
