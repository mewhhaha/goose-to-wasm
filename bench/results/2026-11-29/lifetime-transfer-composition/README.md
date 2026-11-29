# Composing lifetime transfers across two calls

The prototype matched the current checker on frozen Blot2. It could compose only 0.31% of the measured return and store mappings. The qualified cold reference took **1,719 ms** and enabling composition took **1,717 ms** in five alternating eight-job trials. The measured change fell below the **200 ms** threshold for pursuing this rewrite. [Paired builds](cold-8.json) · [Astra’s starting profile](astra-attribution.json)

## What the probe does

A return or replayed store can map a reference set from a callee's argument classes into its caller. A later return or store can map those same references again. The probe records the first transform as a substitution from each original argument class to its mapped root. When the intermediate set reappears in the same frame activation, it checks its alternatives structurally and applies the second substitution directly to the original alternatives. It preserves component and type annotations, slot reads and byte views. The executable prototype handles up to four ordered exact alternatives and leaves the existing alias guards, call order and effect application in place. It still constructs the intermediate set because the active solver can use it before the caller returns. [Probe](probe.inc)

Shadow mode compares each composed result with the existing mapper. Across **602,182 nontrivial return and store maps**, it found **9,205** intermediate sets reused in the same activation. **1,877** had a composable exact transfer and all agreed with the existing mapper. There were **392** returns and **1,485** stores at the second boundary. All matches on Blot2 had a single alternative. The forced-class return fixture exercised the multi-alternative path.

The wider trace tracked individual alternatives even when an intermediate set was merged or filtered. It matched members at **16,378** outgoing mappings, about **2.7%** of nontrivial return and store maps. This is a reuse screen based on matching values and activations. Equal alternatives can arise independently and the bounded table can evict earlier observations. Timing one in 64 calls estimated **3.8 ms** spent in the matched outer mappings, including their nested work. The exact two-hop set estimate was **0.11 ms**. The timing-only screen estimated about **213 ms** across all return and store maps, most of which had no observed second substitution. These samples price the observed work and include clock overhead. The 1.13 s cohort in Astra’s earlier profile measured whole class-body evaluation, including work outside mapping. [Trace counts and timing samples](screen.json)

## Application timings

Medians of five trials after the first run, in milliseconds. Cold builds used direct Wasm64 with `-O0` and no compiler cache. The reference and probe builds used Clang 23 at O2 without profile feedback. Probe control and fast mode use the same executable, with composition enabled in fast mode. Each trial compared diagnostic bytes and Wasm bytes. The frozen input and executable digests are in the data.

| Workload | Qualified reference | Probe control | Composition enabled |
|---|---:|---:|---:|
| Cold Blot2, 8 jobs | 1,719 | 1,732 | 1,717 |
| Cold Blot2, 1 job | | 1,906 | 1,908 |
| Warm scalar edit, 8 jobs | | 484 | 487 |
| Warm structural edit, 8 jobs | | 564 | 557 |
| Cold selfhost, 8 jobs | | 453 | 459 |

The cold eight-job result varied by run. Against the separately built reference, the median CPU time was **2,030.8 → 2,030.3 ms** and lifetime-analysis time was **1,313.0 → 1,310.7 ms**. The one-job and selfhost controls provide additional checks on the effect of the probe itself. [Eight jobs](cold-8.json) · [One job](cold-1.json) · [Warm scalar](warm-scalar.json) · [Warm structural](warm-structural.json) · [Cold selfhost](selfhost.json)

## Correctness

All four modes matched the existing checker’s logical lifetime fingerprints, diagnostics and Wasm on frozen Blot2 and on six focused witnesses in both default and forced-class modes. Plain upstream Goose `1838de4` agreed on which witnesses compile. The enabled probe executed the multi-alternative reference return and the forwarded reference store fixtures and produced the expected output. The existing slice-slot replay and class-lifetime precision tests passed with the probe enabled. On a separate application check, the compiled Blot2 module and its Fibonacci output matched byte for byte, and archived Blot2 `cb1e9e15` preserved the tracked §5.2 diagnostic. [Fingerprints and fixture outcomes](verification.json) · [Application and diagnostic comparison](blot-verification.json)

The follow-up registered store-to-load edges and attributed why dependency certificates were lost on repeated evaluations. [Discovery graph experiment](../lifetime-discovery-graph/README.md)

## Reproduction

Use compiler sources at `2119a29`, the released `v2026.4-12` compiler, and Clang 23. Copy `selfhost`, `native`, and `stdlib` into a separate build directory. Run [prepare.py](prepare.py) on the copied `selfhost` directory and pass `--fingerprint-helper bench/results/2026-11-19/lifetime-store-delivery/tools/fingerprint.inc`. From the copy, emit C with `goosew selfhost/main.goose --stdlib stdlib --target native -O2 -o seed.c`, then build with `clang-23 -std=gnu11 -O2 seed.c -lm -ldl -pthread -o goosew`.

Run [measure.py](measure.py) with the unprofiled fixed-point reference and the probe executables, the frozen Blot2 and standard library paths, and an output path. Use `--modes reference control fast --jobs 8` for the cold comparison and `--modes shadow wide timing --rounds 3 --jobs 8` for the attribution screen. [verify.py](verify.py) and [check-blot.py](check-blot.py) compare the logical state and application outputs. The probe remains here as experimental source.
