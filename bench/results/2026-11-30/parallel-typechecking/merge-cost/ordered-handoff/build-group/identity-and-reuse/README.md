# Check the next Blot2 handoff

The coordinator previously installed the worker's `complete` result
with identical IR, Wasm64, and warnings. Adding `build` still does
not pass. An independent `build` packet can now be projected but
leaves 528 extra checked nodes. A worker that streams both calls
matches all 40 tables at the second join relative to the installed
first state. The first state contains 272 extra nodes, and final IR
and Wasm64 differ from ordinary at all tested worker counts.

All probes use the same frozen Blot2 and stdlib as the
[existing experiment](../../../../README.md#reproduction-and-correctness).
They emit direct Wasm64 at `-O0` with no compiler cache. The three
dependency comparisons and the two-checkpoint runs use CPUs 0–7.
Individual failure probes are for locating the first divergence.
They include deliberate audit stops and worker rejections.

## Independent worker

The earlier launch puts a 32.7 MB packet on the join. A completed
coordinator result for `solveObligationsPublic` removes the worker's
recursion diagnostic. The first merge conflict is an original
function declaration. Its type and scope already map to the ordered
IDs. Matching its symbol requires the same declaration, owner, and
relocated metadata. [Original conflict](replay.log.gz) ·
[Function symbol match](alias-wrapper.log.gz).

A launch within `run` before `initOpen` avoids the recursion
diagnostic and cuts the packet to 13.7 MB. Matching the generic
receiver through its original declaration and concrete type arguments
clears the next symbol conflict, a specialization of `pooled_map::get`.
A second pass over unique specialization keys adds zero aliases in
both tested windows. The call-side node matcher then finds five
equivalent auxiliary nodes. [Later launch](late-open-empty.log.gz) ·
[Generic receiver](key-late.log.gz) · [Unique keys](pair-late.log.gz) ·
[Call-side nodes](aux-late.log.gz).

Coalescing byte-identical relocated metadata rows removes 210
duplicate keys. The remaining duplicate points to independently
created capture lists. Matching the capture nodes removes that key
collision too. The full audit then reports 1,620,749 projected nodes
where the ordered reference has 1,620,221. The established
`complete` control still matches 37 tables and 173,153 ordered
root lists by content. [Duplicate metadata](extra-audit.log.gz) ·
[Capture match and length audit](capture-audit.log.gz) ·
[Completion control](key-complete.log.gz).

## Duplicate checking

The worker adds 1,015 body entries. The actual ordered `build` call
adds 411, taking about 24 ms in the [training trace](profile.log.gz).
The earlier work that the coordinator finishes between launch and
demand can supply some of the worker's needed results. The trace
selects disjoint intervals with the same stable declaration. It
estimates up to 7.0 ms with already available results, or 12.3 ms
when waiting for some longer calls. The selection trace is separate
from the following runs.

| Worker mode | Body entries | Accepted summaries | Worker check | Packet after demand |
|---|---:|---:|---:|---:|
| Control | 1,015 | 0 | 99.7 ms | 33.7 ms |
| Use ready results | 942 | 14 | 95.2 ms | 24.8 ms |
| Wait for selected results | 858 | 11 | 108.5 ms | 39.1 ms |

These are medians of three rotating rounds per arm. The coordinator
uses ordinary checking at demand in every run, and all nine runs
emit the expected Wasm and warnings. The ready arm avoids about
73 body entries. Waiting avoids more body entries and adds latency.
Even the ready arm arrives after the approximate duration of the
whole ordered call, before any merge work.
[Plans and raw samples](replay-overlap/).

## Two calls in one worker

The worker checks `run` and publishes `complete` and `build`
from the same traversal. The second projection matches the 1,620,493
checked nodes and 40 checker tables reached by ordinary `build`
after installing the first packet. Auditing the first packet before
installation shows that it has 1,547,023 nodes where ordinary
`complete` produces 1,546,751. The install matrix confirms that
this changes IR and Wasm64 at one, four, and eight jobs. Warnings
still agree. The candidate runs were 133.4 ms slower cold at the
paired median of four diagnostic rounds and are rejected on
correctness. [Audits, matrix, and diagnostic timings](stream-10311-matrix.json.gz) ·
[Merge trace](stream-10311-matrix.log.gz).

At earlier launches the first packet arrives closer to demand,
and the worker again reaches the recursive solver in the wrong
order before the second checkpoint. Ready exchange supplies the
two effects from the ordered wrapper and clears that rejection.
It then exposes a conflicting call auxiliary node at launch 9721
and extra checked nodes at launch 9854. Launch 10092 has a call
auxiliary conflict at the first join. [Earlier launch](stream-10092.log.gz) ·
[Solver rejection](stream-9721.log.gz) · [Ready exchange at 9721](stream-ready-9721.log.gz) ·
[Ready exchange at 9854](stream-ready-9854.log.gz).

## Continue after the verified direct packet

The worker can also check `build` after sealing the existing exact
`complete` packet. This diagnostic keeps the published packet private
from subsequent writes and leaves `build` on the ordered path. All four
first-packet audits and installs emit the expected Wasm and warnings.
The worker's direct `build` call adds 637 body entries, takes a median
118.7 ms and reports one recursive diagnostic. Reusing the ordered
wrapper removes that diagnostic in a separate probe. That probe
still does 637 body entries, takes 165.6 ms, and the coordinator fails
after the first-state audit. [Direct continuation](direct-audit.log.gz) ·
[Dependency reuse failure](direct-reuse.log.gz).

A later snapshot inside `run` gets closer to the ordered body count.
The worker adds 420 entries in 37.7 ms, with zero new diagnostics,
against 411 entries in about 24 ms on the ordered path. The earlier
`complete` packet is late in this version and fails its first handoff
audit. [Later snapshot](direct-late.log.gz).

The smaller change is to forward the missing dependency inputs to
the direct worker rather than recopying the compiler state. The
ready-replay series puts the measured gain from the current summary
format at about 4.5 ms of worker checking. A larger change is to
resume the actual caller at an ordered boundary with canonical
specialization and effect results available before the next body
starts. That should reduce the repeated body work and the state
relocation cost. The two-packet experiment shows that a later exact
join can preserve a divergence inherited from an earlier join.

## Reproduce

Start with the compiler and runner from the
[initial build-group probe](../README.md#reproduce). Apply these
source transformations in order, giving each the previous C source
and a fresh output path.

1. `reuse-solver.py`, `function-alias.py`, `late-launch.py`.
2. `instance-keys.py`, `aux-and-shadow.py`, `extra-alias.py`,
   `capture-alias.py`.
3. `stream-peer.py` for the ready exchange at earlier stream launches.

Build the chosen stage with
`clang-23 -D_GNU_SOURCE -std=gnu11 -O2 SOURCE -o COMPILER -lm -ldl -pthread`.
Transform the runner with `run.py`, `window-run.py`, `key-run.py`,
`shadow-run.py`, `extra-run.py`, `stream-run.py`, and optionally
`stream-peer-run.py`.

For the direct `build` audit use `--launch 1038202 --protocol-root
1034809 --ordered-prelude none --function-alias --structural-keys
--aux-alias --extra-alias --stream-call 1038519 --stream-callee
1034809 --freeze --wide-isolation --split-apply --packet-prepare
--only audit-second`. Omit `--extra-alias` in stages before the
metadata trial. Train the replay plan on the shadow-stage binary
using `--shadow-group --profile-checks` without `--extra-alias`.
Run `overlap.py TRACE PLAN` once for ready results and again
with `--waiting`. Use `run-overlap.py` with these plans for the
rotating measurement. Run all three steps on CPUs 0–7.

For the consecutive checkpoints use `--launch 10311 --protocol-root
1038700 --predecessor 1038347:1037136 --first-expected 1037136
--stream-call 1038519 --stream-callee 1034809 --freeze --split-apply
--rounds 4`. For a single audit replace `--rounds 4` with
`--only audit-second`. For earlier exchange pass the matching launch
and add `--stream-peer --exchange ready:1162775`.

For the direct continuation apply `continue-direct.py` and
`continue-run.py` to the final C and runner. Use `--launch 9721
--protocol-root 1038700 --ordered-prelude 362578,1021135,1020802
--root-audit --split-apply --worker-copy --wide-isolation
--packet-prepare --copied --direct-next 1034809 --only audit-second`.
Use `--only install` for the first-packet install probes. The late
snapshot uses `--launch 1038202 --protocol-root 1037136
--ordered-prelude none`. Run with core dumps disabled when reproducing
the deliberate audit stops.
