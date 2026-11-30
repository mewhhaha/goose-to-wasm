# Checker table growth on frozen Blot2

The ordinary checker needs private node, scope and symbol allocation to make
large body regions eligible for workers. Allowing those allocations still
leaves shared type, effect and specialization publication to coordinate.

The [trace](final-round.tsv.gz) extends the earlier
[region instrumentation](../continuations/README.md#remaining-serial-cost).
Each row records the current function, call or body position, phase ID,
elapsed nanoseconds and net entries added to the node, type, symbol, scope,
effect and specialization tables. Recursive body checks get their own owner,
so the outer call's selection span can include preparation of a new callee
without including that callee's measured body spans. Intervals track net table
length, which can miss writes to pre-existing entries, reads of values
created earlier, or appends that are later undone.

The [three runs](state-cost.json) matched the frozen Blot2 Wasm64 and warnings.
The table reports medians on pinned CPUs 0–7. These times are from the
instrumented compiler and describe cohort size. They are estimates of the
work a scheduler could encounter, with no claim of independence or speedup.

| Exclusive phase | Total (ms) | No growth in any tracked table (ms) | No type, effect or specialization growth (ms) |
|---|---:|---:|---:|
| Body | 91.30 | 1.86 | 69.05 |
| Receivers and arguments | 34.92 | 12.25 | 30.63 |
| Selection | 68.81 | 38.19 | 48.08 |
| Conversion and effects | 32.28 | 14.86 | 19.24 |

Across 7,876 bodies, none had zero net table growth in every measured
interval. Allowing node, symbol and scope growth admits 1,523 complete
bodies under the table-growth screen. Their body and argument checking took
13.35 ms in total. No measured type, effect or specialization growth in a
region does not prove the region can run in parallel.

The heaviest qualifying bodies included `osCause` and `error_name`, which
use large matches returning string slices, and a specialized standard-library
block. Scalar statement publication misses those shapes. A focused first
slice for private allocation can check and relocate an entire value-producing
match in a prepared function. Its payoff on Blot2 is bounded by a few
milliseconds and would mainly verify allocation, relocation and join order.

Allowing a body to yield at type interning, specialization and effect updates
exposes a larger cohort. Roughly 99.7 ms of body and argument checking occurred
in intervals without net growth in those three tables. Eight ideal workers
could save at most 87 ms on that cohort before dependencies, coordination
and publication. The architecture needs to reuse the ordinary checker in
worker-local arenas, retain state across yields and preserve coordinator
order for shared updates. The trace alone cannot predict the achieved gain.

## Reproduction

Apply [trace-regions.py](../continuations/trace-regions.py) followed by
[trace-state.py](trace-state.py) to a scratch copy at `d2075f2`. Build as
native C with the verified baseline compiler and Clang 23.1.5 at `-O2`.
Run [measure-state.py](measure-state.py) on the pinned Blot2 entry and stdlib
with the earlier [region metadata](../continuations/region-cost.json) as
`--reference`. The raw trace stores the last of the three rounds.
