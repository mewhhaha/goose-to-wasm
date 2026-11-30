# Share one launch image between the two Blot2 checkpoints

The two-worker path now matches the ordinary checker at both
`initOpen` and `complete` when launched at call 9854. The audits
compare 39 tables at the first join and 37 at the second, including
checked nodes, specialization order, and canonical root and effect
lists. The same launch works with the ordinary fork mappings, a shared
sparse launch image, and a shared image that replaces only windows
written by the coordinator. [Ordinary mappings](ledger-9854-trial.log.gz) ·
[Sparse image](exact-shared-9854.log.gz) ·
[Window image](exact-hybrid-9854.log.gz).

## What the two workers can share

The coordinator copies the union of the two workers' required
pages once. Each worker inherits the image with a private write
view. The coordinator retains its own writable tables. A guard
rejects any worker that touches an omitted page, including a missing
neighbor in a four-page write tracking granule. Removing a known
input granule rejects the workers and reproduces the ordered Wasm
and diagnostics. [Rejected image](exact-reject-9854.log.gz).

| Launch call | First worker pages | Second worker pages | Pages read by both | Union | Coordinator writes within union |
|---|---:|---:|---:|---:|---:|
| 9721 | 7,990 | 8,027 | 2,735 | 13,282 | 3,478 |
| 9854 | 7,802 | 8,025 | 2,667 | 13,160 | 3,031 |

These are 4 KiB pages in the selected checker tables. Accesses are
measured in separate instrumented executions. The final sparse
image copies the 13,160 pages at call 9854. The window image copies
10,897 pages and keeps the original private mappings in windows
the coordinator leaves untouched. [Launch 9721](plan-9721.json) ·
[Launch 9854](plan-9854.json).

## Validate both joins

The expansion budget is cumulative. At the second join the
coordinator needs the charge sequence from its first publication as
well as the second worker's charges. The installer records cloned node
IDs for constant-loop expansions, maps them to ordered IDs and charges
each clone once. It checks the configured budget before installing any
rows. At call 9674 this accounts for 509 overlapping charges and
restores the ordered expansion total of 12,618 at the second join.
[Second-join audit](ledger-9674-audit-second.log.gz).

An audit of both joins is stricter than installing the first packet
and auditing only the second. At call 9721 the first packet has 131
more effect rows and 515 differing effect-list rows. The final bytes
still agree when both packets are installed, so those bytes alone
would miss the difference. The 9854 launch agrees at both joins
when the first worker replays its caller. Calling `initOpen` directly
at 9854 leaves one differing variable row in its flow scratch stamp.
The benchmarked 9854 path retains the caller replay.
[Earlier join](ledger-9721-trial.log.gz) ·
[Direct-call trial](fixed-direct-9854-trial.log.gz).

## Cold Blot2 comparison

Nine rotating rounds use the same local Clang 23 `-O2` executable
on CPUs 0–7. The compiler emits direct Wasm64 at `-O0 --jobs 8`
without a compiler cache or a Wasm host. Both worker groups are
installed in every candidate run. All 58 rows pass, including the
checked IR, Wasm, and diagnostic comparisons at one, four, and
eight jobs. Wall and checking deltas are medians of the within-round
differences. Checking excludes lifetime analysis.

| Mode at call 9854 | Cold wall median | Paired cold change | Paired checking change | Cold wins |
|---|---:|---:|---:|---:|
| Ordinary | 1,784.1 ms | — | — | — |
| Two workers with ordinary mappings | 1,792.9 ms | +9.8 ms | +3.9 ms | 4/9 |
| Shared sparse image | 1,755.4 ms | +21.9 ms | +16.4 ms | 4/9 |
| Shared window image | 1,759.9 ms | −10.4 ms | +13.7 ms | 5/9 |

The window image drops coordinator minor faults from 16,901 to
5,992 between launch and the second join. Precopying takes 6.2 ms.
The first packet goes from 2.2 ms late to 15.8 ms late, and the
second from 0.8 ms early to 8.3 ms late. Measuring from launch
through both joins shows the cost of making both workers wait for
the image before they can check. [Matched 9854 runs](paired-exact-9854.json.gz) ·
[Phase trace](paired-exact-9854.log.gz).

The plain CLI repeat compares the window image with the same
ordinary checker for 24 pairs. It omits phase statistics from both
arms. All 48 results match the ordinary Wasm and diagnostics. The
window image is 3.7 ms slower at the paired median and wins 10 of
24 pairs. A 95% bootstrap interval for that median spans −18.6 to
+55.0 ms. [Plain CLI repeat](repeat-exact-9854.json.gz).

At call 9721 the shared sparse image reduces coordinator faults from
18,989 to 7,497. Its paired cold change is −5.5 ms, while checking
takes 7.0 ms longer. The first-join trial in that series fails its
effect-table comparison, so the timings serve as diagnostics for
the earlier launch. [Matched 9721 runs](paired.json.gz).

## Find the effect boundary inside the ordered prefix

The ordered call trace places 546928 and 547433 inside the
predecessor entered at 9721. Their trials reproduce the same
effect-table difference. A launch deeper in that predecessor, at
548343, matches all 76 table comparisons. So do 548388 and
660701. These trials narrow the point where both workers have
enough of the ordinary effect context.
[Ordered call trace](ordered-calls.log.gz) ·
[546928](intermediate-546928.log.gz) ·
[547433](intermediate-547433.log.gz) ·
[548343](intermediate-548343.log.gz) ·
[548388](intermediate-548388.log.gz) ·
[660701](intermediate-660701.log.gz).

The plain CLI comparison at 548343 shows that both packets are
ready at demand. They arrive 8.5 ms and 7.7 ms early at the median.
Cold wall time still rises by 61.5 ms at the paired median over
18 rounds, with five cold wins. All 44 rows pass, including the
two-join audit and the 1/4/8-job output matrix.
[Earlier cold comparison](intermediate-paired-548343.json.gz) ·
[Earlier packet trace](intermediate-paired-548343.log.gz).

## What remains on the critical path

Ordinary checking takes 42.3 ms at the second demand in the
9854 series. The fork variant cuts that join to 15.5 ms but raises
the median elapsed time to demand from 64.4 to 93.6 ms. These
per-phase medians put the cost of isolation and publication on
the same scale as the serial work removed. Advancing the launch
gets the packets ready early and still leaves that cost.

A bounded next experiment is to publish only the worker's completed
body state while retaining the ordered caller's scratch tables.
Using the audited first packet at 9854 gives a 25 ms median
first-join budget to reduce. The actual savings depend on how much
remapping and copying can be removed while keeping ordered effects.
This keeps the two current groups and requires an audit at both joins.

A larger redesign would give body checking private writable storage
and make specialization IDs and cross-body effect summaries explicit
inputs. The ordered coordinator could then publish those summaries
without copying or reconciling whole checker tables. It needs changes
to the checker storage and dependency model, including recursive groups.
The ordinary measurements put pure checking at roughly 281 ms of
1,784 ms cold wall time. A hypothetical halving of that phase is
about 140 ms, or 8% cold, before coordination costs.

## Reproduce

Start with the C source through `window-gate.py` and the runner
through `window-gate-run.py` from the
[first-write experiment](../worker-snapshot/README.md#reproduce).
Apply `snapshot.py`, `ledger.py`, `direct.py`, and `exact-pages.py`
to successive C sources. Apply `run.py`, `ledger-run.py`, and
`direct-run.py` to successive runners. Build with
`clang-23 -D_GNU_SOURCE -std=gnu11 -O2 SOURCE -o COMPILER -lm -ldl -pthread`.
Use the inherited five positional paths and these options.

```sh
--dual --freeze --split-apply --root-input 9276:1020802:1020760 \
  --root-scope 4817:362578,9276:1021135,9276:1020712,9276:1020802 \
  --root-audit --granule 4 --expansion-ledger --launch 9854
```

Generate the plans with `python3 plan.py access-9854.log.gz SOURCE PLAN_DIR`.
The archived [earlier](access-9721.log.gz) and [later](access-9854.log.gz)
access traces use `--worker-access --write-inventory --only install`
under `thp-exec off`. For the matched comparison run on CPUs 0–7
with `--dual-snapshot-plan PLAN_DIR/shared.txt`,
`--dual-hybrid-plan PLAN_DIR/hybrid.txt`,
`--compare-dual-snapshots --serial-spans --rounds 9`.
For separate table audits use `--only trial` with the chosen plan.
For the guard rejection use `--only install --expect-sparse-reject`
and pass `PLAN_DIR/missing.txt` as the sparse plan.
For the plain CLI repeat, apply `plain-run.py` from the first-write
experiment to the final runner. Use `--dual-hybrid-plan PLAN_DIR/hybrid.txt
--rounds 24 --no-proof --plain-output`. To find ordered launch
calls, run the generated compiler directly with `GOOSE_DELTA_CALLS=trace`
and the workload flags from the timing record.
For the earlier plain CLI comparison, use `--launch 548343 --rounds 18
--plain-output` with ordinary mappings and keep the default proofs.
