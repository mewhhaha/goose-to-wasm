# Let the worker detach shared checker windows

The previous [mapping experiment](../earlier-launch-and-pages/README.md)
keeps the node table dense by copying worker-read pages from
coordinator-written 2 MiB windows before fork. The copies take
4.7–6.0 ms on the coordinator's path. This follow-up moves their
construction into the worker and tests keeping each parent mapping
read-only until the worker has detached its corresponding view.

The frozen Blot2 inputs and the compiler are pinned in the run
records. Timed runs emit direct Wasm64 at `-O0 --jobs 8` without
a compiler cache. Both comparisons rotate modes on CPUs 0–7 of
the Ryzen 7 7800X3D host. Audits compare checked nodes,
specialization order and 37 durable tables. Installations compare
IR, Wasm and diagnostics at one, four and eight jobs.

## Copy inside the worker

The coordinator leaves populated windows in the fork snapshot.
The child copies the pages it will read from its own view and
installs each replacement as soon as the copy completes.
Unpopulated windows are kept out of the fork. The worker's
guards still reject access to a page missing from the plan.

In a seven-round comparison, this reduces coordinator preparation
from 4.65 ms to 0.42 ms. The worker takes 6.22 ms to copy its
windows, including the independent mapping replacements. Its
packet arrives 13.7 ms before demand at the median. Coordinator
minor faults from launch to demand rise from 6,952 to 9,226.
The mapping probe retains 70 MiB of node huge pages.
[Worker state audit](audit.log.gz) · [Mapping](mapping.log.gz) ·
[Initial comparison](worker-paired.json.gz).

## Wait only at the first write to a shared window

A mapping stays read-only in the coordinator while the child holds
the original view. The first write waits for a per-window notification
that the child has copied its original bytes and detached the mapping.
A shared futex communicates that notification. On deadline, ordinary
copy-on-write still provides the child's snapshot. The coordinator
restores its original signal handler and mappings before installation.

The eight-millisecond deadline experiment holds 64 populated
windows read-only. In the mapping probe no window wait expires, the
coordinator spends 3.73 ms waiting, and the node table retains
90 MiB of huge pages. The zero-wait control experiences 19 expirations
in its mapping probe and retains 82 MiB. Both produce the expected
output. A separate probe deliberately removes a read page
from the worker plan. The coordinator rejects that worker and
reproduces the ordinary Wasm and diagnostics.
[Bounded wait](gate-mapping-8.log.gz) · [Zero wait](gate-mapping-0.log.gz) ·
[Missing page](gate-reject.log.gz).

| Mode | Prefix | Join | Paired pure checking change | Paired cold change | Cold wins |
|---|---:|---:|---:|---:|---:|
| Ordinary | 79.2 ms | 40.9 ms | | | |
| Copy before fork | 96.8 ms | 12.7 ms | −6.8 ms | +0.9 ms | 4/9 |
| Copy in worker | 98.2 ms | 12.7 ms | −1.7 ms | +0.9 ms | 4/9 |
| Copy in worker with first-write waits | 99.2 ms | 12.4 ms | −9.3 ms | −29.8 ms | 6/9 |

Prefix and join are measured medians. Wall and pure checking
changes are medians of the within-round differences. The
eight-millisecond mode spends 3.48 ms in the wait handler at the
median and delivers its packet 16.1 ms before demand. All 58 rows
pass including the 1/4/8-job output matrix and ordered state audit.
[Comparison](gate-paired.json.gz) · [Raw trace](gate-paired.log.gz).

## Repeat with the ordinary CLI output path

| Series | Paired cold change | Cold wins | CPU pressure median |
|---|---:|---:|---:|
| Four-arm comparison | −29.8 ms | 6/9 | 0.4% |
| Two-arm repeat | −12.5 ms | 18/30 | 0.5% |
| No phase statistics output | −1.9 ms | 25/48 | 1.5% |

Both repeats use the same executable and uninstrumented ordinary
control. All 156 timed runs in the repeats emit the expected Wasm
and diagnostics. The 30-round repeat reduces pure checking by
0.9 ms at the paired median. The 48-round repeat omits the
`--wasm-stats` output from both arms. Resampling paired cold
differences gives a 95% interval of −17.0 to +22.3 ms for that
repeat. The cold gain stays within measurement variation.
[Thirty-round repeat](gate-repeat.json.gz) · [Plain CLI repeat](gate-plain.json.gz).

The expansion limit and mapping rejections both resume the ordered
checker. At limit 12,617 the earlier worker completes before the
coordinator finds that its packet would exceed the ordered budget.
The two arms emit identical diagnostics and exit with status 1.
The earlier two-checkpoint mode also still passes its mixed
install-and-audit against the same executable. On the ordinary path,
the compiler matches the previous executable in all 10,061 output
and diagnostic comparisons.
[Expansion limit](gate-budget.log.gz) · [Two checkpoints](two-checkpoints.log.gz) ·
[Ordinary-path equivalence](equivalence-summary.json) · [Frozen input hashes](inputs.json).

## Prioritize windows with a waiting writer

A variant publishes a copy request when the coordinator first
blocks on a window. The next available worker checks the outstanding
requests before taking an ordinary copy. Each window can be claimed
once. This keeps both stages busy when an actual write gets ahead
of the original copy order.

Nine rotating rounds moved five windows ahead of the fixed order
at the median. Median coordinator time in the handler fell from
4.03 to 3.72 ms. The worker's copy time rose from 6.77 to 7.92 ms,
and pure checking increased by 15.1 ms at the paired median against
the fixed copy order. The cold result was 55.4 ms slower at the
paired median in a series with fluctuating host pressure. All
42 checks match. This scheduler saves little waiting and leaves
the larger cost ahead of publication.
[Priority audit](priority-audit.log.gz) · [Scheduling comparison](priority-paired.json.gz).

The smaller opportunity is to shorten the roughly 3.5 ms of measured
waits. The next larger opportunity is to overlap more ordered checking.
The existing two-checkpoint experiment can displace 2,043 ordered body
entries. Its previous joins and fork setup absorbed the gain. The
current executable still passes that audit, which provides a correctness
baseline for sharing the read-only input across both groups.
[Two-checkpoint experiment](../../../independent-checkpoints/README.md).

## Reproduce

Start with the compiler and runner through `hybrid-pages.py` and
`hybrid-run.py` from the [mapping experiment](../earlier-launch-and-pages/README.md#reproduce).
Apply `worker-windows.py` and then `window-gate.py` to successive
C sources. Apply `worker-windows-run.py` and `window-gate-run.py` to
the runner. Rebuild the C with
`clang-23 -D_GNU_SOURCE -std=gnu11 -O2 SOURCE -o COMPILER -lm -ldl -pthread`.
Use the same five positional arguments and the common options
from the mapping experiment. Add `--inherit-plan OUTPUT --hybrid-inherit
--dispose-packet` using the replacement plan from that experiment.

- Add `--compare-hybrid-worker --compare-window-gate 8 --serial-spans
  --rounds 9` for the four-arm comparison.
- Use `--window-gate-ms 8 --rounds 30 --no-proof` for the two-arm repeat.
- Apply `plain-run.py` to expose `--plain-output`. Use that with
  `--window-gate-ms 8 --rounds 48 --no-proof` for the plain CLI repeat.
- Use `--window-gate-ms 0 --data-pages --only install` for the mapping
  check with a zero wait budget. The eight-millisecond mapping
  probe uses the same flags with `--window-gate-ms 8`.
- Regenerate the four-page plan with `replica-plan.py --omit-touched-page`
  and apply `hybrid-plan.py` to it for the missing-page rejection.
  Use `--window-gate-ms 8 --expect-sparse-reject --only install`.
  Use `--window-gate-ms 8 --expansion-limit 12617 --rounds 1
  --no-proof` with the regular plan for the expansion-limit witness.
- Apply `priority-windows.py` after `window-gate.py` and
  `priority-run.py` after `plain-run.py` for the priority experiment.
  Use `--window-gate-ms 8 --compare-priority --serial-spans --rounds 9`.

Run the timing series on CPUs 0–7. The ordinary-path comparison
uses `tests/output_equivalence.py` with the prior hybrid
executable as baseline and the bounded-wait executable as
candidate. The file records the exact executable hashes.
