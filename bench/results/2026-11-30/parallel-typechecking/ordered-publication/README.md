# Adopting the overlapping Blot2 worker

The coordinator installed the early `collectBatch` result at its normal
call boundary and skipped its own check of the body. The worker had
already run concurrently with `answerBatch` and reused the completed
`ParallelJob.deinit` result through the
[callee exchange](../callee-exchange/README.md). The full checked IR,
direct Wasm64 and four warnings matched the frozen reference at one and
eight compiler jobs.

The adopted work covers the `collectBatch` closure with 242 body entries
and 195 additions to the specialization sequence. This is one selected
sibling pair in a scratch native prototype.

## Ordered patch

The planner receives the state at the fork, the worker result, and the
coordinator's state at the ordered call boundary. The adoption run
never produces an ordered result for `collectBatch`. A separate
reference run checks that body in order for comparison.

The patch preserves the predecessor's rows and shifts worker-local IDs
to the coordinator's next slots. Three duplicate slice types map to
already-interned types from `answerBatch`. The match compares the packed
compiler type records with stable element IDs and empty owner references.
The other types keep the worker's allocation order. The patch also
maps the 437 imported `deinit` effects back to their existing ordered
entries and verifies each effect row. It reconstructs a needs edge
from the worker's recorded call site, since ordinary checking would
record that edge when reusing the completed dependency.

Node, type, symbol, lexical scope, effect, origin and binding rows are
relocated before publishing. Specialization hash chains and the type
index are rebuilt in canonical order. Reclaimable work-list suffixes
stay in the worker, with lookup cursors reset at the join. The planner
checks that it preserves active checking, loop and instantiation
frames. It rebuilds the effect hash for unfinished functions and clears
memoized type properties.

An independent [state comparison](state-check.json) found 85 of 95
arrays byte-identical to ordinary checking. The other ten contain
caches or inactive scratch entries. Active prefixes and all
non-scratch scalars matched. This includes the exact specialization
records, bindings and lookup chain order. The separate
[relocation comparison](relocation-proof.json) checked each rebuilt
durable table before installation.

## Cost

[Three paired rounds](adoption.json) used the same native compiler,
frozen Blot2 input, eight jobs, and direct Wasm64 at `-O0`.

| Mode | Median cold wall |
|---|---:|
| Ordinary | 1.59 s |
| Adopt overlapping result | 2.98 s |

The median within-round increase was 1.40 s. The prototype writes
three full snapshots for a Python planner and captures the adopted state
for verification. Median
planning time was 0.89 s. Validating and installing the resulting
4.98 MB patch took about 2.1 ms. Checker lists indexed by node and
the node records account for most of the patch bytes.
[Timing details](timing.json) and [patch sections](patch-sections.json).

The measured installer cost makes a native planner worth testing on
this same pair. It can collect changed rows and appends directly, then
perform the relocation without full snapshots. For a larger speedup,
the checker needs this publication path across larger ready closures.
Those will require compiler-managed worker tables, shared dependency
results and the same ordered ID assignment verified here. The audit
only proves the selected frozen pair.

## Reproduction

Build `lookahead-compiler.c` from the
[previous callee-exchange experiment](../callee-exchange/README.md).
Copy [capture.c](capture.c), [adopt.c](adopt.c) and
[capture.py](capture.py) into the scratch directory. Run
`python3 capture.py`, then build with Clang 23.1.5 using
`clang-23 -std=gnu11 -O2 capture-compiler.c -lm -ldl -pthread -o goosew-adopt`.

Run [verify-adoption.py](verify-adoption.py) under `taskset -c 0-7` on
the [frozen inputs](../README.md) with `--rounds 3`. Supply the generated
`layout.h` and the uninstrumented `selfhost` source directory at
`3a447e5`. The native compiler invokes [publish.py](publish.py) in patch
mode with the three current-run state images. That planner uses NumPy
2.5.5 with Python 3.14 on Linux. Use `--keep-capture verified` to save
the independent reference and adoption captures for [verify-state.py](verify-state.py).
Only reports and sources are archived. The scratch images are over a
gigabyte per mode. [Run logs](adoption.log.gz).
