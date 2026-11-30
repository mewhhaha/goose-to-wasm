# Resume the larger Blot2 check across an ordered dependency

The `run` worker first reaches `solveObligationsPublic` through
`replayEdits`. In the ordinary order, `processSingle` has already
checked the wrapper through the underlying recursive
`solveObligations` routine. Entering the wrapper first reverses
which declaration is active when a descendant returns to it.
The worker reaches the active-frame diagnostic five times.
The corresponding ordinary check has a completed wrapper by the time
`replayEdits` needs it. [Call-stack trace](cycles.json.gz).

The existing dependency exchange can publish the coordinator's
completed wrapper result. The worker accepts the same declaration,
signature and two effects, then continues at that call. Both the
waiting and ready-only forms remove the worker's recursion diagnostic
at the outer launch. The summary was already available when the worker
requested it at that launch.

At the nested launch before `lower`, the previous implementation
closed dependency slots when `lower` returned. The coordinator checks
the wrapper later in `compile`. Closing the slots at the actual
ordered `run` demand admits that result. A paired control using the
old closure point records one diagnostic and zero accepted summaries.
The new closure point records zero diagnostics and one acceptance.
These runs leave ordinary checking authoritative for Wasm and warnings,
which match the frozen baseline.

## Reuse earlier completed checks

The profile records inclusive body-frame intervals in the worker and
coordinator. It selects disjoint worker intervals for stable
declarations whose coordinator body completes before worker entry.
It requires the existing packet gate to admit every reused summary.
The adaptive pass reconsiders child calls when a larger candidate fails
that gate. Training rounds are separate from the five alternating
eight-job measurements, and both measurement arms use the same
executable, compiler flags, and frozen Blot2 inputs on CPUs 0–7.

| Launch and selection | Worker body checks | Accepted summaries | Median paired worker change |
|---|---:|---:|---:|
| Outer launch, wrapper only | 7,384 | 1 | |
| Outer launch, first group | 7,176 | 30 | −4.1 ms |
| Outer launch, adaptive group | 6,780 | 47 | −24.8 ms |
| Before `compile`, first group vs its control | 3,912 | 7 | −2.7 ms |
| Before `lower`, first group vs its control | 4,503 | 7 | +2.1 ms |

[Initial group and controls](ready-bodies.json.gz) ·
[Raw intervals](ready-bodies.log.gz) ·
[Adaptive group and controls](adaptive.json.gz) ·
[Adaptive trace](adaptive.log.gz).

Some high-cost calls remain outside the summary protocol. For example,
`emitInstance` takes about 34 ms in the worker profile and its stored
effects include a mutation of `snapshot`, a local of a specialized
`some` function. The packet accepts stable globals and arguments by
formal slot. Omitting the other roots would change caller-side
mutation checks. [Effect root audit](effect-roots.json).

## Remaining cost at ordered demand

The main-packet run with the adaptive group produces **181.8 MB**.
It spends **85.8 ms** packing and delivers the packet **171.6 ms after
demand**. The repeated ordered call takes **87.0 ms** in that sample.
Even discarding the entire measured packing time would leave about
**1.2 ms** of estimated time before the ordered checker finishes,
before any placement of the worker's result. The installation trial
also finds a conflicting typed symbol. The optional node anchors hit their original capacity. Expanding
that capacity exposes the same symbol conflicts in all four trials.
[Installation without anchors](installation-no-anchors.json) ·
[Anchor limit](installation-anchor-limit.json) ·
[Expanded anchors](installation-expanded-anchors.json).

The dependency exchange now reaches the larger call's publication
boundary. A near-term change can give the largest rejected results
validated identities for their nonlocal roots, then measure the calls
that become reusable. That requires mapping the root's enclosing
specialization and slot and preserving the effects observed in the
resumed caller. The present packet cost remains large even with that
improvement. A longer-term checker can journal private allocations as
it works and share ready canonical specialization results before
rechecking whole closures. Both are needed to avoid the measured
duplicate checking and the post-check copy.

## Reproduction

Start with the [worker diagnostic C](../closure-sweep/README.md#reproduction).
Run [trace-cycle.py](trace-cycle.py) with the C input and a new output
path. Build it with `clang-23 -std=gnu11 -O1 -lm -ldl -pthread`.
Run [run.py](run.py) pinned to CPUs 0–7 with the compiler, frozen
Blot2 entry, standard library, previous
[measurement helpers](../native-live-ownership/measure.py), and output
path. Use `--extended` for both additional launch points.

Run [profile.py](profile.py) on the trace C and compile using `-O2`.
Use [ready-bodies.py](ready-bodies.py) with the same arguments as the
trace runner. For adaptive selection add
`--only-window 10092:10311:1038700 --adapt 5`.
Use [try-install.py](try-install.py) with both resulting plan files to
exercise the native installation gates. Add `--anchors` for the
optional anchor probe. For the expanded variant set
`OWN_ANCHORS = 1048576` in the generated C and compile with `-O1`.

Run [audit-effects.py](audit-effects.py) using the
[image reader](../ordered-publication/images.py), the early capture
directory and layout from the
[earlier installation](../early-installation/README.md#reproduction),
and an output path.
