# Blot2 rebuilds with warning diagnostics

Four range warnings previously prevented this 79.0k-line program from using the whole-build cache. The compiler now records the rendered warnings alongside the dependency manifest. A validated hit replays stderr and restores the artifact. Diagnostic format and effective color mode participate in the key.

| Unchanged Wasm64 build | Median wall time |
|---|---:|
| Snapshot 78 sources, Clang -O2, unprofiled | 1,582 ms |
| Same build with warning replay | 121 ms |

Five paired runs alternated compiler order. The machine was also doing qualification work (1-minute load 40–51 on 16 logical CPUs). Each pair produced identical Wasm, diagnostics and Fibonacci output. Priming the cache took 5.11 s and 6.48 s respectively. The new compiler writes the whole artifact on the first warning-bearing build. These measurements do not establish an improvement for changed inputs. [Paired results](warnings.json)

![Five paired unchanged builds](warnings.svg)

## Released v2026.4-9 reference

| Wasm64 build | Compile | Compile and build Fibonacci on x64 |
|---|---:|---:|
| Cold -O0 | 2.05 s | |
| Cold -O2 | 2.06 s | |
| Unchanged, primed cache | 669 ms | |
| Scalar edit, -O0 | 655 ms | 904 ms |
| Structural edit, -O0 | 811 ms | 1,065 ms |

These are five-run medians from the released PGO executable on a shared machine (1-minute load approximately 14). The engine compiles the edited module with its incremental cache, then runs Blot2 to build Fibonacci. The table measures that entire operation. The JSON pins the compiler, engine, input tree and library by SHA-256 and records each wall time. [Release measurements](release.json)

## Reproduction

Use the frozen snapshot-78 Blot2 input and the standard library from commit 190ba2e. Run the benchmark on a private copy through the included harness.

```sh
python3 bench/results/2026-11-29/blot2-rebuilds/measure.py \
  /path/to/baseline /path/to/candidate --blot /path/to/frozen/blot2 \
  --stdlib /path/to/snapshot-78/stdlib --rounds 5 --output results.json
```

For the release reference, supply only the release compiler. The harness uses eight compiler workers and the release engine at build/bin/goose-wtime-aot.

The warning-replay build reached a bootstrap fixed point. All 10,061 equivalence comparisons matched the released compiler. The default and memory64 conformance suites had zero unexpected failures, and the native checks and unit tests passed. [Qualification summary](qualification-warnings.json)

## SHA-NI cache hashing and resident `--watch`

Two follow-up changes speed up both one-shot `--cache-dir` builds and iterative `--watch` sessions on the same frozen 79.0k-LOC Blot2 input (`--jobs 8`, matched unprofiled Clang 23 `-O2`, 5 rounds):

- **x86 SHA-NI block compression (`native/compiler_sha.h`, `gp_sha256_blocks`):** Runtime CPU-detected SHA-NI accelerates content hashing for the whole-build manifest and `.life`/`.isl` cache keys.
- **Resident `--watch` (`selfhost/watch.goose`):** Keeps one compiler process alive across edits, reusing `171/172` parsed modules with bulk `tokens`/`nodes` array appends plus validated in-memory `.life`/`.isl` summaries.

### Paired one-shot comparison (`1b056c7` vs Batch 2)

| Wasm64 build (`--jobs 8`, 5 alternating rounds) | `1b056c7` | Batch 2 | Change | E2E to Fibonacci (O2 x64) |
|---|---:|---:|---:|---:|
| Cold `-O0` | 1,879.8 ms | 1,794.7 ms | -4.5% | — |
| Cold `-O2` | 1,932.2 ms | 1,924.2 ms | -0.4% | — |
| Prime cache (`-O0`) | 1,960.1 ms | 1,966.8 ms | +0.3% | 2,575.4 → 2,569.2 ms |
| Unchanged (`--cache-dir`, 4 warnings) | 40.5 ms | 17.8 ms | **-56.1%** | — |
| Scalar edit (`.life` hit) | 551.2 ms | 521.2 ms | **-5.4%** | 759.5 → 739.4 ms (-2.6%) |
| Structural edit (`.isl` 737/957 islands) | 747.3 ms | 711.9 ms | **-4.7%** | 973.9 → 927.9 ms (-4.7%) |

1-minute load was 16.9 at start and 11.1 at end on the shared 16-thread host. Every pair matched Wasm SHA-256, stderr warnings and Fibonacci output. [Paired JSON](paired-final.json)

### Separate resident `--watch` reference run

| Resident `--watch` edit (5 rounds, `--jobs 8`) | Median wall | Parse | Pure check | Lifetime | Reused modules | vs Batch 2 one-shot |
|---|---:|---:|---:|---:|---:|---:|
| Scalar edit (`.life` hit) | **478.5 ms** | 32.2 ms | 289.2 ms | 81.5 ms | 171 / 172 | **-8.2%** (-42.7 ms) |
| Structural edit (`.isl` 737/957 islands) | **615.9 ms** | 31.0 ms | 281.4 ms | 228.0 ms | 171 / 172 | **-13.5%** (-96.0 ms) |

Run immediately after the paired one-shot benchmark on the same host (1-minute load 11.1–11.2). Each round asserted bit-identical Wasm SHA-256 and stderr against a fresh uncached one-shot build. [Watch JSON](watch-final.json)

![Blot2 SHA-NI cache and --watch rebuilds](rebuilds.svg)

## Preserved rejected checker experiments

Three checker micro-optimizations were evaluated single-threaded pinned to CPU 7 across 7 alternating rounds on frozen Blot2 (`focus.py`, `--jobs 1 --check`), comparing user+sys CPU time against the baseline without `check_call_arity`:

| Variant | Scalar CPU (wins/7) | Structural CPU (wins/7) | Disposition |
|---|---:|---:|---|
| Baseline (no `check_call_arity`) | 485.7 ms | 710.8 ms | **Kept** |
| `check_call_arity` cache | 486.8 ms (+0.2%, 4/7) | 735.8 ms (+3.5%, 3/7) | Reverted |
| `cached_names` lookup cache | 483.7 ms (-0.4%, 4/7) | 721.3 ms (+1.5%, 3/7) | Rejected |
| Single-candidate exact-arg `calls` fast path | 469.6 ms (-3.3%, 6/7) | 724.6 ms (+1.9%, 2/7) | Rejected (regressed structural) |

All four variants produced identical diagnostics, function counts and `.life`/`.isl` hits on every revision. [Checker experiments JSON](checker-experiments.json)

### Additional reproduction commands

```sh
python3 bench/results/2026-11-29/blot2-rebuilds/watch.py \
  /path/to/goosew --blot /path/to/frozen/blot2 \
  --stdlib /path/to/snapshot-78/stdlib --rounds 5 --output watch-final.json

python3 bench/results/2026-11-29/blot2-rebuilds/focus.py \
  /path/to/base /path/to/v1 ... --blot /path/to/frozen/blot2 \
  --stdlib /path/to/snapshot-78/stdlib --cpu 7 --rounds 7 --output checker-experiments.json

python3 bench/results/2026-11-29/blot2-rebuilds/plot.py
```

## Released `v2026.4-10` PGO reference (quiet host)

Separate five-run reference measurement using the released Snapshot 79 PGO executable (`a4105d82…`, `--jobs 8`, `goose-wtime-aot --inc-cache`) on a quiet host (1-minute load 3.1–3.5):

| Wasm64 build (`v2026.4-10` PGO) | One-shot compile | Resident `--watch` (`171/172` reused) | One-shot compile + build Fibonacci on O2 x64 |
|---|---:|---:|---:|
| Cold `-O0` | 1.62 s (1,617.2 ms) | — | — |
| Cold `-O2` | 1.72 s (1,717.5 ms) | — | — |
| Prime cache (`-O0`) | 1.77 s (1,767.3 ms) | — | 2.33 s (2,327.6 ms) |
| Unchanged (`--cache-dir`, 4 warnings) | **17.2 ms** | — | — |
| Scalar edit (`.life` hit) | **464.1 ms** | **368.2 ms** | **654.6 ms** |
| Structural edit (`.isl` 737/957 islands) | **630.4 ms** | **517.9 ms** | **838.0 ms** |

[Release `v2026.4-10` one-shot JSON](release-v2026.4-10.json) · [Release `v2026.4-10` watch JSON](watch-v2026.4-10.json)

## Batch 2 qualification

The Batch 2 compiler (`executable_sha256: 85588724...`) reached a bootstrap fixed point (`gen2 == gen3`). All qualification stages passed: default conformance (`10,790 / 10,801`, 0 unexpected), native-units-3 (`6,015 / 6,022`, 0 unexpected), memory64 (`4,771 / 4,779`, 0 unexpected), native checks (`54 / 54`), and unit tests (`196 / 196` across 23 modules, including `read_file` offset-range reads across native + all 5 Wasm hosts, `upstream-96bc6e2d` relative-comparison & invalid-copy fixtures, `.build` sidecars and `--watch`). Across `10,061` equivalence comparisons against `1b056c7`, all `7,219` Wasm and diagnostic outputs were bit-identical; the `2,842` diffs (`1,421` `native0`, `1,421` `native2`) are the expected native C runtime emission updates (`g_raise_main_stack`, 128-byte aligned `g_private_alloc`/`g_private_free`, `gs_os_read_file_range`, GCC 16.2 pragma). [Batch 2 qualification summary](qualification-batch2.json)
