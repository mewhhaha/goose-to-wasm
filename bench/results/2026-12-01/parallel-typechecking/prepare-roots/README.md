# Root versions across the Blot2 prepare checkpoint

Running one root producer early makes all 5,364 effect lists and 1,232
return-root lists match. The projected 1,607,143 nodes and 113,751
symbols still match byte for byte. The audit still finds expression-root
differences, one variable row difference, and different lengths for the
environment and syntax indexes. The `prepare` checkpoint remains
diagnostic.
[State traces and measurements](analysis.json)

## The single-root dependency

The second worker first copied symbol 4817 into expression 362357
with only `(4765,1)` and `(789,0)` in its root list. Ordered checking
adds `(3116,1)` in body 367838 before that copy. The worker reaches
its copy at 25.68 ms and runs the same producer at 84.35 ms. The
coordinator produces the root at 78.55 ms. Times are relative to the
start of the second worker's `prepare` body in one trace.
[Write trace](trace.log.gz)

Waiting for the coordinator's root at the consumer took 56.63 ms.
The packet arrived 32.09 ms after demand and the audit rejected
the receipt because its predecessor root row had a different
canonical ID. Running the producer early cost 0.58 ms and the
packet arrived 25.18 ms before demand in that run. This measures
the producer and packet readiness, with projection and verification
still required at the join.
[Receipt trace](receipt.log.gz) · [Early-producer trace](early.log.gz)

| Audit differences | Original | Early producer |
| --- | ---: | ---: |
| Expression-root lists | 237 | 84 |
| Symbol-root lists | 22 | 1 |
| Effect lists | 8 | 0 |
| Return-root lists | 11 | 0 |
| Mismatched tables outside the root-list comparison | 7 of 37 | 3 of 37 |

The effect and return-root tables are included in the table count.
The [original dependency comparison](../prepare-allocations/dependency-lists.json.gz)
and [early-producer comparison](early-dependency-lists.json.gz) also
track list order. Removing the earlier scope mask on symbol 4817
left the missing root and increased the projected effect table by
56 rows.
[Scope probe](skip-old-scope.log.gz)

## The root reads need different versions

The remaining 84 expression differences come from two inputs.
Six expressions in the worker's body 1319713 copy tails of symbol
4817's list before that list has its last root. The other 78
expressions take their roots from symbol 3312 in 39 specialized
bodies, two expressions per body. The ordered `complete` grows
that symbol's list from 19 to 57 entries. Ordered `prepare`
starts with 57 and adds another 39. The worker starts with 19
and runs producers in a different order. Removing `complete`'s
additions from that worker sequence gives the exact 39 additions
made by ordered `prepare`.
[Cohort trace](cohorts.log.gz) · [Root sequences](analysis.json)

A diagnostic seeds the 38 known prefix additions before the
worker enters body 877958. At the join, it verifies the values
and order against the coordinator's actual list and aliases the
rows to the authoritative IDs. The 78 later expressions and the
symbol list match, but 174 earlier expression rows now have extra
roots. Their bodies still require the 19-entry version. The six
expressions using symbol 4817 still differ. The packet was ready
22.40 ms before demand in this run. The prefix values come from the
trace to test which reads need them. The diagnostic stops after
comparing the states.
[Prefix audit](prefix-alias.log.gz) · [Compared lists](prefix-dependency-lists.json.gz) ·
[Scoped-root installation follow-up](../body-root-versions/README.md)

## Implications for the next checkpoint

The smallest useful follow-up is to replay the old root version for
the earlier bodies and supply the extended version only to the 39
later specializations, then verify the remaining variable and index
differences. Waiting for the 38-entry prefix at the body boundary
would stall about 82 ms in the recorded trace. The previous
profile assigns about 19 ms of ordered work to the entire
`prepare` group, so even removing all of it would save about
one percent of a 1.5 s cold build before including join costs.
[Ordered profile](../worker-overlap/archive-replay.json)

A larger change would let the coordinator publish immutable root
heads with each resumable body slice. Workers could run ready
slices, record the root versions they read, and leave the
coordinator to replay write order and rerun any slice whose
inputs changed. That requires an explicit read set and a
cheaper body-level join. It can expose work across several
checkpoints and needs a new matched cold benchmark to measure
the benefit.

## Reproduce

Use the generated mapped-declaration C and runner from the
[previous audit](../prepare-allocations/README.md#reproduce).
The input C SHA-256 is
`4bca8e49ff3c9bf95fe86a7f2c084deabdae6115b61d083ebd0dc024a4c978ce`.
Build using Clang 23.1.5 with
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the frozen inputs and [check script](../launch-mirror/check.sh).
The recorded comparisons use these common options.

```text
--launch 9854 --index-bounds --early-ownership --stream-call 1035240
--stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys
--only audit-second --prepare-origins --capture-owner-spans
--prepare-differences --mapped-declarations --plain-output
```

- Apply `root-trace.py` to the C and `root-trace-run.py` to the
  runner. Pass `--prepare-root-trace` to trace the producer and consumer.
- Apply `root-order.py` and `root-order-run.py` to the traced C and
  runner. Add `--prepare-root-mode receipt` or `--prepare-root-mode early`.
  Use `--dump-dependencies DIR` and the
  [dependency comparator](../../../2026-11-30/parallel-typechecking/independent-checkpoints/dependencies.py)
  to compare the three resulting states.
- Apply `root-cohorts.py` to attribute all remaining root differences
  during the early-producer audit. It keeps the audit rejection.
- Apply `root-prefix.py` to the cohort C with `cohorts.log.gz`. Apply
  `root-prefix-run.py` to the runner and add `--prepare-root-prefix`
  to the same early-producer audit.
- Run `analyze.py RUNS OUTPUT` against the archived logs to reproduce
  the event and difference summary. The JSON run records preserve the
  binary digests and compiler arguments.

With root probes disabled, the cohort executable passes both
`initOpen` and `complete` state audits (39 and 37 exact tables).
Their installations match ordered checked IR, Wasm64 and four
warnings at 1, 4 and 8 jobs. These are correctness controls.
[Control runs](control.json.gz) · [Control trace](control.log.gz)
