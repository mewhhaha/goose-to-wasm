# Resident `--watch`, lifecycle compaction, and direct-AOT cache batches (`2026-12-02`)

![Resident --watch, 25-edit long-session, and direct-AOT cache results vs v2026.4-13](watch-and-aot-speedup.svg)

Executed from the consolidated 4-model (`GPT-6.2-Sol`, `GPT-6.2-Astra`, `Opus 5.5`, `Fable 5.2`) review roadmap on `main` following `v2026.4-13`.

## Pinned sources, toolchain, and binaries

- **Frozen `squid-lang` (formerly Blot2) tree** (`build/blot2-head-probe`, read-only, 79.0k LOC, §5.2 `finishReflection` patch): `f887cd5df6b7c1b7e66d2d8064b360bf58f6fc72a7b6f62429f40a6e1611cdc9`
- **Frozen stdlib** (`build/snapshot79/stdlib-190ba2e`): `0e55e384d1c0c5d016cef7ff388babfe51c5c2f769b13e6c6b0e815616b6c075`
- **Toolchain:** Clang 23.1.5 (`-std=gnu11 -O2`, matched unprofiled 8-unit bootstrap builds, no PGO), `taskset -c 0-7`, `host/wtime-aot/target/release/goose-wtime-aot` for direct `--target aot-x64`
- **Baseline binary (`v2026.4-13`, commit `734713a`):** `build/baselines/v2026.4-13/goosew` · `sha256: a41f7a25e2811d2e30dc96198e40fe4ab223bdbb231def52c10c6565951109cd`
- **Batch A (`4fcd5aa`):** `sha256: 9468f408c1280573` (qualified in `151.4 s`, `0 / 10,061` equivalence diffs, fixed-point bootstrap)
- **Batch B (`182deee`):** `sha256: 9798972a3ee01b20` (qualified in `153.2 s`, `0 / 10,061` equivalence diffs, fixed-point bootstrap)
- **Batch C (`891f726`, final `HEAD`):** `sha256: c4b297454c77f957d8ea0ee343cb76bc69f99971504b087dc11c04be8924a5a5` (qualified in `160.7 s`, `0 / 10,061` equivalence diffs, fixed-point bootstrap, `10,790 / 10,801` conformance [0 unexpected], `4,771 / 4,779` memory64 [0 unexpected], 54/54 native checks, 31/31 incremental cache tests)

All paired timings alternate execution order across 5 rounds pinned to `taskset -c 0-7` and verify 100% SHA-256 bit-identical Wasm, C, and x64 outputs on every round.

---

## Cumulative 5-round paired `--watch` results (`final-watch.json`, `v2026.4-13` vs `891f726`)

Measured on quiet-to-moderate host load (`2.11 → 4.55`), `-O0`, 8 jobs, 100% bit-exact Wasm on every step and round:

| Project & edit step | `v2026.4-13` wall | `891f726` wall | Speedup / Δ | Phase breakdown (`v2026.4-13 → 891f726`) | Reused bodies (`typed` / `wasm`) |
|---|---:|---:|---:|---|---|
| `squid-lang` `compile.goose` scalar | 263.1 ms | **224.7 ms** | **1.17× (−14.6%)** | `tc 151.7→125.1` · `life 37.6→27.9` (−25.8%) · `cg 29.0→26.8` | `5,570→6,919` / `5,535→6,879` |
| `squid-lang` `compile.goose` structural | 338.1 ms | **289.4 ms** | **1.17× (−14.4%)** | `tc 151.2→120.1` · `life 88.2→75.3` (−14.6%) · `cg 32.6→32.1` | `5,570→6,967` / `5,493→6,878` |
| `squid-lang` `check/check.goose` (932 KiB) scalar | 301.7 ms | **296.9 ms** | **1.02× (−1.6%)** | `tc 169.2→172.6` · `life 37.8→33.7` · `cg 33.4→30.9` | `4,933→6,201` / `4,869→6,199` |
| `squid-lang` `core` (235 KiB) rotating edit #3 | 292.5 ms | **240.6 ms** | **1.22× (−17.7%)** | `tc 167.9→127.4` · `life 35.2→31.2` · `cg 36.1→26.5` (−26.6%) | `4,856→6,874` / `4,793→6,866` |
| `squid-lang` rotate back to `compile.goose` #4 | 307.6 ms | **229.4 ms** | **1.34× (−25.4%)** | `tc 168.8→118.4` (−29.9%) · `life 38.4→28.7` · `cg 34.2→29.3` | `4,856→6,977` (+43.7%) / `4,825→6,888` |
| `squid-lang` declaration-signature edit (re-prime) | 449.3 ms | 544.7 ms | 0.82× (+21.2%) | `tc 321.5→371.0` (records +1,407 newly replayable bodies) | `0→0` / `0→0` |
| `selfhost/` `driver.goose` scalar | 142.9 ms | **105.1 ms** | **1.36× (−26.4%)** | `tc 60.8→44.5` (−26.8%) · `life 22.6→13.2` (−41.6%) · `cg 18.0→13.2` | `2,163→2,296` / `2,124→2,255` |
| `selfhost/` `driver.goose` structural | 197.7 ms | **168.0 ms** | **1.18× (−15.0%)** | `tc 56.0→44.9` · `life 73.8→64.7` · `cg 19.7→14.3` (−27.4%) | `2,163→2,296` / `2,100→2,243` |

*Note on prime & declaration-edit builds:* Prime builds (`squid-lang`: `1,667.6 → 1,769.7 ms`, `+6.1%`; `selfhost`: `612.4 → 629.0 ms`, `+2.7%`) and explicit declaration-signature edits (`449.3 → 544.7 ms`) record ~1,400 additional mutually-recursive, constant-referencing, and rotating-edit functions into `watch_chk_*`, paying a one-time recording cost so every subsequent body edit replays `6,919–6,977` bodies instead of decaying to `4,856`.

---

## 25-edit long-session lifecycle on 932 KiB `check/check.goose` (`batchC-longsession.json`)

Consecutive scalar body edits to `squid-lang`'s largest file (`check/check.goose`, 932 KiB, 825 functions), `taskset -c 0-7`, `-O0`, 8 jobs, 100% bit-exact across all 26 builds (prime + 25 edits):

| Metric | `v2026.4-13` (`734713a`) | `891f726` (Batches A–C) | Delta |
|---|---:|---:|---:|
| Full-cache wipes across 25 edits | **1** (at edit 19) | **0** (`[]`) | Eliminated |
| Edit 19 wall time | 515.8 ms | **309.8 ms** | **−39.9%** (`−206.0 ms`) |
| Edit 19 reused parse / typed / Wasm | `0` / `0` / `0` | **`171` / `6,204` / `6,204`** | Full reuse preserved |
| Peak (max) edit wall time | 515.8 ms | **389.9 ms** | **−24.4%** |
| Median edit wall time (edits 1–25) | 322.7 ms | **314.1 ms** | **−2.6%** |
| RSS across edits 5 → 10 → 15 → 20 → 25 | `1,208 → 1,295 → 1,383 → 1,439 → 1,439 MiB` (wiped at 19) | **`1,484 → 1,506 → 1,508 → 1,512 → 1,515 MiB`** | Flat plateau (`+30.5 MiB` across 20 edits, 0 wipes) |

---

## Direct `--target aot-x64 --cache-dir` warm rebuilds (`final-aot-cache.json`)

5-round alternating paired warm unchanged rebuilds invoking `goose-wtime-aot` directly (`taskset -c 0-7`, 100% bit-exact x64 executables):

| Workload | `v2026.4-13` wall | `891f726` wall | Speedup / Δ | `--cache-dir` intermediate-Wasm hits |
|---|---:|---:|---:|---|
| `selfhost/` `--target aot-x64 --wasm-memory64 -O0 --jobs 8` | 853.8 ms | **443.1 ms** | **1.93× (−48.1%)** | `0/5 → 5/5` |
| `examples/sorting.goose` `--target aot-x64 -O2` | 30.2 ms | **19.4 ms** | **1.56× (−35.7%)** | `0/5 → 5/5` |

---

## Cumulative 5-round paired cold one-shot results (`final-cold.json`)

Matched unprofiled Clang-23 `-O2`, 5 alternating rounds, `taskset -c 0-7` (host load `5.36 → 8.18`), 100% bit-exact outputs:

| Cold workload (`--jobs 8`) | `v2026.4-13` wall | `891f726` wall | Wall Δ | Lifetime phase (`v2026.4-13 → 891f726`) |
|---|---:|---:|---:|---|
| `squid-lang` `-O0` Wasm64 | 1,494.7 ms | 1,498.6 ms | +0.3% | `1,107.2 → 1,105.6 ms` (−0.1%) |
| `squid-lang` `-O2` Wasm64 | 1,599.6 ms | 1,619.6 ms | +1.3% | `1,153.8 → 1,135.6 ms` (−1.6%) |
| `selfhost/` `-O0` Wasm64 | 439.4 ms | **421.8 ms** | **−4.0%** | `255.1 → 243.0 ms` (−4.8%) |
| `selfhost/` `-O0` C | 494.6 ms | **450.6 ms** | **−8.9%** | `257.5 → 230.6 ms` (−10.5%) |

---

## Per-batch summary

### Batch A (`4fcd5aa`): Watch checker replay coverage & `begin_build` (`batchA-watch.json`)

- Expanded `--watch` checked-body replay to mutually recursive SCCs (via Tarjan SCC detection and SCC-level contract validation), top-level named-constant references, and replay-build admission (re-recording edited files on replay builds so rotating edits no longer decay from `5,570 → 4,856` — instead growing to `6,919–6,977`).
- Replaced full `watch_chk_type_map` seeding with exact `req_tys` per recorded function and replaced linear member/struct lookups in `watch_chk_begin_build` with a compact open-addressed hash table.
- Kept `TY_TUPLE` un-interned (fixing `dispatch_result_positions.goose` const-return mutation) while hashing `TY_TUPLE` structurally in `life_fp_hash_type`.
- **Paired 5-round watch vs `v2026.4-13` (`batchA-watch.json`):** `squid-lang` `compile_scalar` `279.4 → 258.7 ms` (−7.4%), `compile_structural` `396.2 → 329.3 ms` (−16.9%), `core_235kb_scalar` `342.4 → 290.2 ms` (−15.2%), `compile_rotate_back` `328.9 → 303.7 ms` (−7.7%), `typed` `4,856 → 6,977`.

### Batch B (`182deee`): Zero-copy `watch_wasm`, zero-copy resident `.isl`, and per-function watch lifetime FP caching (`batchB-watch.json`)

- Replaced O(N) `watch_wasm` copy-out with zero-copy cached body slices, incremental admission of newly re-recorded functions on rotating edits (`wasm` `4,793 → 6,866` on edit #3, `4,825 → 6,888` on edit #4), dead-byte compaction, and `predicted_hit` bucket sizing (including `prov_h`) in `cg_plan_wasm_batches` so hit-only buckets allocate 0 bytes and avoid serial fallback.
- Backed the 21 decoded `.isl` columns directly in module-level `watch_isl_dec_*` globals (zero-copy across `--watch` builds; cleared via `life_isl_watch_clear()` on non-watch builds).
- Added per-function `--watch` lifetime fingerprint caching (`mode == 4` for `.life` and `mode == 5` for `.isl`) keyed on structural declaration/type identity and per-callee inertness rather than build-order replay keys, bridging watch checker state cleanly through `selfhost/cache.goose`.
- **Paired 5-round watch vs `v2026.4-13` (`batchB-watch.json`):** `squid-lang` `compile_scalar` `277.9 → 234.5 ms` (−15.6%, `1.19×`), `compile_structural` `336.4 → 297.4 ms` (−11.6%), `core_235kb_scalar` `301.4 → 252.3 ms` (−16.3%, `wasm 4,793→6,866`), `selfhost` `driver_scalar` `119.1 → 108.1 ms` (−9.2%), `driver_structural` `180.1 → 161.5 ms` (−10.4%).

### Batch C (`891f726`): Per-path superseded-version watch compaction & direct-AOT `--cache-dir` Wasm reuse (`batchC-longsession.json`, `final-aot-cache.json`)

- Replaced the whole-cache wipe on watch source retention overflow with per-path superseded-version compaction (`watch_compact_modules`), remapping `watch_chk_*` module IDs (`watch_chk_remap_modules`) and compacting all 10 disjoint `watch_chk_*` backing arenas in place while preserving `WatchChkFn`/`WatchChkSpec` replay keys across `watch_wasm`, `watch_lfp`, and `watch_lisl_fp`.
- Switched stdlib `library_node` declaration hashing in `watch_chk_begin_build` to slot-independent `wchk_hash_syntax_cached` so compacting user modules ahead of stdlib never invalidates declarations.
- Enabled whole-build `--cache-dir` intermediate-Wasm reuse for direct `--target aot-x64` / `--target aot-aarch64` builds (`driver.goose`), preserving cache-hit skipping of parse/typecheck/lifetime/optimize/Wasm emission before invoking `goose-wtime-aot`.

---

## Preserved rejected experiments — Batch D (cold lifetime solver, `batchD-rejected.json`)

A 2 kHz `SIGPROF` sampling profile (4 runs, 6,698 samples) and phase-instrumented diagnostic run on `891f726` established why cold `squid-lang` lifetime checking (`~1,015–1,105 ms`, `66.3%` of total `-O0` compile time) resists localized tweaks:

- **Flat profile across 50+ functions:** No single lifetime function exceeds `5.66%` of total compile time (`life_class_call` 5.66%, `life_intern_list` 3.81%, `life_call` 2.84%, `life_map_set` 2.81%, `life_eval` 2.63%, `life_replay` 2.57%, `life_eval_void` 2.24%, `life_effect_merge` 2.15%, `life_single` 1.93%, `life_typed_set` 1.93%, `life_join_slow` 1.82%, `life_assume_slot` 1.69%).
- **Phase breakdown (`squid-lang -O0`):** prep `39 ms`, discovery passes 1–5 `322 + 242 + 155 + 65 + 9 = 793 ms` (`9,346` re-evaluations across passes 2–5), validation `313 ms`. On `selfhost -O0`: prep `18 ms`, discovery `115 ms`, validation `131 ms`.

Five cold-solver prototypes were implemented, verified bit-exact, and measured against `891f726`; all five were **rejected and reverted** rather than shipping regressions:

| Prototype | Idea | Measured impact vs `891f726` | Disposition |
|---|---|---|---|
| **D-A (Bounded D1–D4)** | Lazy block future exit tracking, side-table `LifeCallSigValSh`, inline `flags & 1` replay skip + lazy `live_contents_memo`, lazy 4× `map_entries` | Regressed `life_ms` across all 4 cold workloads (`+2.4%` to `+12.8%`, `squid_o0` user CPU `+3.6%`) | Rejected & reverted |
| **D-B (Local settle + ext stamp)** | Up to 2 in-place re-evals inside `life_class_call` for non-recursive `self_dirty`/`!sver_ok` frames + caller-observable `dep_change_stamp` | Eagerly re-evaluates callees before later callers weaken assumptions via `life_class_check` (`+3.6%` `squid_o0` / `+4.5%` `selfhost_o0` user CPU) | Rejected & reverted |
| **D-C (Ext `dep_change_stamp` only)** | Caller-observable `dep_change_stamp` without eager local settle | Increased `squid-lang` discovery re-evals by `+308` (`9,432 → 9,740`), `life_effect_merge` `847k → 861k` | Rejected & reverted |
| **D-D (Pack 1: `k=4` replay fast paths)** | Direct `life_replay` paths for `field == -2` own-stores (`346k`), concrete/`globals_root` stores (`304k`), and 1-alt typed class-root stores (`259k`) + allowing `field == -2` in shallow flags | Cut `life_effect_merge` by `−12.0%` (`847k → 746k`) and `life_map_set` builds by `−6.0%` (`392k → 369k`), but increased `ce_re` (`+150`) and bloated `life_replay`, yielding `+0.4%` `squid_o0` / `+2.5%` `selfhost_o0` user CPU | Rejected & reverted |
| **D-E (Pack 2c: `LifeBody.locals` + `life_held_into` reval)** | Unified non-scalar local symbol sets in `LifeBody` + root-stamp revalidation for `in_class` `life_held_into` memo | Cut `selfhost` `life_held_into` BFS work by `−48.5%` (`45,001 → 23,191`) and local `life_reads` AST walks by `−34.6%` / `−48.3%`, winning 8/10 paired `selfhost` runs (`−5.2%` `wasm64_o0` `life_ms`), but regressed `squid_o0` `life_ms` on 4/5 runs (`+1.7%` median) | Rejected & reverted |
