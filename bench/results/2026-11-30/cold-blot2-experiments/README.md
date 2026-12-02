# Cold Blot2 compiler experiments

Profile-only builds saved **44–80 ms** in the paired cold tests. The profile plus contiguous reference-set traversal saved **78 ms** in the nine-round run. With the same training inputs on both sides, traversal added **9 ms wall and 2 ms CPU**, within the spread of repeated controls. The architectural probes found useful targets for a wider redesign and rejected the cheap shortcuts tested here. [Profile screen](pgo.json) · [Nine-round repeat](profile-confirm.json) · [Matched training](final-matrix.json)

The frozen workload is the 79k-line Blot2 compiler. A fresh native `goosew` process emits direct Wasm64 at `-O0` with eight jobs. Each run reads the frozen source and standard library and writes a new output, with no whole-build, lifetime, or island cache. The timings include writing `--wasm-stats`. The timed interval ends before the guest starts. The final matrix omits `--wasm-stats` and records peak RSS. [Frozen workload and compatibility](../../../../docs/FEATURES.md#blot2-compatibility)

## Architecture screens

The dynamic trace counted actual class entries, calls, stores, effects, alias queries and evaluator operations. Timings are exclusive of nested class evaluations. Other nested work and instrumentation are included. These figures describe the work reached by a candidate and the reported cohorts overlap. Stable stamps can coexist with ordered reads, writes, and call scheduling decisions.

| Idea from the review | Screen and result |
|---|---|
| 1. Backwards slicing | Seeded class entries at returns carrying reference facts, recorded effects, required queries, shrink calls and writes outside the local frame. Followed nesting back to callers. The unmarked entries cost **46 ms** including instrumentation. This measures the class-boundary opportunity. Statement-level dataflow, ordered reads and exported provenance remain outside this screen. |
| 2. Symbolic nonleaf transfer | **322 ms** belonged to repeat evaluations with matching observed callee signatures and unchanged stamps. Skipping those activations in a frozen-input counterfactual changed internal state and yielded no reliable saving. |
| 3. Field disjointness | The ordinary checker encountered **16,695** member accesses on the main `Engine` type, including **16,614** exact single places. The type uses ordinary struct rules, so these accesses do not carry a root-struct component. Of **489,958** alias comparisons, **562** involved a known component and zero compared two distinct exact components. Adding a faster existing-component check has very little reach. |
| 4. Cheaper abstract domain | The narrow cohort of first visits with no recorded external work or nested call cost **3 ms**. A second domain would need to cover effectful nonleaf calls to approach the proposed 150 ms threshold. |
| 5. Recursive frontier solver | The dynamic graph found a **135-function** strongly connected component with **242 ms** of exclusive execution, including **49 ms** of repeat discovery with unchanged stamps. The skip oracle changed the work later passes observed. |
| 6. Lifetime instruction stream | Counted actual evaluator visits and operations. Existing compact statement experiments and the phase specialization below supply narrower executable comparisons. Complete lifetime lowering would also have to price building the instruction stream on every cold invocation. |
| 7. Validation obligations | Sampled array-shrink checks cost **46 ms** in validation. The enclosing validation class entries with a shrink call cost **163 ms**, including their other work. This establishes a bound for replacing just array-shrink checks. Broader obligations would need to cover other checks and preserve ordered effects. |
| 8. Lexical ownership | Discovery class entries with observed stores only to roots in their own frame cost **51 ms**. Local frame identity alone is insufficient to prove uniqueness throughout calls. |
| 9. Shared generic lifetime bodies | Grouped generic instances by declaration origin, incoming class count and observed effect and call shape. Duplicate shapes account for **about 14 ms**. This is a coarse screen, which treats alternate callees and unobserved paths conservatively when evaluating a potential reuse. |
| 10. Root layout | Tested hot-field placement and a side array for live and settled contents. Effects on the whole cold build remained within the control variation. |
| 11. Stable specialization IDs and parallel body checking | The current batch checker committed **0 bodies**. Timed body work totaled **256 ms** across 7,876 functions. The observed graph has a 26 ms critical path after treating each recursive component as serial. Using these costs gives an ideal eight-worker ceiling of **224 ms** before accounting for declaration, specialization, and worker overhead. |
| 12. Lazy first mapping | A 1-in-64 timing sample across nontrivial maps extrapolated to **about 316 ms**, including nested work. Maps returning the original ID accounted for **about 1.4 ms** of sampled cost. The measured sparse variant skips calls for known-empty fields. Deferring concrete maps safely across effectful observers is a separate problem. |

[Weighted body schedule and member counts](boundaries.json) · [Trace summaries](trace-summary.json) · [Raw class and operation trace](trace-events.txt.gz) · [Prior statement evaluator variants](../../2026-11-29/snapshot80-followups/experiments/README.md) · [Prior exact two-hop mapping](../../2026-11-29/lifetime-transfer-composition/README.md)

### Skipping repeated evaluations

The counterfactual used a frozen-input schedule derived from the trace. It tested unchanged stamps with matching observed callee signatures, a narrower plan that also required no changed root stores or revision, and a plan excluding recorded effects, assumptions, shrinks and reference results. The original compiler still ran call preparation and replay. It was possible to skip **1,919**, **2,609** and **282** activations, respectively. A narrower plan can reach more planned slots because a broad skip changes the scheduler and what later calls do.

All three produced identical Wasm, diagnostics and exported provenance. All three diverged in checker state. The two broader plans added 17 revisions and changed the effects and exit hashes. The most conservative plan kept the revision count and effect hash, with a different frame hash at validation. The two-round timing screen was noisy. The same executable with both skip controls disabled differed by 109 ms wall time. This experiment gives no reason to keep the skipping rule. It demonstrates a state dependency missing from the stamp and callee signature criteria. [Counterfactual runs and fingerprints](frontier-results.json) · [Prior discovery-to-validation work transfer](../../2026-11-29/ordered-lifetime-effects/discovery-schedule.md)

The existing ordered replay tape was also recorded separately in all five discovery passes. The guarded tape preserved state in passes 1, 3, 4 and 5. Pass 2 skipped 564 activations with 487 checkpoint rejections and changed the state fingerprint. Pass 3 succeeded by replaying only three of its planned activations. This reaches more of the work than the previous penultimate-pass-only probe and puts a concrete limit on reusing the current tape across early passes. [Per-pass tape results](tape-pass.json)

## Build and combination timings

The signed values are median within-round differences from the stated control. Each configuration was alternated over fresh processes with fixed affinity on CPUs 0–7. The `plain` compiler and source experiments use Clang 23.1.5 at C `-O2` without PGO. The published PGO release used Clang 23.1.6. The separate locally rebuilt controls use Clang 23.1.5 and the same local recipe as their candidates.

| Candidate and control | Wall | CPU |
|---|---:|---:|
| Held-out PGO vs published release, first screen | −80 ms | −75 ms |
| Held-out PGO vs published release, nine-round repeat | −47 ms | −28 ms |
| Same-workload PGO vs published release, final matrix | −44 ms | −47 ms |
| Contiguous traversal vs unprofiled, first screen | −31 ms | −37 ms |
| Contiguous traversal vs unprofiled, second screen | −45 ms | −16 ms |
| Contiguous traversal vs unprofiled, phase matrix | +9 ms | +12 ms |
| Profile plus traversal vs published release, nine-round repeat | −78 ms | −64 ms |
| Profile plus traversal vs published release, final matrix | −34 ms | −43 ms |
| Profile plus traversal vs profile with the same training inputs, final matrix | +9 ms | +2 ms |
| Huge pages on profiled traversal vs the same binary with the shim in control mode | −21 ms | −12 ms |
| Phase-specialized class entry vs unprofiled | −35 ms | −23 ms |
| Phase specialization plus traversal vs unprofiled | −1 ms | +3 ms |

The same-binary paired control changed by −25 ms in the nine-round profile test and −10 ms in the final matrix. Sources for the profiled workloads include the distinct archived Blot2 snapshot and selfhost or existing lifetime fixtures. Rebuilding with the fixture-only training mix gave +33 ms in the nine-round run. The exact published measurements and the locally rebuilt profile comparisons are archived separately. [Initial layouts](screen.json) · [Layout combinations](mixes.json) · [Compiler profile screen](pgo.json) · [Profile repeat](profile-confirm.json) · [Final paired and RSS measurements](final-matrix.json) · [Phase combinations](phase-matrix.json)

Splitting settled and live root contents into a separate array, reordering hot fields, changing alternative padding, and combining the split with traversal did not produce a consistent gain. The separate heap experiment also tried jemalloc and tcmalloc. The address-ordering variant improved the same-object linker comparison and still took more time than the original held-out binary. The huge-page result used **1,230 MiB** median peak RSS versus **813 MiB** with default behavior. The address-order and allocator variants ran using the same frozen compiler input. [Native build combinations](native-mixes.json)

Making `Engine` a root struct in a separate Blot2 source copy changed its Wasm. The edited source took **+3 ms paired wall** and **+4 ms lifetime**. Both guest builds matched across all **18** idiomatic cases, including the existing rejections. This change reaches field-sensitive checking within Goose’s current root-struct rules. It gave no cold-build gain. [Source variant and guest checks](root-source.json)

The profiled traversal build saved **52 ms paired** for Goose `-O2` on Blot2. On the self-hosted compiler input it changed wall time by **+11 ms** and CPU by **−1 ms**. [Blot2 O2](o2.json) · [Self-host O2](compiler-selfhost.json)

## Correctness

Every timed compiler variant on the frozen source matched diagnostic and output bytes within its configuration. The held-out profile built the exact seed fixed point and reproduced the same executable used for the timing runs. The traversal patch passed conformance (10,790/10,801 with existing gaps), memory64 (4,771/4,779), 54 native checks and the unit suite (199 run, one skipped). A shared-input run recovered the conformance results after the worktree copy missed the absolute-path-sensitive native cache. The unit stage was rerun with the installed host binaries and Python environment. Both the qualified traversal compiler and the profiled traversal artifact matched all **10,061** equivalence outputs. The leading builds matched frozen Blot2 Wasm, its emitted Fibonacci Wasm, and the archived grow-shrink rejection. [Fixed point](profile-fixed-point.json) · [Qualification](qualification.json) · [Application checks](app.json)

## Reproducing the screens

Use compiler sources at `07c93f0`, the frozen inputs under `build/blot2-head-probe` and `build/snapshot79/stdlib-190ba2e`, and Clang and llvm-profdata 23.1.5. The binary and input hashes also appear in the individual receipts. [Build hashes](build-hashes.json)

- Copy `selfhost` into a private build directory with adjacent `native` and `stdlib`. Generate layout variants with [layout.py](layout.py). The variant names are the script options, except `packed` is `roots frames map`, `splitmap` is `split map`, and `combined` is `split map sparse`. Apply [phase.py](phase.py) to the original or the traversal variant. Build with the published `goosew selfhost/main.goose --stdlib stdlib --target native --jobs 1 -O2 -o seed.c` followed by `clang-23 -std=gnu11 -O2 seed.c -lm -ldl -pthread -o goosew`.
- Apply [trace.py](trace.py), [frontier.py](frontier.py), or [prepare-boundaries.py](prepare-boundaries.py) to independent source copies. Record the trace with the same flags as [measure.py](measure.py). Emit checked IR from the control using `--dump-ir` and feed it and the trace into [analyze.py](analyze.py). Use `GOOSE_CHECK_BATCH_STATS=1` for the boundary trace and [analyze-boundaries.py](analyze-boundaries.py) to analyze it. The skip plans in [frontier.py](frontier.py) are valid as inputs only for the pinned counterfactual on this source.
- Train the fixed seed using [train.sh](train.sh) with the pinned archived Blot2, the shipping-recipe profile, and the instrumentation compiler. Use [train-pair.sh](train-pair.sh) on independently instrumented original and traversal seeds for matched training. Build [alloc.c](alloc.c) as a shared library to reproduce the runtime experiment. Load it in both control and candidate, and set `GOOSE_KEEP_HUGE_PAGES=1` for the candidate. Build [time-rss.c](time-rss.c) next to the measurement script for the RSS runs.
