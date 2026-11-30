# Reusing a completed callee during overlapping checking

A speculative Blot2 worker paused at `ParallelJob.deinit`, received the
ordered checker's completed result, and resumed `collectBatch` while
`answerBatch` continued. The `collectBatch` worker visited the same 242
source bodies in the same order as ordinary checking. Its return type,
parameter types, function flags, and ordered caller-visible effect record
matched.

The coordinator still performs the authoritative check of `collectBatch`
after `answerBatch`. The early result has only been verified and can
serve its own callers inside the worker. It has not been published back
into the coordinator.

## What crossed the boundary

The [previous trace](../persistent-checker/README.md) found one extra
source body when starting `collectBatch` early. In this probe, the ordered
checker publishes immediately after that dependency check, before
finishing the rest of `answerBatch`. The consumer requests the result
after ordinary callee selection and signature preparation. The ordinary
caller then applies the imported effects, with the dependency body
skipped in the worker.

The 14,048-byte record contains the inferred `void` result and 437
effects. Of those, 436 reference a global symbol present at the fork.
One references formal slot zero. The receiver verifies the declaration
and signature, relocates formal slots to its symbols, and rebuilds the
effect list with the normal effect insertion helper. It reindexes the
inferred result type so the ordinary caller sees `void`. Unsupported
environments, outer exits, diagnostic changes, and unmappable roots
keep the worker on the ordinary checking path.

Full checked IR, direct Wasm64 and all four warnings matched the pinned
output at one and eight compiler jobs. These comparisons exercise the
whole driver and check that the speculative execution preserves its
authoritative result. Direct comparison of the worker and coordinator
records verifies reuse of the dependency. The worker installed all
437 effects in every replay. The two `collectBatch` effect records both
contain 441 effects in the same order.

## Timing

Seven [matched rounds](paired.json.gz) rotated the ordinary control,
early checking alone, and early checking with dependency reuse. All
timed runs used the same executable and eight surrounding compiler
jobs. Median wait from worker request to receipt was 0.258 ms, including
a 0.209 ms producer check and publication interval. Receipt followed
publication by 6 μs. The two sibling checks overlapped for 12.32 ms
at the median.

| Mode | Median cold wall (ms) | Median paired change from control (ms) |
|---|---:|---:|
| Ordinary | 1506.66 | 0.00 |
| Early checking alone | 1509.22 | −4.26 |
| Early checking with reuse | 1510.73 | −1.63 |

The driver still checks both bodies in order, and these small cold
differences do not establish a speedup. Calculating when the early
result could have replaced the second check gives 8.26 ms at the median
before charging for publication. [Timing summary](summary.json).

The [initial receiver](inferred-return-rejection.json) rejected
`deinit` because its signature had not yet inferred the return type.
That run fell back to ordinary checking and matched Wasm64. The final
receiver permits the unresolved result and accepts the published
`void` through the normal type index update.

## Type identities still need ordered publication

The [allocation audit](type-audit.json.gz) rendered the added types and
the specialization bindings for the predecessor, worker and
coordinator. All 195 specialization descriptors matched in sequence
for `collectBatch`. It added the same number of nodes, symbols and
scopes in both paths. The worker added three slice types already
created by `answerBatch` at the later ordered demand.

| Type | Worker ID | Ordered ID from `answerBatch` |
|---|---:|---:|
| `const blot_check_types::ClosedRow[:]` | 35699 | 35583 |
| `const blot_check_types::OperationRow[:]` | 35706 | 35587 |
| `const blot_reuse_composite_resolution_cache::Dependency[:]` | 35848 | 35624 |

The remaining 484 rendered type descriptors appeared in their ordinary
allocation order. [type-map.py](type-map.py) reconstructs the
[observed relocation](type-map.json.gz) for all 487 worker types from
the audit. This is an offline measurement on this workload using
rendered descriptors, including kind, flags, size and alignment.
Publication needs the compiler's exact interning keys and remapping
for every referencing table.

The next small step is to record semantic type keys during worker
checking and apply this relocation to a typed result before comparing
its checked IR. The larger design can keep provisional IDs local to
persistent workers and share completed callee summaries and type
identities as they become available. These runs give a bound for the
one sibling pair. Larger pairs still depend on sharing many callee
results and qualifying their publication.

## Reproduction

Use a scratch copy of `17d404e`. Copy the ordered-delta
[instrumentation](../call-publication/README.md) and apply
`instrument.py`. Copy [exchange.goose](exchange.goose) and run
[exchange.py](exchange.py) from the scratch root. Emit `compiler.c`
by the same bootstrap and native `-O2 --jobs 1` command as the
ordered-delta experiment, then run `layout.py` with its `delta.c`.

Use [lease.c](../persistent-checker/lease.c) and
[lease.py](../persistent-checker/lease.py) to produce `leased.c`.
Copy [the prior lookahead C file](../persistent-checker/lookahead.c)
and [peer.c](peer.c) into the scratch directory. Run [lookahead.py](lookahead.py),
then compile `lookahead-compiler.c` with
`clang-23 -std=gnu11 -O2 lookahead-compiler.c -lm -ldl -pthread -o goosew`.

Run [measure-exchange.py](measure-exchange.py) with
`--require-exchange --runs 7` and the compiler, frozen Blot2 input, and
stdlib from the [parent report](../README.md). All runs used CPUs 0–7
and the default host memory settings. Node IDs select the sibling
calls on the frozen source. Use `--audit-only` for the separate type
and specialization audit.
