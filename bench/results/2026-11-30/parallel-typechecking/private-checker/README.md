# Private checker state at an ordered call

A native worker took over at a real call in Blot2, completed the build,
and produced identical Wasm64, checked IR, and warnings. This demonstrates
that the ordinary checker can resume with private state at a demand boundary.
The experiment published one continuation. It did not speed up a cold build.

## Checking ahead of the ordered traversal

The probe forked workers after globals and gave each the ordinary checker,
including specialization, scope changes and recursive body checking.
The plan selected the 512 most expensive original bodies in a serial trace.
They took 90.23 ms of exclusive work in that trace. A worker skipped a root
if a previous root had already caused it to be checked. The coordinator
continued through the ordinary checker after collecting the measurements.

| Worker mode | Workers | Wall time (ms) | Worker CPU (ms) | Roots attempted | Worker diagnostics |
|---|---:|---:|---:|---:|---:|
| Empty plan | 8 | 6.5 | 0.1 | 0 | 0 |
| Ordinary call closure | 1 | 66.2 | 62.0 | 7 | 1 |
| Ordinary call closure | 2 | 83.2 | 134.6 | 11 | 2 |
| Ordinary call closure | 8 | 285.9 | 944.4 | 27 | 7 |
| Defer calls with prepared signatures | 1 | 177.6 | 168.8 | 470 | 0 |
| Defer calls with prepared signatures | 2 | 123.1 | 218.0 | 484 | 0 |
| Defer calls with prepared signatures | 8 | 88.9 | 431.1 | 495 | 0 |

Seven of eight ordinary workers stopped on a recursion diagnostic absent
from the ordered build. Eight workers visited 15,309 original bodies
counting repeats, covering 5,239 distinct originals, and made 6,764
specialized body visits. Arbitrary entry points change both demand order
and specializations already available in the worker.

Deferring calls uses a prepared, explicit non-generic signature and omits
the callee body. On eight workers it delayed 18,873 calls. The skipped bodies
can affect the caller through effect tracking and recursive dependencies.
The experiment discarded these typed bodies. Equality of the coordinator's
output in this mode verifies that worker state did not affect the ordered
build. [Comparison data](comparison.json) and [raw log](raw.log.gz).

## Does grouping reduce duplication?

The same 512 candidates were assigned to eight slots round robin, grouped
by source file, or grouped by estimated transitive call work. Timings are
medians of three retained rounds after one warm-up, with rotating trial order.
All three used prepared signatures to defer calls.

| Assignment | Wall time (ms) | Worker CPU (ms) | Roots checked | Original body visits | Specialized body visits |
|---|---:|---:|---:|---:|---:|
| Round robin | 79.8 | 431.7 | 495 | 3,314 | 3,972 |
| Source file | 85.3 | 418.6 | 484 | 3,014 | 3,771 |
| Estimated call closure | 80.7 | 414.7 | 478 | 3,136 | 3,754 |

Grouping saved up to 17 ms of CPU and slightly increased wall time in this
probe. Root counts vary because a reached body can satisfy another root in
the same worker. [Samples](partitions-timing.json) and
[partition estimates](partition.json).

## Resuming at the point of demand

The earliest failing root in the one-worker run was
`tryEmitBlockedMatmulRowLoop`. The second probe forked at the ordered call
to that function, after the caller typed its arguments and selected the
callee. Both sides performed the specialization step, checked the body, and
finished checking the call. The worker and coordinator matched across all
28 captured state sections, including active caller state, specializations,
effects, scopes, nodes, symbols, and diagnostics. The boundary took roughly
3 ms of checking per side. The comparison moved 267–268 MB of checker state
in total per run, and that copying is excluded from the boundary time.

In a separate mode the worker became the only continuation. The parent
waited while the child compiled the rest of the program. At jobs 1 and 8
the Blot2 Wasm64 and four warnings matched. At jobs 8 its full checked IR
also matched the jobs 1 control. An effectful generic-call witness produced
identical IR, Wasm64 and native C at jobs 1 and 8 in the control,
state-comparison, and takeover modes. [Witness results](witness.json).

The next small experiment is to publish only the changes from an ordered
call with a checked callee, then add more calls per publication to amortize
validation. The measured boundary has about 3 ms of work available before
copying and coordination. The larger design needs complete callee effects,
provisional specialization IDs, and dependency-aware scheduling. It can
check independent bodies concurrently and publish their deltas in ordinary
demand order.

## Reproduction

Use a scratch copy of `6f0171c51981afe13c951ef053a7cea221bd87a2` and copy
`snapshot.goose` and the three C files to its root. From that root, run
`prepare.py`, `ordered.py`, then `interfaces.py`. Emit native C with
`goosew selfhost/main.goose --stdlib stdlib --target native -O2 --jobs 1 -o compiler.c`.
The emitting compiler was the [verified prefix-experiment baseline](../prefix-publication/README.md)
with SHA-256 `bcda673ac6bc0fa0176f145bacff384e6b317f04c6f0329b77571455770f8f1b`.
Append `snapshot.c`, `ordered.c`, and `interfaces.c` to the generated
translation unit in that order and link with
`clang-23 -std=gnu11 -O2 linked.c -lm -ldl -pthread -o goosew`.
The probe uses Linux process snapshots.

Use the same [frozen Blot2 checkout and stdlib](../README.md) with
[measure.py](measure.py), `--plan plan.txt --target-node 781239`,
and run [compare-partitions.py](compare-partitions.py) with `--plans`
pointing to this directory. Both were pinned to CPUs 0–7 on a Ryzen 7
7800X3D and used Clang 23.1.5. The timed driver emits direct Wasm64 at
`-O0`. [Witness script](witness.py) generates its own input.

To regenerate the plans, decompress [the function-owner trace](owners.log.gz)
to a temporary file. Pass it as `--owners` and supply
[the call trace](../prepared-calls/call-trace.log.gz) as `--trace` to
[plan.py](plan.py) and [partition.py](partition.py).
