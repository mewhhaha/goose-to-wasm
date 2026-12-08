# 4-Pillar Compilation-Speed Campaign (`v2026.5-4` → `b7da7ec`, `2026-12-08`)

Pinned before/after evaluation of the four-pillar compilation-speed campaign comparing matched **unprofiled monolithic Clang-23 `-O2`** builds of **`v2026.5-4`** (`45af807`) and **`HEAD`** (`b7da7ec`) across frozen `selfhost/` (`67.3k` LOC at `45af807` and `75.2k` LOC at `b7da7ec`), frozen read-only `squid-lang` (`c5f37457`, `169.7k` LOC), and the 8 everyday Goose examples.

![Edit-rebuild turnaround: v2026.5-4 vs HEAD (b7da7ec) across Wasm64, wtime-aot & Clang -O2](campaign_incremental.svg)

## Pinned Environment, Sources & Tools

| Item | Identity |
|---|---|
| Host | `Linux-7.3.5-2-cachyos-x86_64-with-glibc2.44` (AMD Ryzen 7 7800X3D, 8C/16T) |
| Load average | Start `[2.74, 4.07, 4.69]` → End `[7.04, 6.46, 5.51]` |
| **Before (`v2026.5-4`, unprofiled)** | `45af80738f6d601c44c1dbe196111dbe8b72aee7`, monolithic `clang -std=gnu11 -O2 -fno-strict-aliasing -ffp-contract=off` from frozen `bootstrap/seed.c.gz` (no PGO), SHA-256 `02ae7cd292aa5d733cb86e403cacbbe374c234dd5860eae01832287bb818e6c2` |
| **Before PGO reference** | `build/baselines/v2026.5-4/goosew` (`bootstrap/profile.profdata`), SHA-256 `aa1bdca19e01d59c19e89253804da5e0801dc251ef5739fa89f47368d9d86751` (labeled separately) |
| **After (`HEAD`, unprofiled)** | `b7da7eceef6d95771ef9e1ae3f1ec25923dacf05`, fixed-point verified `scripts/bootstrap.py --verify --jobs 1` (unprofiled monolithic Clang-23 `-O2`), SHA-256 `4406bd034a4fe22a8bfc11ee5a0eb403f2fc7ac9d15100222e81b17a8c0938ce` |
| C compiler & AOT | `clang version 23.1.5`, `lld`, `wtime-aot` (SHA-256 `ed673fc0...`), `libgoose_wtime_aot.so` (SHA-256 `df096d19...`) |
| Upstream reference | `goose v2026.5 (runtime e5a0f153665a)` (separate `2026-12-07` reference run, labeled explicitly) |
| Frozen workloads | `selfhost@45af807` (`67,283` LOC), `selfhost@b7da7ec` (`75,237` LOC), read-only `squid-lang@c5f37457dea9` (`169,676` LOC) |
| Raw data & scripts | [`results.json`](results.json) · [`measure.py`](measure.py) · [`plot.py`](plot.py) |

### Landed Campaign Commits (`45af807..b7da7ec`)

- **Pillar 2 — Cold lifetimes (`8ae9e02`, `192050f`):** Modular bottom-up lifetime summaries, selective SCC parallelism, and 64-byte hot/cold `LifeRoot` split.
- **Pillar 4 — Native C & zero-Clang AOT (`4d6dcd5`, `5ead3ec`, `018122d`):** Slim `storage.h` into `G_RUNTIME_UNIT`, `lld` linking, runtime `.o` + AOT ELF caching, in-process `libgoose_wtime_aot` FFI (`WtimeAotSession`), and content-addressed `--c-split-dir` units with per-unit `c-obj/` cache.
- **Pillar 1 — Sub-10 ms incremental `--watch` & `--daemon` (`6c89f1c`, `8859729`, `bb16dee`):** Directory `inotify`, O(edited-fn) in-place frontend patching, Tier-1 incremental lifetimes, bit-exact Wasm hot-splice (`cg_ws_try_splice`), and local `AF_UNIX` resident compiler daemon (`--daemon`, `--daemon-status`, `--daemon-stop`).
- **Pillar 3 — Speculative parallel body typechecking (`0640fca`, reverted `b7da7ec`):** Full multi-core SPMD Batch 3B engine built and benchmarked; rejected and reverted (`−3,008` LOC) — archived in Section 4 below.

---

## 1. Pillar 1 — Resident `--watch` & Local Unix-Socket `--daemon` (Direct Wasm64 `-O0`, `--jobs 8`)

Every warm edit round is verified **100% SHA-256 bit-identical** against a fresh cold one-shot build (5 measured rounds after 1 warmup):

| Workload & Edit Path | `v2026.5-4` `--watch` | `HEAD` `--watch` | `HEAD` `--daemon` (one-shot CLI) | `HEAD` `--daemon` 0-edit | Speedup vs `v2026.5-4` `--watch` / vs cold |
|---|---:|---:|---:|---:|---:|
| `selfhost@45af807` (`67.3k` LOC) · scalar / structural | `102.33 / 101.77 ms` | **`4.80 / 4.90 ms`** | — | — | **`21.3× / 20.8×`** (`89×` vs cold) |
| `selfhost@b7da7ec` (`75.2k` LOC, cold `472.3 ms`) · scalar / structural | — | **`5.33 / 6.60 ms`** | **`6.27 / 6.18 ms`** | **`1.73 ms`** | **`75×–89×`** (`273×` 0-edit) |
| `squid-lang` (`169.7k` LOC, cold `1,979 ms`) · `compile.goose` (body-cache path) | `428.57 / 406.33 ms` | **`72.37 / 73.32 ms`** | **`76.86 / 76.18 ms`** | **`3.80 ms`** | **`5.9× / 5.5×`** (`26×–27×` vs cold) |
| `squid-lang` (`169.7k` LOC, cold `1,979 ms`) · `native_asset_numbers.goose` (hot-splice) | `428.57 / 406.33 ms`\* | **`10.25 / 10.63 ms`** | **`11.16 / 11.02 ms`** | **`3.34 ms`** | **`41.8×`**\* (`177×–193×` vs cold, `593×` 0-edit) |

*\*`v2026.5-4` `--watch` baseline is `compile.goose` (whole-file replay; before Pillar 1B hot-splice, all single-file `squid-lang` edits paid `~400–430 ms`). On `compile.goose`, `compile()` allocates a `u32[>..<]` (`A_GROWSHRINK`) local and returns aggregate `Result`, so `cg_ws_try_splice` conservatively falls back to `watch_wasm_body_cache` (`9,004/9,005` bodies reused, `72–77 ms`), while ordinary functions such as `native_asset_numbers.goose` take the `10–11 ms` byte-splice fast path.*

---

## 2. Pillar 2 — Cold Lifetimes & Cold Full Compiles (Identical Frozen Inputs)

Matched unprofiled monolithic Clang-23 `-O2` builds on identical frozen inputs (3 measured rounds after 1 warmup; `--jobs 1 == --jobs 8` SHA-256 bit-exact verified on both `selfhost` `-O2` and `squid-lang` `-O0`, and `v2026.5-4` vs `HEAD` Wasm64 output on `selfhost@45af807` is byte-for-byte identical: SHA-256 `156f231d85a7615f...`):

| Workload (`v2026.5-4` → `HEAD`, identical frozen source) | Wall `Before → After` | Lifetime `Before → After` | `tc_only` `Before → After` | Wall / Life Speedup |
|---|---:|---:|---:|---:|
| `selfhost@45af807` Wasm64 `-O0` (`--jobs 1`) | `511.0 → 487.9 ms` | `278.0 → 256.3 ms` | `95.6 → 94.8 ms` | **`1.05×` / `1.08×`** |
| `selfhost@45af807` Wasm64 `-O0` (`--jobs 8`) | `476.2 → 428.6 ms` | `288.2 → 244.2 ms` | `89.6 → 92.7 ms` | **`1.11×` / `1.18×`** |
| `selfhost@45af807` Wasm64 `-O2` (`--jobs 8`) | `565.8 → 489.8 ms` | `295.9 → 235.9 ms` | `95.7 → 95.1 ms` | **`1.16×` / `1.25×`** |
| `selfhost@45af807` C emit `-O0` (`--jobs 8`) | `484.6 → 442.1 ms` | `286.1 → 236.6 ms` | `90.7 → 93.3 ms` | **`1.10×` / `1.21×`** |
| `selfhost@45af807` C emit `-O2` (`--jobs 8`) | `580.1 → 540.4 ms` | `291.6 → 255.4 ms` | `93.5 → 96.6 ms` | **`1.07×` / `1.14×`** |
| `squid-lang@c5f37457` Wasm64 `-O0` (`--jobs 1`) | `2,348.8 → 2,246.8 ms` | `1,545.8 → 1,462.2 ms` | `381.6 → 380.3 ms` | **`1.05×` / `1.06×`** |
| `squid-lang@c5f37457` Wasm64 `-O0` (`--jobs 8`) | `2,030.0 → 1,979.3 ms` | `1,436.6 → 1,375.3 ms` | `363.8 → 381.7 ms` | **`1.03×` / `1.04×`** |
| `squid-lang@c5f37457` C emit `-O2` (`--jobs 8`) | `2,377.2 → 2,234.5 ms` | `1,459.2 → 1,337.1 ms` | `371.0 → 369.9 ms` | **`1.06×` / `1.09×`** |

### Current `HEAD` (`selfhost@b7da7ec`, `75.2k` LOC) Cold Emits & Paired `--check` CPU/RSS

- `selfhost@b7da7ec` (`--jobs 8`, unprofiled): Wasm64 `-O0` **`472.3 ms`** (`5.57 MB`) · Wasm64 `-O2` **`552.8 ms`** (`8.85 MB`) · C emit `-O0` **`478.9 ms`** (`24.67 MB`) · C emit `-O2` **`555.8 ms`** (`40.23 MB`).
- Paired single-core `--check` (`wait4` CPU & peak RSS, unprofiled `v2026.5-4` → `HEAD`):
  - `selfhost@45af807`: **`0.484 s → 0.383 s`** CPU (**`1.26×`**), RSS **`270.9 → 256.5 MB`** (`−14.4 MB`).
  - `selfhost@b7da7ec`: **`0.491 s`** CPU (`280.8 MB` RSS, `--jobs 8` wall **`0.415 s`**) — vs `36.99 s` CPU (`613 MB` RSS) in the `2026-12-07` upstream Goose `v2026.5` reference (**`75.3×` faster**).
  - `squid-lang@c5f37457`: **`2.040 s → 1.905 s`** CPU (**`1.07×`**), RSS **`1,109.9 → 1,034.5 MB`** (`−75.4 MB`; `--jobs 8` wall **`1.776 s`**) — vs `38.29 s` CPU (`2,074 MB` RSS) in the `2026-12-07` upstream reference (**`20.1×` faster**).
- Separate PGO reference (`build/baselines/v2026.5-4/goosew`, built with `bootstrap/profile.profdata`): `selfhost@45af807` Wasm64 `-O0` `--jobs 8` `410.0 ms` (`life 243.4 ms`); `squid-lang` Wasm64 `-O0` `--jobs 8` `1,852.6 ms` (`life 1,301.1 ms`). Refreshing `bootstrap/profile.profdata` at the next release snapshot will stack PGO on top of these unprofiled gains.

---

## 3. Pillar 4 — Native Split-C Cache (`--c-split-dir`) & Zero-Clang `wtime-aot`

### 3A. Content-Addressed Split-C Units (`--c-split-dir` + per-unit `c-obj/` cache + `lld`)

| Workload (`--jobs 8`, end-to-end emit + Clang 23 + link) | `v2026.5-4` Legacy Split (`8u`/`16u`) | `HEAD` `--c-split-dir` Cold | `HEAD` `--c-split-dir` Warm 1-fn Edit | `HEAD` `--c-split-dir` Warm 0-edit |
|---|---:|---:|---:|---:|
| `selfhost` `-O0` (58 units, linked ELF) | `1,585.7 ms` | `1,823.8 ms` | **`835.6 ms`** (`57/58` hits, **`1.90×`**) | **`581.1 ms`** (`58/58` hits, **`2.73×`**) |
| `selfhost` `-O2` (58 units, linked ELF) | `8,070.0 ms` | `10,354.2 ms` | **`5,186.0 ms`**\* (`57/58` hits, **`1.56×`**) | **`678.7 ms`** (`58/58` hits, **`11.9×`**) |
| `squid-lang` `-O2` (66 units, `--header`) | `17,821.2 ms` | `21,253.3 ms` | **`5,126.6 ms`** (`64/66` hits, **`3.48×`**) | **`2,521.8 ms`** (`66/66` hits, **`7.07×`**) |

*\*`driver_units` resides in the large `driver.goose` unit (`cc 4.51 s`); editing a standard 48 KB compiler unit (e.g. `checker_lifetimes.goose`) measured `1.53 s` e2e (`cc 0.95 s`, `57/59` hits) in commit `018122d`. Note also that cold `--c-split-dir` (`58–66` separate Clang invocations) trades `~20%` extra cold time for `3.5×–11.9×` faster incremental native rebuilds, while default monolithic `G_UNITS` remains available for cold CI builds.*

### 3B. Zero-Clang `wtime-aot` Standalone Static ELFs

| Workload | Cold e2e | Warm `--cache-dir` | ELF Size / Notes |
|---|---:|---:|---|
| `selfhost@b7da7ec` (`75.2k` LOC) · `aot-x64 -O0` | **`712.8 ms`** | **`19.3 ms`** (**`36.9×`**) | `15.92 MB` static ELF (verified `--version`; down from `805 ms` on `2026-12-07`) |
| `selfhost@b7da7ec` (`75.2k` LOC) · `aot-x64 -O2` | **`1,191.0 ms`** | **`27.3 ms`** (**`43.6×`**) | `18.25 MB` static ELF (`60.0×` faster than `71.44 s` upstream Clang ref) |
| `selfhost@45af807` (`67.3k` LOC) · `aot-aarch64 -O0` | **`639.6 ms`** | **`17.5 ms`** (**`36.5×`**) | `12.09 MB` static ARM64 ELF (`HEAD` `selfhost` adds Linux-x64 `gs_os_write_file_atomic`, not yet stubbed in `wtime-aot` aarch64) |
| 8 everyday examples (`-O2`, median) | `21.9 ms` (`dlopen`+cache) | **`7.89 ms`** (**`1.85×`** vs `14.62 ms` `v2026.5-4`) | Direct Wasm `-O2` median: **`5.28 ms`** |

---

## 4. Preserved Rejected Experiment — Pillar 3 (Speculative Parallel Body Typechecking, Batch 3A/3B)

We implemented a complete canonical wave-based multi-core SPMD body typechecker (`selfhost/checker_parallel.goose`, Batch 3A `0640fca` + Batch 3B multi-core SPMD with 3 profiling/tuning rounds: zero-copy `par_ro_*` refs, compact worker-local hash tables, parallel Phase 0 `scan` & Step 9 `edge`, and parallel Wave 0A for `ref`-returning functions) and verified 100% SHA-256 bit-exactness across `1/2/4/8` threads on `selfhost` (Wasm64 `-O0`/`-O2`, Wasm32 `-O0`, native C `-O0`).

On a quiet monolithic `-O2` comparison (`3B-MONO` vs `v2026.5-4`), the experiment **failed qualification** and was reverted in `b7da7ec` (`−3,008` LOC):

| Workload | `v2026.5-4` PGO `tc_only` / Wall | `3B-MONO` Parallel `tc_only` / Wall | Root Cause |
|---|---:|---:|---|
| `selfhost -O0` (`--jobs 8`) | `99.3 ms` / `470.5 ms` | **`74.8 ms` / `440.9 ms`** (`−24.5 ms`) | Low generics (`21` specs), clean wave convergence |
| `selfhost -O0` (`--jobs 1`) | `109.6 ms` / `639.8 ms` | `122.0 ms` / `673.9 ms` (`+12.4 ms` tax) | `par_active` branches inside hot checker loops |
| `squid-lang -O0` (`--jobs 8`) | `338.1 ms` / `1,875.6 ms` | **`472.5 ms` / `2,092.9 ms`** (`+134.4 ms` / `+217.3 ms`) | Serial bookends (`p0=78 ms`, `p1a=64–110 ms`, `post=52 ms`) + **`1,127` mid-body generic demand bailouts** across 4 waves (`2,840` specs, `985` `ref` fns) overwhelmed 8-core parallelism on a serial checker already running at `~500k LOC/s` |
| `squid-lang -O0` (`--jobs 1`) | `352.4 ms` / `2,309.7 ms` | `412.4 ms` / `2,254.3 ms` (`+60.0 ms` `tc_only` tax) | Hot-path `par_active` branch & scope/lookup indirection overhead |
| Upstream Goose `v2026.5 check` | `~37 s` (`rc=0`) | `151 s` (`rc=1`, `§5.1` error on `gp_par_tc_dispatch`) | `+3,500` LOC + 7 container refs on `Program` multiplied upstream lifetime graph |

---

## Summary Charts

![Self-compiling the 75k-LOC compiler (-O2)](readme_overview.svg)

![Large codebase compile time (selfhost and squid-lang)](large_codebases_compile.svg)

![Large codebase native binary builds (selfhost and squid-lang)](large_codebases_native.svg)
