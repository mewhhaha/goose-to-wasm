# Reduce the coordinator's cost at the Blot2 join

The completing worker can check its three prerequisites itself in
the order seen by the earlier worker. The coordinator checks
`initOpen` in the usual order and consumes the background
`complete` check, replacing **1,313 ordered body entries**.
The second join retains the same specialization order and effect
tables and verifies all 173,153 ordered root lists by content.
Checked IR, Wasm64, and diagnostics match at one, four, and
eight jobs. Each variant is a generated C experiment on the
frozen Blot2 workload.

## Find the cost of the first join

The [independent worker comparison](../independent-checkpoints/README.md)
removed about 60 ms from the deadline of the second packet. In a
five-round diagnostic, the first join still spends a median **8.7 ms**
in the specialization index, beside 6.5 ms in node mapping and
application. For the second join these take **0.3 ms** and **6.3 ms**
respectively. The first index rebuild clears the per-declaration
lists when the unrelated specialization hash grows.

The prefix variant retains 1,301,828 existing per-declaration
slots, including empty slots indexed by node ID. It links only
new specializations to their owners. It rebuilds the hash when its
capacity changes and falls back to rebuilding the per-declaration
lists if an installed row changes owner. Audits verify the first
and second states and specialization ordering.
[Subphase trace](profile-runs.log.gz) · [Prefix comparison](spec-paired.json.gz).

## Let the coordinator check the first call

The shorter prelude worker finishes after it supplies the four
roots for the second check. It skips dirty-page tracking and
never sends a first result packet. The coordinator keeps its
own normal first-call allocation history. The second join matches
that history directly. All three previously accepted launches
pass the order and root-list comparison.
[Mixed state audit](prelude-audit-second-663100.log.gz).

Twelve matched rounds compare these variants with the original
two-worker build and the ordinary compiler. This series runs with
higher competing load than the earlier comparison. Medians of
the paired samples remain positive relative to the ordinary
reference.

| Mode | Median cold wall | Paired cold change | Paired pure checking change |
|---|---:|---:|---:|
| Ordinary | 1,931.5 ms | — | — |
| Original two joins | 2,001.7 ms | +67.1 ms | +17.3 ms |
| Keep the first specialization-owner prefix | 1,973.0 ms | +54.1 ms | +19.3 ms |
| Stop the prerequisite worker early | 1,976.4 ms | +23.4 ms | +22.2 ms |

Within those rounds the prefix reduces pure checking by **1.9 ms**
at the paired median against the original two joins. The second
packet moves from 6.1 ms early to 1.3 ms late because the
coordinator reaches it earlier. The shorter prerequisite worker
reduces pure checking by **4.5 ms** against the two joins at the
paired median. Both modes pass output checks at all three job
settings. [All 71 comparisons and checks](spec-paired.json.gz).

## Compute the prerequisites in the completing worker

The worker checks `Project.deinit`, `Snapshot.deinit`, and
`revision_inputs::init` before `complete`. On the 663100 launch
these three checks together take about **1.9 ms** in the audit.
They establish the same root versions and avoid a second fork,
the cross-worker root transfer, and temporary root masks. The
first call stays ordered in the coordinator. Checked nodes,
specializations, effects, and ordered roots match at the three
prior validated launches. The early 9721 launch also passes and
leaves more time for the worker. Much earlier 9603 and 10092
launches encounter conflicting writes to an existing node.
[Original launch audit](ordered-audit-663100.log.gz) ·
[Early launch audit](ordered-scan-9721.log.gz) ·
[Rejected launch](ordered-scan-10092.log.gz).

## Apply independent parts of the packet in parallel

After resolving ownership, the coordinator reserves the destination
arrays. One helper applies the node changes and six indexed
tables while the coordinator applies the ordinary data rows.
The helper writes raw rows in its own destination arrays using
immutable ID maps. The coordinator joins the helper before reading
the resulting nodes, effects, or indexes and before releasing the
packet. The path uses the direct writer at one job.

At launch 9721, the helper reduces the median demand-to-return span
from **23.0 ms to 17.5 ms** in twelve rotating rounds. Pure
checking is still **15.3 ms slower** than the ordinary compiler
at the paired median. The paired cold wall result is 20.1 ms
faster in this series, with median wall 1,831.8 ms versus
1,827.3 ms and 7 wins in 12 runs. Lifetime variation accounts
for that paired wall result. All 51 rows match the expected
output or state comparison.
[Paired results](apply-paired.json.gz) · [Subphase audit](apply-audit-663100.log.gz).

## Prepare the coordinator's writable pages while it checks

The fork leaves compiler tables shared until the coordinator
writes to them. The diagnostic clears the coordinator's
soft-dirty marks after the fork and records the written pages
of tracked runtime regions at demand. This is a separate
instrumented compile. With transparent huge pages disabled
only for the inventory, the page footprint is recorded at
4 KiB granularity. The timed arms retain the system huge-page
policy. The page plan joins small adjacent ranges and omits
tables with fewer than 64 observed written pages.

A helper uses Linux `MADV_POPULATE_WRITE` on those ranges
while the coordinator continues checking. This asks the
kernel to fault writable copies without changing the table
contents. It uses whole pages of independent inherited
regions. The helper is joined before packet placement.
The earlier coarse inventory included 34,222 pages. Its
two smoke runs took 64–117 ms in the helper. The finer plan
at launch 9721 prepares 10,656 pages in 20.7 ms at the median,
with a 3 µs join and no rejected ranges.
[4 KiB inventory](prefault-inventory-smallpages.log.gz) ·
[Page plan](prefault-smallpages.txt) · [Paired page results](prefault-paired.json.gz).

| Series and variant | Paired cold change | Paired pure checking change | Coordinator system time through demand |
|---|---:|---:|---:|
| 9721, one helper | +60.5 ms | +14.7 ms | 28.9 ms |
| 9721, one helper with writable pages | +51.9 ms | +3.0 ms | 15.4 ms |
| 9854, one helper | +78.2 ms | +8.5 ms | 25.9 ms |
| 9854, one helper with writable pages | +102.3 ms | +6.3 ms | 12.5 ms |

Each change is relative to that series' ordinary arm. The
9721 prefault path reduces coordinator minor faults before
demand from 15,851 to 6,660. The later 9854 launch needs a
smaller plan of 8,513 pages. Both series preserve checked
IR, Wasm64, ordered diagnostics and the state audit. The
reduction in system time has yet to yield a cold speedup.
[9854 comparison](prefault-paired-9854.json.gz).

## Split the packet between two helpers

The second helper lets the node writer run independently from
the indexed tables and the root and effect value rows. The
coordinator prepares the destination arrays before handing
them to the helpers, which touch disjoint mutable tables. At
launch 9721 with writable-page preparation, the median join
drops from **17.4 ms to 15.7 ms**. Pure checking drops by
**1.9 ms** at the paired median against one helper.

The two-helper path remains **5.5 ms slower in pure checking**
and **34.5 ms slower cold** at the paired medians against
ordinary. It wins no cold pair in this series. The new state
audit passes at both 9721 and 9854, and the 9721 series
matches the output and diagnostics at every job setting.
[Paired split results](split-paired.json.gz) · [State audit](split-audit-9721.log.gz).

## Restore the compiler's large-page mappings

A separate `smaps` probe at the same ordered call finds **92 MiB**
of the node array backed by huge pages after ordinary checking,
and **28 MiB** after parallel checking with the same logical
rows. The type and symbol arrays lose huge-page mappings too.
Preparing the writable pages first leaves this difference intact.
This changes the memory layout used by subsequent lifetime analysis.
[Mapping and output probe](huge-corrected.log.gz).

Calling `MADV_COLLAPSE` on complete 2 MiB windows of the node, type,
and symbol regions restores the ordinary mapping sizes. The code
leaves the first 2 MiB per region outside the operation, matching
the runtime's small-page policy there. The synchronous experiment
takes **9.9 ms** to collapse the windows at the median. In twelve
matched rounds it reduces the paired cold regression from 48.0 ms
to 28.0 ms while adding 11.0 ms to pure checking versus ordinary.
The audits and output matrix pass.
[Synchronous results](huge-paired.json.gz).

The asynchronous variant waits for the completing process to exit
via its pidfd and then collapses inherited complete windows. The
coordinator continues ordinary checking and joins the mapping
helper before collapsing only the new complete windows. The
diagnostic restores the same 92 MiB node mapping, with 12.5 ms
in the background and 0.8 ms on the newly appended tail.
[Asynchronous mapping probe](huge-async-smoke.log.gz).

In the 15-round same-binary comparison, asynchronous collapse beats
synchronous collapse by **30.1 ms cold** at the paired median, with
11 wins. Both methods remain slower than ordinary checking. A
separate 15-round two-arm repeat confirms the remaining gap.

| Series and variant | Ordinary median cold wall | Variant median cold wall | Paired cold change | Paired pure checking change | Cold wins |
|---|---:|---:|---:|---:|---:|
| Three arms, synchronous | 1,654.0 ms | 1,746.8 ms | +60.0 ms | +20.8 ms | 3/15 |
| Three arms, asynchronous | 1,654.0 ms | 1,708.9 ms | +25.1 ms | +16.5 ms | 5/15 |
| Two arms, asynchronous | 1,719.4 ms | 1,758.0 ms | +12.5 ms | +10.2 ms | 4/15 |

All 60 rows in the first comparison pass, including the 37-table
ordered audit and checks of IR, Wasm64 and ordered warnings at one,
four, and eight jobs. The repeat verifies the emitted output and
warnings in every timed pair. Cold wall excludes engine startup and
execution. [Three-arm results](huge-async-paired.json.gz) ·
[State and timing trace](huge-async-paired.log.gz) ·
[Independent repeat](huge-async-repeat.json.gz).

The [private frontend experiment](private-frontend/README.md) avoids
forking the live checker, restores the normal memory layout, and cuts
pure checking by roughly 12–13 ms. Repeating the frontend in the worker
adds 16 ms to coordinator parsing at eight jobs and eight physical cores.
Worker scheduling changes leave the cold result open.

[Worker-side page copies](worker-pages/README.md) keep the single parse
and let the completing worker prepare its own hot arrays in 5.4 ms.
The packet reaches the coordinator about 15 ms early. Coordinator
page faults and join work still leave the cold result open.

The [packet preparation and mapping isolation experiment](ordered-handoff/README.md)
measures the cost of making a read-ready result and protecting the
coordinator's mappings. Isolating seven frequently written tables cuts
prefix faults and preserves 90 MiB of node huge pages. The matched
series still leaves a pure-checking regression and varying cold results.

## Reproduce

Generate the C through [the independent checkpoints](../independent-checkpoints/README.md#reproduce),
including the root-input and audit steps. For each stage write
a fresh output in scratch space. Apply [profile.py](profile.py),
[prelude.py](prelude.py), and [spec-prefix.py](spec-prefix.py) for
the specialization experiment. Add [ordered-prelude.py](ordered-prelude.py)
for the one-worker version, then [parallel-apply.py](parallel-apply.py),
[prefault.py](prefault.py), and [split-apply.py](split-apply.py) for
the successive packet experiments. The large-page experiment adds
[huge-audit.py](huge-audit.py), [huge-restore.py](huge-restore.py),
and [huge-async.py](huge-async.py). Build each timed C variant with
Clang 23.1.5 using `-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.

Apply [run.py](run.py) to the generated
[independent checkpoint runner](../independent-checkpoints/README.md#reproduce).
The same five positional arguments identify the compiler, frozen
entry, standard library, measurement utilities and new JSON path.
Pin CPUs 0–7. All timed compiles use direct Wasm64 at
`-O0 --jobs 8` with the compiler cache absent. Verification
compares frozen Blot2 outputs and the ordered checker state.
The experiments use named IDs from that frozen input.

For the owner-prefix and early-exit comparison pass these options.

```sh
--rounds 12 --freeze --dual --compare-prelude --compare-spec-prefix \
  --root-input 9276:1020802:1020760 \
  --root-scope 4817:362578,9276:1021135,9276:1020712,9276:1020802 --root-audit
```

For the one-worker path use this common set, plus one experiment option.

```sh
--freeze --ordered-prelude 362578,1021135,1020802 --root-audit --launch 9721
```

- With `--compare-parallel-apply`, compare serial and helper placement.
- With `--parallel-apply --compare-prefault --prefault-plan prefault-smallpages.txt`,
  compare placement with and without writable-page preparation.
- With `--parallel-apply --compare-split-apply --prefault-plan prefault-smallpages.txt`,
  compare one helper and two helpers on the same page plan.
- With `--split-apply --prefault-plan prefault-smallpages.txt --compare-collapse`,
  compare synchronous large-page restoration with the two-helper reference.
- With `--split-apply --prefault-plan prefault-smallpages.txt --collapse-pages --compare-async-collapse`,
  compare synchronous and asynchronous restoration. Use `--rounds 15`.
- For the two-arm repeat, use `--split-apply --prefault-plan prefault-smallpages.txt --async-collapse --rounds 15 --no-proof`.

For the page inventory, compile and run
[the existing THP wrapper](../live-node-installation/thp-exec.c)
with its `off` mode and the prefault compiler. Pass
`--only audit-second --write-inventory` and the common one-worker
options. [page-plan.py](page-plan.py) turns the resulting
trace into the ordered range file. The timed arms call the
compiler directly. For the later launch pass `--launch 9854`
and its corresponding plan file. For a mapping diagnostic
use the huge-page build and add `--data-pages`. The timing
comparison leaves that diagnostic off.
