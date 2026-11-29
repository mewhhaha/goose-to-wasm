# Compiler experiments on frozen Blot2

The reference for each pair was built from `09ace6d` with Clang 23 at O2 without PGO. Times below are milliseconds. Each row compares its candidate with its own reference. Host load varied considerably between experiments. The five alternating watch runs checked Wasm bytes and rendered warnings against a fresh compiler on every edit. The cold runs checked both compilers' outputs and warnings. [Raw measurements](timings.json) · [Watch harness](../../blot2-rebuilds/watch.py) · [Cold build harness](../cold.py)

| Experiment | Affected work, reference → candidate | Application wall, reference → candidate |
|---|---|---|
| Precompute class-call argument transfers and mark stale callees before late discovery rounds | Blot2 lifetime 1,732 → 1,798 | Cold O0 2,298 → 2,302 |
| Propagate dirty roots and changed callee summaries through a reverse dependency worklist, revalidate each witness at use | Blot2 lifetime 1,758 → 1,775, selfhost 368 → 362 | Cold Blot2 O0 2,278 → 2,296 |
| Specialize set transfers and remove duplicate hashing on interning misses | Blot2 lifetime 2,149 → 2,141 | Cold O0 2,759 → 2,823 |
| Replay closed ordinary scalar bodies at the serial checker entry | 2 bodies reused per edit | Watch scalar 646 → 619, structural 705 → 830 |
| Reuse register allocation on identical fixup-free Wasm bodies | Backend 46.8 → 47.1 scalar, 47.4 → 46.2 structural | Watch scalar 440 → 449, structural 512 → 527 |
| Plan independent O2 leaf rewrites in parallel up to the first serial dependency in each chunk | Blot2 optimization 141 → 163 | Cold O2 2,556 → 2,588 |
| Record eligible C location parameters during the first function scan | Selfhost C backend 110 → 105 | Cold O2 C emission 704 → 729 (seven pairs) |

These candidates stay out of the compiler. Both scheduling prototypes preserved evaluation order at the roots. The reverse worklist carried a revalidated path to a dirty dependency but its construction cost outweighed the shorter checks on Blot2. The serial checker proof covered locals and simple control flow but excluded application calls. The backend cache ran after expression lowering. The frequency of matching emitted bytes did not translate into an equivalent saving at that point in the pipeline. The parallel O2 workers fell back at inlining and shared mutations.

The patch files apply independently to `09ace6d` with `git apply`. Rebuild each compiler with the same bootstrap compiler, Goose `--target native -O2`, and Clang 23 `-std=gnu11 -O2 -pthread -lm -ldl`. Use the frozen Blot2 source and stdlib digests in the watch report and pass a frozen compiler source tree to `cold.py --selfhost` when comparing selfhost builds. [Class scheduling](solver.patch) · [Reverse dependency worklist](worklist.patch) · [Set transfers](transfer.patch) · [Checker replay](checker.patch) · [Wasm allocation](backend.patch) · [Parallel O2](opt.patch) · [C location scan](location.patch)

An earlier lifetime preparation variant retained a type graph in watch memory. Timing the section from entry to `life_prepare_nodes` through type flag construction gave 19.9 → 4.7 ms on scalar edits and 19.6 → 5.4 ms on structural edits. Replacing repeated aggregate walks accounted for the gain. A simpler version computes the graph afresh. [Prototype](prep.patch) · [Instrumented runs](type-phase.json)
