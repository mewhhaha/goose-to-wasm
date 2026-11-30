# Persistent checker handoff and evaluation ahead of demand

One persistent native thread took five ordered Blot2 callee checks with
about 0.20 ms of dispatch overhead in total. It borrowed the live compiler
state and returned it to the coordinator. Full checked IR, direct Wasm64,
and four warnings matched at `--jobs 1` and `--jobs 8`. The thread ran
one callee at a time while the coordinator waited.

## Borrowing checker state

The [probe](lease.c) borrows the existing Program, Checker and native
array regions, along with the necessary native runtime metadata. The
worker uses its own native stack and returns changed runtime metadata
before allowing the coordinator to continue. This removes process creation,
page scans and copies of compiler table data at each selected call. It
relies on exclusive access to the mutable state. The generated-C
instrumentation is specific to this native compiler build.

Nine [paired cold samples](lease-five.json) used one Clang 23.1.5 `-O2`
executable on the same frozen Blot2 input with default huge-page settings.
The control ran the original ordinary callee check on the coordinator.
The candidate sent the [same five closures as the earlier delta probe](../call-publication/README.md)
to one persistent native thread. Orders alternated on logical CPUs 0–7
after the warm-up. Surrounding compilation used eight jobs.

| Paired metric | Median |
|---|---:|
| Cold wall change | −13.67 ms |
| Type checking change | +4.71 ms |
| Lifetime analysis change | −15.52 ms |
| Worker checking for five calls | 52.58 ms |
| Dispatch and startup for five calls | 0.198 ms |

The cold difference occurred in lifetime analysis. This experiment found
no checking speedup, with the coordinator waiting during every handoff.
The first handoff included thread startup and took about 119 μs beyond
checking. The four subsequent medians ranged from 13 to 26 μs.
All 16 [witness rows](witness-lease.json) matched, including generic
instantiation, default arguments and an error diagnosed inside the worker.
That witness also compared native C.

## Starting the next sibling before its demand

A second [probe](lookahead.c) forked just before a chosen callee and
evaluated a later sibling using the ordinary checker on the earlier
state. The coordinator continued through the ordinary call sequence
and checked the second callee at demand. Both had the same caller in all
nine pairs. The probe compared their footprints and kept the ordinary
result authoritative. Frozen Blot2's Wasm64 and warning digests matched.

The table reports one run per pair. Extra entries count the multiset
difference in source tokens for checked bodies. A token groups visits
to the same source body, including multiple specializations of it.
The number also visited by the predecessor measures duplicated body
families. It does not identify an exact specialization match.

| Predecessor → later callee | Overlap (ms) | Early vs ordered body entries | Extra visits also in predecessor | Early vs ordered specializations |
|---|---:|---:|---:|---:|
| `processSingle` → `run` | 148.09 | 7,385 / 3,030 | 4,236 of 4,449 | 2,846 / 1,537 |
| `check` → `compile` | 47.82 | 1,004 / 909 | 40 of 106 | 86 / 47 |
| `complete` → `build` | 48.93 | 1,951 / 850 | 1,094 of 1,137 | 981 / 411 |
| `initOpen` → `complete` | 26.79 | 1,402 / 1,313 | 88 of 99 | 735 / 710 |
| `check` → `lower` | 23.44 | 699 / 589 | 94 of 134 | 251 / 189 |
| `answerBatch` → `collectBatch` | 11.86 | 243 / 242 | 1 of 1 | 195 / 195 |
| `effectHeaders` → `validateMemberRequirements` | 13.41 | 1,226 / 837 | 384 of 424 | 465 / 322 |
| `collectModuleHeaders` → `validateModuleBodies` | 58.11 | 1,920 / 262 | 1,597 of 1,674 | 743 / 139 |
| `allBodies` → `check` | 6.01 | 230 / 227 | 3 of 8 | 46 / 46 |

All nine produced different counts or ordering of body entries. The
early `run` check produced a diagnostic absent at ordered demand.
Early `collectBatch` added one visit to `ParallelJob.deinit`, a method
already checked by `answerBatch` at ordered demand. Removing that entry
from the early trace gives the exact ordered sequence of source tokens.
The early checker still appended 3,020 effect rows versus 2,583 at
demand. [Footprints and body order](lookahead.json.gz) and
[dependency tokens](collect-batch-token-map.json).

This narrows the next experiment to sharing completed callee work.
`collectBatch` is a small witness with about 12 ms of overlap and one
extra source body. Measure how far it can advance before requesting
the checked `deinit` result and when that result first becomes available. The larger design needs
persistent workers with private local tables, resolution and effect
requests for shared callees, and ordered publication of canonical IDs.
Speculating entire sibling closures duplicates too much work on the
larger cases above.

## Reclaiming checker scratch

An independent [Goose probe](reclaim.py) reclaimed scratch linked-list
rows at callee return. It kept the suffix when a known surviving integer
list or pointee could still reference it and whenever the callee added a
contextual float record that could retain a binding list. Otherwise it
restored surviving list tails and invalidated the integer lookup cursors
before the next reuse.

On Blot2, integer rows remaining at the end of checking fell from
992,478 to 5,046. Binding rows fell from 55,663 to 1,205. Nine paired
cold rounds measured a median peak RSS reduction of 17.85 MiB,
a checking change of −0.02 ms, and a cold wall change of −1.82 ms.
These times do not establish a speedup. Checked IR, Wasm64 and warnings
matched at one and eight jobs. The [output equivalence run](reclaimed-equivalence.json.gz)
found zero differences across 10,061 comparisons, including the
self-hosted compiler. The scratch reduction is useful for bounding
private worker state. [Timing and row counts](reclaimed-work.json).

## Reproduction

Use the [ordered call probe](../call-publication/README.md) to produce
`linked.c`. Put [lease.c](lease.c) beside it and run [lease.py](lease.py)
to produce `leased.c`. Compile with
`clang-23 -std=gnu11 -O2 leased.c -lm -ldl -pthread -o goosew-lease`.
Run [measure.py](measure.py) with `--lease --rounds 9` and
`--calls 189105,698743,450535,450606,1028981` on the pinned Blot2 and
stdlib paths. [witness.py](witness.py) takes `--lease` as well.

Run [lookahead.py](lookahead.py) with [lookahead.c](lookahead.c) beside
`leased.c` and compile `lookahead-compiler.c` with the same Clang flags.
It uses the native record indices emitted for this compiler. The table
fields are listed in the generated `layout.h`. Run
[measure-lookahead.py](measure-lookahead.py) on the same frozen workload.
It runs each pair in its own process at eight jobs.

Run [reclaim.py](reclaim.py) in a scratch copy of `113d78c`. Emit the
native compiler with the same emitter, then compile it with Clang
23.1.5 at `-O2`. [measure-work.py](measure-work.py) alternates the
reclamation toggle in the one resulting executable. The equivalence run
used `tests/output_equivalence.py` at eight jobs with that executable
as baseline and a shell wrapper that set `GOOSE_RECLAIM_CHECK_WORK=1`
as candidate. All Blot2 runs used CPUs 0–7, direct Wasm64 `-O0` and the
[parent report's frozen inputs](../README.md).
