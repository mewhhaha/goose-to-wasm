# Reuse the ordered prefix for one whole Blot2 lower packet

Launching after `caseExpression` returns removes the 29 extra
specializations seen at the earlier `effectHeaders` cut. That worker can
check `lower` as one unit and the coordinator can install the result at
its original call. A successful install bypasses **589 ordinary body
entries**, including the four bodies in the earlier batch. This remains
a frozen-input prototype with relocation data from paired captures.
[Earlier four-packet batch](../lower-body-batch/README.md).

## Find the producer boundary

The specialization ledger logs the first checker entry after
registration. It uses declaration identity and structurally keyed bindings
to match records across the worker's independent allocation history. In
the early cut, all 29 extra records match distinct entries registered by
the coordinator before the actual `lower` call. Twenty-eight other worker
records could not be structurally keyed by this probe. After the case cut,
the 161 records with keys are in the same order in both checkers. Only six of the
29 matched entries were registered before the worker first needed them.
Registration precedes body completion, so this is an upper bound on the
immediate hits for a ready-only receipt cache at that cut.
[Attribution](attribution.json) · [Ledger source](ledger.c).

The first four extra registrations are the `contains` / `probe` and
`insert` / `grow` pairs. In the early trace, the coordinator registers
them about 26 ms after the worker reaches the equivalent requests. The
middle cut at `lambdaExpression` has 15 extra registrations, including
these four. The next cut, after `caseExpression`, inherits all 29.
This keeps the worker on the ordinary specialization rules and avoids
a synchronous request for each missing entry.

| Worker launch cut | Added specializations in `lower` | Worker finish relative to ordered demand |
| --- | ---: | ---: |
| `effectHeaders` | 218 | 28.92 ms early |
| `lambdaExpression` | 204 | 19.46 ms early |
| `caseExpression` | 189 | 5.74 ms early |
| `blockExpression` | 189 | 3.26 ms early |
| `inferAliasWork` | 189 | 1.14 ms late |
| `collectModuleHeaders` | 189 | 6.78 ms late |

The ordered call adds 189 specializations in all these traces. The
single-run times include trace instrumentation and precede serialization.
The early cut has enough lead to try a more expensive relocation, which
is useful for separating the cost of adoption from the cost of working
through dependencies.
[Cut sweep](cuts.json) · [First early trace](effects.log.gz) · [Case trace](case.log.gz).

## Keep the transfer at one ordered boundary

The whole case packet uses 9.19 MB of live worker data and writes
14.66 MB to the coordinator. Five append-only tables are mostly default
rows. A default and sparse exception list reduces the plan from
35.74 MB to 32.04 MB. The plan reconstructs exactly the same bytes,
including the untouched rows of each canonical table. The packed plan
has the same checker output shape as the raw plan.
[Layout](layout-case.json) · [Sparse tail data](compact-case.json).

The coordinator can check the preimages before it waits for the packet.
The parallel apply path checks that the output ranges and tables are
disjoint, reserves all grown rows in order, and applies the immutable
packet in disjoint byte ranges. It joins those lanes before publishing
the checker scalars. Overlapping ranges, aliased tables, and one-job
builds use the serial installer. Missing packets or mismatched
preimages take the ordinary body check.
[Plan encoder](compact.py) · [Ordered publisher](publish.c).

## Verification and phase timing

The case-cut packet installs for checked IR and direct Wasm64 at one,
four, and eight jobs. The proof compares each output with an ordinary
build, including its warnings and raw specialization, binding, and
lookup tables. One four-job IR attempt hit the wait deadline under
host contention and produced the ordinary output. Retrying once the
competing builds finished installed the packet and matched the reference.
Changing a sparse override to point beyond its table also triggers
ordinary checking and preserves the output and specialization tables.
[Output matrix](proof.json) · [Malformed override](reject.json).

Seven phase rounds at the earlier `effectHeaders` cut compare the
publisher variants in one compiler. All 28 packet trials install
and reproduce exact Wasm and warnings.

| Packet path | Median ordered install | Paired pure check change vs ordinary |
| --- | ---: | ---: |
| Raw plan, serial apply | 5.66 ms | +18.83 ms |
| Sparse defaults, serial apply | 4.37 ms | +11.30 ms |
| Raw plan, parallel apply and early preflight | 3.26 ms | +17.81 ms |
| Sparse defaults, parallel apply and early preflight | 2.63 ms | +3.66 ms |

The full pure-check interval for the last arm is −0.36 to +12.69 ms.
Launching the worker and leaving the ordinary body in place adds
18.81 ms of pure checking at the paired median. The best install
reduces the coordinator's `lower` window from 14.46 ms in the observer
to 2.63 ms at the arm medians. Across the paired phase series, ordinary
builds have a median 56,062 minor faults and 139.62 ms of system CPU.
That rises to 88,762 and 173.29 ms with the fastest installer.
Those are process-tree totals, including the private worker.
[Early phase data](phase-effects.json).

Five separately instrumented rounds at the case cut install every
packet with a bounded wait. The optimized install has a 2.36 ms
median and changes pure checking by −0.64 ms at the paired median.
Other builds ran on the host. The interval spans −114.23 to +19.50 ms.
[Case phase data](phase-case.json).

## Cold builds

A separate series rotates four arms for 17 rounds. Both worker arms
install the whole result in every round. All 68 builds match Wasm
and warnings. The case arm allows up to 6 ms of waiting. The early
arm only installs an already published result.

| Arm | Cold wall median | Paired change vs ordinary | Resampled interval |
| --- | ---: | ---: | ---: |
| Ordinary | 1,659.60 ms | | |
| Observer without worker | 1,679.39 ms | +6.08 ms | −49.64 to +46.22 ms |
| Case cut, optimized | 1,722.15 ms | +21.30 ms | −90.94 to +84.53 ms |
| Earlier cut, optimized | 1,693.52 ms | +8.81 ms | −39.64 to +56.89 ms |

Host load varied during these runs, and the intervals span zero. The early
arm's ordered install takes 3.03 ms at the cold median. Its wall
time wins eight of 17 comparisons. The case arm wins seven.
Whole-body publication recovers most of the pure-check regression
of the raw packet. The worker-only phase measurements show that
launching and running a private checker still costs more than a
small install improvement could recover by itself.
[Cold data](cold.json) · [Paired analysis](summary.json).

## The following compile body

Reusing the same worker for `compile` after `lower` exposes another
909 ordered body entries. In one trace from the case cut, the worker
adds exactly the same 47 specialization keys in the same order and
finishes 24.50 ms after demand. Installing `lower` would advance that
demand. At the early cut `compile` finishes 1.67 ms before demand in
one trace, with five extra body checks and specializations. These
observer traces include neither publication nor installation cost.
[Retained worker trace](retained.json).

Launching `compile` directly after the case cut gets its result 2.82 ms
ahead of ordinary demand in one trace. It adds 49 specializations and
959 body entries. The two extra specializations are `info` and
`sharedInner`, which the ordered checker first registers from
`arrayElement` and `isShared` inside `lower`. At the earlier cut the
private checker has 11.13 ms of lead and adds 13 extra specializations.
All 13 have unique structural matches in the coordinator before demand.
The [previous standalone worker](../../../2026-12-01/parallel-typechecking/compile-predecessor/README.md)
also moved 909 `compile` entries and had an 11.35 ms guarded join with
no repeatable cold gain.
[Standalone cuts](independent.json) · [Specialization matches](compile-attribution.json) ·
[Case trace](compile-case.log.gz).

The case-cut packet installs with exact Wasm, warnings, and ordered
specialization tables. In seven rotating phase rounds the optimized
publisher installs every packet. The raw arm installs six. At the arm
medians the optimized join takes 18.36 ms versus 25.71 ms for the raw
plan, including any wait. The coordinator waits a median 12.98 ms
for the optimized worker's publication at demand. Pure checking improves
3.38 ms at the paired median against ordinary checking, with an interval
of −8.97 to +14.53 ms. The observer that leaves ordinary checking in place
adds 14.19 ms of pure checking.
[State proof](direct-compile-raw-install.json) · [Phase runs](direct-compile-phase.json) ·
[Phase analysis](direct-compile-summary.json).

The earlier `effectHeaders` launch installs with the same Wasm, warnings,
and ordered specialization tables. In 17 plain rounds both optimized
launches install every time and all 51 builds match Wasm and warnings.
The early arm only installs an already published result. Its ordered
install takes 5.55 ms at the median, compared with 19.45 ms at the later
cut including the wait. The paired cold changes against ordinary are
+22.13 ms for the earlier cut and +70.31 ms for the case cut. Their
resampled intervals are −116.99 to +156.43 ms and −139.54 to +334.14 ms.
The host was busy and these results establish no repeatable cold gain.
[Early state proof](direct-effects-proof.json) · [Cold runs](direct-compile-cold.json) ·
[Cold analysis](direct-compile-cold-summary.json).

A short experiment can shrink how much of the checker image stays live
after launch and use the same earlier `compile` boundary. The earlier
[idle snapshot control](../../../2026-12-01/parallel-typechecking/compile-predecessor/README.md#isolate-the-launch-penalty)
measured 17.78 ms of prefix cost even with guarded input pages and no
worker checking. That is a reference for the scale of this opportunity.
Moving the current join to an earlier cut already removed most of its
wait, leaving roughly 5.55 ms of ordered work to optimize locally.
[Guarded snapshot follow-up](../compile-snapshot/README.md).

A larger design would share immutable inputs and let workers keep local
results and consume typed dependencies. This changes checker storage
and ordered allocation. The [body schedule replay](../body-schedule/README.md)
estimates 97 ms of opportunity after a 20 µs charge per publication. It
assumes the checker can validate dependencies and replay canonical
allocations at commit points. The existing packet joins show those costs
matter.

## Reproduce

Use the preceding [lower-body probe](../lower-body-batch/README.md#reproduce)
to build its `final.c` with recording and ordered installation. Run these
generators with `study` set to this directory and `tmp` to scratch.

```sh
python3 "$study/build.py" "$tmp/final.c" "$tmp/ledger.c"
python3 "$study/apply.py" "$tmp/ledger.c" "$tmp/fast.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/fast.c" -lm -ldl -o "$tmp/goosew-fast"
```

Compile `ledger.c` with the same flags for the producer sweep. Use
`retain.py` on `ledger.c` for the two-body observer and set
`GOOSE_LOWER_CONTINUE_COMPILE=1` to run both bodies on the same worker.
Generate with `retain.py --standalone` and use the `:compile` suffix
on a launch cut to screen a worker that checks `compile` directly.
Pass `--root 660668` to `analyze.py` to
attribute the extra specializations for that body.
[Tool and input hashes](versions.json).

Run the [previous probe driver](../lower-body-batch/probe.py) with the
compiler, frozen entry, frozen stdlib, and
[reference](../body-schedule/verification.json). Use direct Wasm64
`-O0`, CPUs 0–7, and no compiler cache. Use
`GOOSE_LOWER_PROVENANCE=1`, `--trace`, and the cut names or IDs in
`cuts.json` for the diagnostic sweep. Keep that environment variable
clear for timing. The provenance analyzer consumes the trace and the
ordinary compiler's function names from `--wasm-stats`.

For whole-packet capture set `GOOSE_LOWER_CAPTURE_ROOT=1` and
`GOOSE_LOWER_CAPTURE` to the desired filename prefix. Use cut
`261589` for the case plan and `effects` for the early plan.
Pass the paired capture prefix with suffix `.546908` to the
[packed plan generator](../member-ordered-install/plan.py), with
[the capture reader](../../../2026-12-01/parallel-typechecking/reverse-writes/write-metrics.py)
as its first argument. Name the result `transfer.546908`.
Use `compact.py` to make the sparse version
in a second directory. Both installs and captures need matching
job counts and output mode. Pass `--plan` and `--compact-plan` with
those directories, plus `--install-at` with the selected cut.
[Eight-job Wasm64 captures](captures-8-wasm.tar.gz).

`install:parallel` uses worker pack lanes and the ordinary serial
apply. `install:sparse` uses the sparse blocks. `install:lanes`
uses parallel apply and early preflight on the raw plan.
`install:fast` combines the changes. `install:fast-wait` also
allows the bounded wait selected by `--wait-us`. For output and
order proof use `ordinary install:fast-wait --state --require 1`.
The 17-round cold comparison uses
`ordinary observe install:fast-wait install:alternate`,
`--install-at 261589 --wait-us 6000`, and `--alternate effects`
followed by the early cut's compact plan directory.

To capture the direct `compile` packet, use the standalone observer
with `GOOSE_LOWER_CONTINUE_COMPILE=1` and the same capture variables.
Generate the plans from `.660668` and name them `transfer.660668`.
Compile the standalone source after running `apply.py` on it. Run
`ordinary 261589:compile install:wait install:fast-wait --stats`
with `--install-at 261589 --install-worker compile --wait-us 25000`,
the raw and compact plan directories, and seven rounds.
For the cold comparison also capture `effects:compile`, generate a
separate compact plan, and run `ordinary install:alternate install:fast-wait`
for 17 rounds with `--alternate effects` and that plan directory.
