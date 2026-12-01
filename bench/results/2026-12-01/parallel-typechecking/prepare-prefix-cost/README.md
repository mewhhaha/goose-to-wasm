# Attribute coordinator time before the Blot2 prepare checkpoint

Timing the coordinator without page-map telemetry still puts about
19 ms of extra kernel time before `prepare`. The two forks account
for roughly 2.5 ms of elapsed time. Guarding four more checker
tables reduces the minor faults, but pure checking remains about
19 ms slower than ordinary checking. The two workers install
`initOpen` and `prepare`. Checked IR, Wasm64 and four warnings
match at 1, 4 and 8 jobs.
[Phase measurements](summary.json) · [Expanded-plan proof](expanded-proof.json.gz)

## Split the interval at both ordered calls

The probe begins at launch cut 9854 in both arms. With ordinary
checking, it measures the first call directly at the same
`initOpen` boundary and continues to `prepare`. The parallel
arm records image preparation, the two fork calls, the first
install and the subsequent ordered work. The series rotates the
arms on the same Clang 23.1.5 `-O2` executable, frozen inputs
and direct Wasm64 `-O0 --jobs 8`, with no compiler cache and
the process pinned to CPUs 0–7 of a Ryzen 7 7800X3D.

| Nine matched phase runs | Ordinary wall | Five-table worker wall | Ordinary kernel | Five-table worker kernel |
| --- | ---: | ---: | ---: | ---: |
| Launch cut to first demand | 37.7 ms | 56.9 ms | 0.9 ms | 14.9 ms |
| Ordered `initOpen` or first install | 18.3 ms | 11.0 ms | 1.0 ms | 5.0 ms |
| Between `initOpen` and `prepare` | 39.0 ms | 45.6 ms | 1.1 ms | 5.1 ms |
| Ordered `prepare` or second install | 15.9 ms | 15.3 ms | 0.9 ms | 6.0 ms |

The entries are medians over each arm. The paired median to the
second demand is +18.5 ms wall, +19.2 ms kernel time, and
8,860 additional minor faults. Within the first interval the
coordinator spends 5.5 ms setting up the image, 2.5 ms across
the two fork calls, 0.9 ms dropping launch aliases and restoring fork flags,
and 42.4 ms checking the launch site's ordered callee. That
callee alone accounts for 3,412 of the 4,827 median minor faults
before the first demand. The kernel cost also persists after
the launch. Removing the second fork call would address a
small part of the measured gap.
[Raw split timings](phase-split.log.gz)

## Protect additional checker tables

The [original launch inventory](../prepare-launch/plan.json)
identified five further tables that the coordinator writes.
Adding each table separately isolates the staging failure to
the specialization-row heads. The other four can be staged
together. The expanded image protects the variable rows,
expression-root heads, reparse-body tokens and return-root heads
in addition to the prior five tables. Copied launch pages rise
from 9,987 to 11,852.
[Staging rejection](extra-59.log.gz) · [Expanded plan](expanded.txt)

The expanded plan saves 633 prefix minor faults at the arm
medians. Median launch setup rises from 5.55 ms to 6.63 ms.
In the nine paired phase runs pure checking takes 0.8 ms longer
than with the five-table plan. The cold change of −28.4 ms in
that run comes with a −31.2 ms lifetime change. In the 16-pair
plain repeat the expanded plan only improves by 4.2 ms over
the five-table plan, and its resampling interval spans −23.9
to +13.5 ms. The two plans remain 40.3 and 22.7 ms slower,
respectively, than ordinary checking at the paired medians.
[Phase comparison](phase-split.json.gz) · [Plain repeat](expanded-plain.json.gz)

In the expanded audit, both the root-list comparison and
the node and symbol comparisons pass. Specialization order
matches. The same three physical state differences remain
in the two empty index tails and one scratch flow tag.
[Ordered audit](expanded-audit.log.gz)

## Check the larger second body group

The same sharded copier and current compiler also pass the older
`initOpen` plus `complete` audit and output matrix. This configuration
displaces 2,043 ordered body checks in the previously measured trace.
Its plain 16-pair comparison is 14.4 ms slower than ordinary checking
at the paired median, with four wins. The interval spans +0.8 to
+24.5 ms. The two configurations use different second worker targets
and have their own guarded launch plans.
[Complete proof](complete-proof.json.gz) · [Plain series](complete-plain.json.gz) ·
[Summary](complete-summary.json) · [Ordered body counts](../early-ownership/README.md)

## Stage the specialization index as an input

The specialization-row heads are still live when the workers launch.
Their packet watch length is zero because the coordinator rebuilds
those heads at publication. The access inventory uses ordinary
packing to observe the workers' reads, so it records the actual
array length. The launch planner previously compared that inventory
to the zero watch length and discarded the whole plan.

The [staging change](rebuilt-index.py) uses the array length when
the index is rebuilt at publication. It leaves the packet's omission
and the ordered rebuild in place. The ten-table image stages
12,452 pages and passes the ordered audit and the 1-, 4- and
8-job output matrix.
[Full-image trace](rebuilt-smoke.log.gz) · [Ordered audit](rebuilt-audit.log.gz) ·
[Output matrix](rebuilt-proof.json.gz)

In seven profiled pairs, staging the specialization heads makes
pure checking 4.8 ms faster than the nine-table plan. It reduces
lifetime analysis by 17.8 ms and total wall time by 20.9 ms in the
same comparison. Against ordinary checking, the paired cold
change is +0.08 ms. The host load varies during this series.
[Matched runs](rebuilt-split.json.gz)

The 24-pair plain run puts the full image 23.8 ms slower than ordinary
checking, with five cold wins and a resampling interval from +8.9 to
+38.6 ms. The ordinary and worker medians are 1,607.2 and 1,632.9 ms.
[Plain run](rebuilt-plain.json.gz)

## Prepare a shared launch for the larger pipeline

The fresh `complete` access trace has the same launch geometry as
`prepare`. Merging the access sets and regenerating the guarded
image produces a plan with 14,541 copied pages. Both current
two-worker configurations install and match Wasm64 and warnings
with this common plan at eight jobs. The runs still install two
results each.
[Combined plan](union-plan.txt) · [Prepare run](union-prepare.json.gz) ·
[Complete run](union-complete.json.gz)

The incremental result is a launch planner that can stage indexes
the coordinator rebuilds. It cuts part of the profiled overhead.
The two-worker paths still spend most of the available
`prepare` body time at adoption. A few milliseconds remain
available from further launch tuning. The next larger experiment
should check and publish `complete` and `prepare` as separate
ordered results from one continuing worker, so preparation can
reuse the worker's completed state and the coordinator can skip
more of the roughly 39 ms of ordered work between demand points.
That needs a second publication boundary, allocation remapping
for the continuation, and a fresh audit at each install. The
combined launch plan removes one variable from that experiment.
[Continuing worker follow-up](../complete-prepare-continuation/README.md)

## Reproduce

Generate the sharded C and runner from the
[guarded launch experiment](../prepare-launch/README.md#reproduce).
The sharded C SHA-256 is
`265a85150a7ba2f5018e2ec220975b5ff313a5f5a15616e168917ac147b7cfb3`.
Apply `prefix-trace.py` and `prefix-run.py` to that C and runner.
Build with Clang 23.1.5 using
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Keep the frozen inputs and the prior `prepare` options.

- Select the original five-table plan with `--dual-hybrid-plan`
  and add `--alternate-launch-plan expanded.txt`.
  Use `--mirror-guards --mirror-pages --shard-mirror-copy
  --rounds 9 --no-proof --phase-stats --prefix-trace --serial-spans`
  for the split. For the plain comparison omit the last three
  options and use `--rounds 16 --plain-output`.
- For `complete`, use the original check wrapper without the
  `prepare`-specific options or `--prepare-install`. Use the old
  five-table plan and the same mirror and shard flags.
  Use `--rounds 0` for the audits and output matrix, then
  `--rounds 16 --no-proof --plain-output` for the cold series.
- For the rebuilt index experiment apply `rebuilt-index.py`
  to the traced C and rebuild. Compare `expanded.txt` against
  `full-plan.txt` with seven profiled rounds. Run the full plan
  alone for the ordered audit, the output matrix, and the 24-pair
  plain series.
- For the combined launch, record `complete` with `--only install
  --worker-access --write-inventory` and inherited pages. Merge
  this trace and the `prepare` access trace with `merge-access.py`.
  Run the original dual-snapshot plan generator with
  `--dirty-minimum 512`. Use the resulting hybrid plan with
  both existing two-worker configurations.
- Run `analyze.py RUNS OUTPUT phase-split expanded-plain
  rebuilt-split rebuilt-plain` to reproduce `summary.json`.
  For the complete series pass `complete-plain --second-target 1037136`.
