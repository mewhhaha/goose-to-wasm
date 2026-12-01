# Reconcile the Blot2 worker's projected rows

The later launch now projects the exact ordered effect, return-root,
specialization, binding, operation, and checking-frame rows. Its
dependency edges still differ. The earlier launch's 37-node shift came
from two generated operators, and matching those operators also fixes
the earlier specialization payload. The ordered checker still produces
the output in both experiments.

## Identify the earlier allocation shift

The [previous audit](../keyed-specialization/README.md) found the shift
beneath `reusableModules`. Recording exclusive allocation spans in both
the worker and ordered check isolates all 37 surplus nodes in two
operator syntheses and their bodies. Both operand types already exist
at launch. The structural operator key had rejected those types.

The new key uses the prior structural rules first. For an operand those
rules reject, it can use the exact type ID and descriptor from the
shared launch prefix. The allocation planner still requires matching
ownership spans and bounds before pairing rows. Both operator
functions now map to the coordinator's copies.

| Earlier-cut projection | Before | After | Ordered |
|---|---:|---:|---:|
| Node appends | 73,139 | 73,102 | 73,102 |
| Type appends | 1,394 | 1,392 | 1,392 |
| Symbol appends | 6,135 | 6,131 | 6,131 |
| Scope appends | 9,851 | 9,847 | 9,847 |
| Token appends | 554 | 548 | 548 |
| Operation function appends | 67 | 65 | 65 |
| Differing specialization payload rows, out of 411 | 400 | 0 | 0 |

All 18,902 anchored node IDs now agree with the ordered comparison.
Ten anchored node contents still could not be fully compared in that
audit.
[Shift and owners](early-shift.log.gz) · [Operator match](early-operator-alias.log.gz).

## Map forwarded summaries and the outer frame

The late worker starts with one effect on the inherited
`checkProjectMode` function and receives another 768 effects and two
return roots. The coordinator has the completed lists before demand.
The worker records the exact added intervals in the packet. The planner
checks the entire ordered list, relocates the function and root IDs,
and maps each added row only when the expected row is present in its
position and has no conflicting owner. Unmatched receipts keep their
existing projection.

Mapping these two lists eliminates the later launch's surplus and
all of their row differences. The entry frame also uses the ordered
caller's frame as parent after verifying the worker entry and that both
sides have empty nonlocal need lists. All 850 checking frames then
agree. The later launch's six Wasm and IR rows at one, four, and eight
jobs reproduce the pinned outputs and diagnostics. All match the
28,907 effect rows, 2,347 return roots, and 411 specialization rows.
With the experiment disabled, 10,061 usual equivalence cases match
the preceding compiler.
[Later audit](late-frame-alias.log.gz) · [Wasm, eight jobs](late-wasm-j8.json.gz) ·
[IR, eight jobs](late-ir-j8.json.gz) · [Ordinary equivalence](ordinary-equivalence.json).

The intermediate cut 629077 also matches those three tables and the
checking frames in a separate audit. The original early cut 363316
matches the specialization payload and checking frames. Its effect-row
identities are eight short of the ordered result. After ignoring list
links and comparing return-root identities, it has nine surplus and
13 missing roots. These comparisons use each launch's own ordered
reference.
[Intermediate audit](middle-frame-alias.log.gz) · [Early summary audit](early-frame-alias.log.gz).

The previous report's 1,904-to-48 surplus reduction measured
expression-root rows. The effect surplus in those runs was 762.
The links above report each table independently.

## Locate the remaining edge differences

The later worker's projected dependency-edge suffix has 32 surplus
identities and 15 missing ones. Looking up exact edge keys under frames
already paired to intervening coordinator work accounts for 30 of the
surplus, leaving two extra and the same 15 missing. The lookup is a
partial experiment. A smaller edge count alone cannot show whether
every ordered edge was preserved.
[Edge identity comparison](late-edge-set.log.gz).

The [call journal](../edge-journal/README.md) reconstructs the missing
edges and verifies their complete ordered sequence.

Several missing edges are calls into project-packet codecs from frames
in the ordered build. An incremental experiment can record the worker
call token, target specialization, and caller frame, then synthesize a
reuse edge where the coordinator already has the callee and the worker
instead entered its body. It must place the edge at the corresponding
ordered call and check the full sequence. This targets 15 missing rows
on the later cut. It covers correctness and has no demonstrated
cold-time gain.

A longer-term design can assign a body to a worker using its specialization
identity, suspend it on unresolved calls, and let the coordinator commit
durable rows in order. This would avoid reconstructing dependency events
by comparing whole checker snapshots. It also needs a private scratch
and row-publication protocol. The previously measured waits give the
scheduler a target for recovering time before demand.
[Launch wait sweep](../keyed-specialization/README.md#move-more-work-off-the-critical-path).

## Cold timing

Nine alternating rounds use the same Clang 23.1.5 `-O2` binary with
ordinary and later-launch arms. Both emit direct Wasm64 `-O0` at eight
jobs without a compiler cache. The runs are pinned to CPUs 0–7 of an
AMD Ryzen 7 7800X3D and use the same frozen sources and standard library.
The later arm waits for the packet and prepares the projection. It still
runs the ordered body, with the extra post-check comparison disabled.

| Later launch, median | Time |
|---|---:|
| Launch to demand | 24.8 ms |
| Packet ready after demand | 41.2 ms |
| Plan after the wait | 11.3 ms |
| Ordered body check | 24.4 ms |
| Paired cold change vs ordinary | +88.2 ms |

The ordinary cold median is 1,614.3 ms. Waiting and planning alone take
longer than the ordered body, before any installation. The stronger
state proof leaves the cold speed target open.
[Timing and CPU pressure](late-planning-timing.json.gz) · [Timing summary](late-planning-summary.json).

## Reproduce

Generate the multiple-receipt compiler C and runner from the
[keyed specialization experiment](../keyed-specialization/README.md#reproduce).
Apply [origins.py](origins.py), [returns.py](returns.py), [edges.py](edges.py),
[operators.py](operators.py), [effects.py](effects.py), and
[frames.py](frames.py) in sequence and build the required variant with
the same Clang invocation. Apply [run.py](run.py) to the multiple-receipt
runner that already has the extra-receipt comparison.

With the same frozen inputs and fixture module, use these flags on the
frames variant for the later audit.

```text
--launch 325635 --split --late-receipts --inherited 363250
--inherited 1487327 --inherited 446287 --inherited 441229
--peer-function 96917 --peer-return-roots 96917 --replay-owner
--peer-function 446287 --keyed-original 449177 --keyed-index
--peer-wait-us 50000 --project --audit-wait --allow-rejected
--alias-return-receipts --alias-effect-receipts --prefix-operator-types
--reparent-build-frame --relocation-sets --trace-charge --without-baseline
```

Add `--alias-need-edges` for the partial edge pairing. Replace the launch
with 629077 for the intermediate audit. For the early audit use 363316,
keep only inherited ID 363250, and add peer functions and return-root
selections 1021794 and 441229. Use the returns variant with
`--relocation-trace 1024181` for the first-shift diagnostic.

For the later timing, drop `--without-baseline` and `--relocation-sets`,
add `--no-audit --rounds 9`, and run [summary.py](summary.py) on the
uncompressed JSON. The output matrix instead removes
`--relocation-sets` and runs at one, four, and eight jobs with and
without `--ir`.
