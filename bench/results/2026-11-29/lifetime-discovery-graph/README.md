# Store-to-load dependency graph for lifetime discovery

The prototype propagated stores to individual load operations and matched the existing checker’s state. It covered **9,070 of 694,956 discovery reads** on frozen Blot2. Eight-job cold builds took **2,104 ms** with the graph disabled and **2,122 ms** with it enabled. The median within-pair difference was **+23 ms**. The prototype remains experimental. [Cold builds](cold-8.json) · [Read coverage](screen.json)

## What the graph evaluates

A multi-root storage read normally checks its roots’ stamps and, on a miss, joins everything they can hold. The probe registers a reverse edge from each root to the corresponding bounded alternative set. A changed store marks that operand dirty. At the original read point, the graph recomputes changed leaves and their ancestor unions. Singleton reads keep the existing implementation. The normal evaluator still records reads, applies alias overlays, orders stores and calls, and runs validation. The graph resets when the analysis reclaims set IDs.

On Blot2 the graph created **1,351** union trees. It returned **7,082** clean results and repaired **1,988** reads, including initial materialization. **2,632** notifications reached registered operands from **208,622** changed writes. The graph reached **242 of 357,519** reads inside typed lookups. Shadow mode compared every graph result directly with the original union and found zero differences. [Implementation](graph.inc) · [Trace counts](screen.json)

## Why whole bodies still run

The second probe recorded the first blocking dependency when a class body was reconsidered. It follows the recorded reason through frames already marked dirty in the same pass, and separates a dependency that is currently active. It also records the first operation that marked a body unsafe to reuse. The timings are exclusive class-evaluation intervals with nested class intervals subtracted. Instrumentation is enabled for these runs. The figures describe attributed work, with no assumption that it can all be saved.

| First observed reason | Evaluations | Median attributed time |
|---|---:|---:|
| Previously seen frame without a usable certificate | 7,545 | 577 ms |
| Still-active dependency | 493 | 73 ms |
| Changed typed projection of folded globals | 1,225 | 34 ms |
| Changed external root contents | 547 | 31 ms |
| Changed callee stamp | 131 | 28 ms |

The **577 ms** cohort included **234 ms** in reevaluations whose dependency-change stamp stayed equal. Two large origins were a root read followed by a write in the same activation (**2,802 evaluations, 248 ms**) and changed alias-store state (**1,732 evaluations, 130 ms**). The unchanged-stamp portions of those two cohorts were **46 ms** and **43 ms**. Representative functions include `checkEngine`, `collectModuleHeaders`, and `substituteNode`. Their work is distributed across many frames. The trace left 88 ms of certificate-free evaluations without a classified previous blocker. [Attribution](certificates.json) · [Expensive frames](hot-frames.json) · [Raw event trace](certificates.events.gz)

The small follow-up is to measure whether a bounded per-use check can reuse work when one of the existing external root or folded-global checks fails. Those two reasons account for about **65 ms gross** together in this probe. That scope has low implementation cost and limited headroom. The larger direction is to model a read and a later write to the same root as separate operations in call order, including alias-store effects and reads after writes. Begin with one observed root-write chain and compare the before/after alternatives at each use. A cold-build gain of **200 ms** still requires removing work across several cohorts, including frames whose summaries genuinely change. This is an experimental threshold. [Prior whole-function replay and state divergence](../../2026-11-19/lifetime-callers/README.md)

## Performance and correctness

Five paired rounds after the first run per row, Clang 23 `-O2` without profile feedback. Cold builds emit direct Wasm64 at Goose `-O0` without a compiler cache. Source trees, compiler binaries, flags, load and cache outcomes are recorded in the raw results.

| Workload | Probe disabled | Graph enabled | Median within-pair wall difference |
|---|---:|---:|---:|
| Cold Blot2, 8 jobs | 2,104 ms | 2,122 ms | +23 ms |
| Cold Blot2, 1 job | 2,305 ms | 2,438 ms | −25 ms |
| Structural edit with warm lifetime islands, 8 jobs | 848 ms | 837 ms | +6 ms |
| Cold selfhost, 8 jobs | 650 ms | 654 ms | +5 ms |

The separately compiled, uninstrumented cold eight-job reference took **2,086 ms**, with **2,437 ms CPU** against **2,442 ms CPU** for the enabled graph. Host load varied in the one-job run. Within-pair differences retain each round’s pairing and can differ from subtracting the two medians. [Eight-job data](cold-8.json) · [One-job data](cold-1.json) · [Structural edits](warm-structural.json) · [Selfhost](selfhost.json)

Graph, shadow and control modes matched lifetime fingerprints, diagnostics and Wasm on frozen Blot2 and on seven witnesses in default and forced-class modes. The branch-and-store witness exercised four store notifications and produced `42 41`. Plain upstream Goose `1838de4` agreed on each fixture’s verdict. The existing slice-slot replay and class-lifetime precision tests passed. The frozen Blot2 module and Fibonacci output matched byte for byte. Archived Blot2 `cb1e9e15` preserved the documented §5.2 rejection. [State and fixture verification](verification.json) · [Application verification](blot-verification.json)

## Reproduction

Use the `e74bf10` source tree. In a private copy of `selfhost`, `native` and `stdlib`, apply [prepare.py](prepare.py) to `selfhost` with `--fingerprint-helper bench/results/2026-11-19/lifetime-store-delivery/tools/fingerprint.inc`. For the detailed certificate trace, run [certificates.py](certificates.py) on the instrumented `selfhost` after preparation. Emit C with `v2026.4-12` using `selfhost/main.goose --stdlib stdlib --target native -O2 -o seed.c`. Build it with `clang-23 -std=gnu11 -O2 seed.c -lm -ldl -pthread -o goosew`.

[measure.py](measure.py) accepts the unprofiled reference and probe executables, pinned Blot2 source and stdlib, and an output path. Use `--modes reference control fast --jobs 8` for the paired cold measurement. Use `--modes reference trace --rounds 3 --jobs 8` for certificate attribution, or `--modes trace shadow --rounds 2 --jobs 8` on the probe without the extra certificate hooks. Use [verify.py](verify.py) for structural checks and [check-blot.py](check-blot.py) for application checks.
