# Reuse a Blot2 specialization with different local IDs

The early build worker now reuses the coordinator's `checkProjectMode`
result. The worker checks 1,252 body entries, down from 1,661 with the
previous two receipts. Batched local-root lookup brings the packet to
within a median 0.9 ms of ordered finish, arriving first in six of nine
rounds. The packet still arrives about 24 ms after demand and the
coordinator produces the final output.

## Match the specialization and its signature

The [dependency experiment](../dependency-closure/README.md) found the
same specialization under different function IDs. The new hook runs
after the normal specializer prepares the declaration and before it
checks the body. The coordinator publishes effects and return roots
when its check finishes. The worker verifies the original declaration
and bound type key, then compares the result and parameter types using
their structural identities. Only the worker's own IDs are used to
apply the receipt. A missing, different, or late receipt falls back
to the ordinary worker check.

For the measured target the coordinator ID is 1487327 and the worker
ID is 1518443. The worker matched both keys and applied 769 effects in
all nine keyed rounds. The key reduces 409 body entries across the
worker's check, including repeated calls outside the 118-entry source
subtree that led to the investigation. The first run's remaining extra
source-backed entries all have origins the coordinator visited between
launch and demand.
[First run](first-smoke.log.gz) · [Body origins](first-origins.json.gz).

| Median stage | Prior two receipts | Add keyed receipt |
|---|---:|---:|
| Body entries in worker | 1,661 | 1,252 |
| Worker check | 90.3 ms | 75.9 ms |
| Packet ready after demand | 51.6 ms | 33.8 ms |
| Packet ready after ordered finish | 26.0 ms | 8.6 ms |
| Paired cold difference vs ordinary | +98.2 ms | +85.3 ms |

In the same round the packet moves 17.1 ms earlier at the paired median.
The keyed mode is 41.2 ms faster than the preceding worker variant at
the paired cold median. The ordinary cold median is 1,587.5 ms.
[Keyed timings](keyed-timing.json.gz) · [Keyed summary](keyed-summary.json).

## Batch the local-root lookup

The basic receipt repeatedly scans the symbol array for each local
effect. The indexed version gathers the requested slot, type, and
flags, scans the symbol array once, and checks the same declaration
source and owner key for each matching candidate. An ambiguous match
causes the same fallback as an absent match. Both versions produce
the same ordered vector of effect roots and kinds in the isolated
worker. This optimization does not change the packet format.

| Median stage | Repeated symbol lookup | Batched symbol lookup |
|---|---:|---:|
| Receipt read and apply | 10.9 ms | 1.2 ms |
| Worker check | 75.0 ms | 64.5 ms |
| Packet ready after demand | 33.7 ms | 23.9 ms |
| Packet ready relative to ordered finish | +8.9 ms | −0.9 ms |
| Rounds ready by ordered finish | 0 / 9 | 6 / 9 |
| Paired cold difference vs ordinary | +83.3 ms | +45.3 ms |

The paired receipt and publication reductions are 9.6 and 9.7 ms. The
indexed mode uses 12.1 ms less worker user CPU at the paired median.
The ordinary cold median in this series is 1,525.7 ms. Each full cold
timing includes both worker activity and the ordered check. Both
series rotate three arms of the same executable under CPUs 0–7 of
an AMD Ryzen 7 7800X3D, using Clang 23.1.5 `-O2` and the same frozen
Blot2 and standard library. The timed command generates direct Wasm64
at `-O0` with eight jobs and no compiler cache.
[Indexed timings](index-timing.json.gz) · [Indexed summary](index-summary.json).

## Publication and ordered state

All 561 projected specialization keys match their ordered positions in
the audit, including 150 specializations already checked by the
coordinator before demand. The projection still contains 37 excess
nodes, two excess types, and two missing return roots. The expression-root
table has 1,904 extra rows and the effect table has 762 extra rows.
The coordinator retains the ordinary check because
the projected packet and its indexed tables still differ. The one full
audit measured 13.4 ms for staging after publication. This was an
instrumented state comparison. The projected specialization row fields
still differ in 400 of the 411 new rows. Matching keys establishes the
identity and order of bodies, while the translated payload still needs
to match.
[Indexed state audit](indexed-audit.log.gz).

Both the checked IR and Wasm match the pinned output and diagnostics
at one, four, and eight jobs. The indexed specialization receipt is
applied in all six rows. The compiler without the experiment enabled
agrees in all 10,061 usual equivalence cases.
[IR, eight jobs](output-ir-j8.json.gz) · [Wasm, eight jobs](output-wasm-j8.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Move more work off the critical path

An exploratory sweep spans eight launch cuts with inherited dependencies
enabled. At four earlier cuts the keyed receipt succeeds after a wait
of 27–49 ms. At the three earliest cuts it exceeds the 50 ms wait
and falls back. No packet arrives before demand. Moving the same worker
earlier also increases duplicate checking.
[Launch sweep](earlier-cuts.json.gz).

The only node-count shift starts in
`revision_inputs.goose:202` (`reusableModules`). The worker visits 42
entries beneath it while the ordered checker visits ten. The 32 extra
origins occur in the coordinator's intervening work, including
`Snapshot.canonical`. Another 94 such entries occur under
`partial_dependency.goose:115` (`prepareProjectMode`).

Allowing multiple validated return-root targets lets the worker apply
the `Snapshot.canonical` receipt and the receipt for function 441229 in
`project_check_owners.goose` in the same compile. A combined audit
reduces the body count to 1,154 and the projected expression-root surplus
from 1,904 rows to 48. The effect surplus stays at 762. The nodes,
types, and return-root counts still differ by
the same amounts. The next incremental step is to locate the unmatched
rows within their owning functions and fix their relocation.
[Combined audit](both-extra-audit.log.gz).

The [relocation audit](../relocation-origins/README.md) identifies the two
generated operators behind the allocation shift and reconciles the
forwarded effect and return-root rows at the later launch.

Both extra receipts apply in all nine rounds and in the six output
matrix rows. The packet moves 2.8 ms earlier at the paired median and
beats ordered finish in eight rounds. It still arrives a median 21.1 ms
after demand. The paired cold compile is 20.0 ms slower than indexed
lookup without the extra receipts and 59.7 ms slower than ordinary.
This additional reuse improves publication and the projected expression-root
count. It is an opt-in experiment with a cold wall regression.
[Matched timings](both-extra-timing.json.gz) · [Combined summary](both-extra-summary.json) ·
[IR, eight jobs](extra-ir-j8.json.gz) · [Wasm, eight jobs](extra-wasm-j8.json.gz).

The architectural experiment is to suspend a body on a missing keyed
dependency and run another ready body in private scratch. The
coordinator would commit durable state in its ordinary order and
resume dependents as needed. The sweep shows where this could recover
tens of milliseconds of worker waiting, and where an earlier launch
alone fails. An actual speedup still requires earlier publication and
a compatible packet. Eliminating the repeated ordered check cannot
recover all of the current cold gap by itself.

## Reproduce

Generate the identity C and runner from the
[dependency experiment](../dependency-closure/README.md#reproduce).
Apply [keyed.py](keyed.py), then [index.py](index.py). Build the
required variant with the same Clang invocation. Apply [run.py](run.py)
and [index-run.py](index-run.py) to the runner.

Use the same frozen inputs and fixture module. For the keyed comparison
use the keyed variant with the arguments below. For the indexed comparison
use the index variant and replace `--compare-keyed` with `--compare-index`.

```text
--launch 363316 --split --late-receipts --inherited 363250 --no-audit
--peer-function 96917 --peer-return-roots 96917 --replay-owner
--peer-function 446287 --keyed-original 449177 --peer-wait-us 50000
--compare-keyed --trace-charge --rounds 9
```

For the state audit, use `--keyed-index --project --audit-wait
--allow-rejected --without-baseline` in place of the comparison and
`--no-audit` flags, with one round. The output matrix instead uses
`--keyed-index --without-baseline --no-audit`, one round, and each
job setting with and without `--ir`. [summary.py](summary.py) reads
the uncompressed timing data.

For the combined receipts, apply [multiple.py](multiple.py) to the
index C and use its `--runner` flag on the index runner.
Add `--peer-function 1021794 --peer-return-roots 1021794 --peer-function
441229 --peer-return-roots 441229` to the state-audit flags.
Apply [multiple-run.py](multiple-run.py) to that runner and use
`--compare-extra-root 1021794 --compare-extra-root 441229` in place of
the two extra peer selections for their matched timing.
