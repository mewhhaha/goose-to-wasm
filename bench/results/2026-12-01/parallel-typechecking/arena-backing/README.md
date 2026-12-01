# Back checker arenas before worker launch

The two Blot2 workers can borrow the launch state directly from
the compiler's existing allocations. The coordinator removes the
copy of 8,452 pages at cut 9854 while still installing both
worker results in ordered demand. The workers replace 2,043
serial checking frames.

## Prepare the five allocations as they grow

A native region inventory maps five checker tables to their
generated allocation slots at both tested launch points.

| Table | Region slot |
|---|---:|
| Program nodes | 52 |
| Program types | 53 |
| Program symbols | 54 |
| Effect-list heads | 101 |
| Nonnegative expression facts | 90 |

The opt-in generated compiler maps the hot windows of these
regions to a temporary memory file when their native slots first
need storage. Before either worker forks, it switches those
windows to private mappings at the same virtual addresses and
seals the original backing against further writes. The
coordinator and workers can then write independently.

All bytes in these windows are available to the workers,
including pages omitted from the earlier sparse image. Each
worker retains a read-only view for change tracking. The
immutable backing lets workers compare or skip those pages
without saving preimages in software. Other mappings still use
the previous tracker. [Allocation trace](slots-9854.log.gz) ·
[Alternate-cut allocation trace](slots-548343.log.gz).

If a launch window is outside the already backed ranges, the
compiler uses the previous guarded copy. Removing the nodes
from the startup backing plan exercises that path. Both joins
still agree with the ordered checker. [Copied fallback](fallback.log.gz).

## Verify both ordered joins

The test supplies the original root input and all four root
scopes. Shadow checks at both cuts compare 39 tables at
`initOpen` and 37 at `complete`, including specialization order
and ordered root bindings. A separate second-join audit runs
after the first packet has been installed. The full matrix
installs both packets and reproduces checked IR, direct Wasm64,
and four ordered warnings with driver job settings of one,
four, and eight. The page-flag validator also compares the bytes
of each skipped original page.
[9854 proof](final-9854.json.gz) · [9854 audit](final-9854.log.gz) ·
[548343 proof](proof-548343.json.gz) · [548343 audit](proof-548343.log.gz).

The first 548343 timing attempt exposed two trace lines
interleaving between processes. The rebuilt compiler writes
the bounded timing line in a single pipe write. Later
comparisons use this build and reproduce the same audited
state. [Trace change](trace.py).

## Cold Blot2 results

All comparisons use the [frozen inputs and host configuration](../launch-mirror/README.md#measure-cold-compilation),
direct Wasm64 `-O0 --jobs 8`, and no compiler cache.
Arms within a series rotate through the same executable.
Cold and pure-checking changes are medians of within-round
differences from ordinary checking. Pure checking excludes
lifetime analysis.

At 9854 the prepared file covers 11 ranges totaling 98.3 MB.
It takes 0.24 ms to switch to private mappings and about
0.20 ms to set up the launch including the read-only aliases.
The previous guarded launch setup takes 6.75 ms and copies
34.6 MB at the same cut. The medians for the first and second
packets move from 0.14 and 6.11 ms late to 8.37 and 1.17 ms early.
The coordinator sees 4,114 more minor faults from launch through
the second demand, and the second join falls from 21.2 to 15.1 ms.
[Launch summary](launch-summary.json).

| Phase timing series | Worker layout | Paired cold difference | Paired pure checking difference | Cold wins |
|---|---|---:|---:|---:|
| 9854, 9 pairs | Copied guard image | +9.1 ms | +2.3 ms | 4/9 |
| 9854, 9 pairs | Existing allocations | −16.4 ms | −5.2 ms | 5/9 |
| 548343, 9 pairs | Copied guard image | +21.4 ms | +9.2 ms | 4/9 |
| 548343, 9 pairs | Existing allocations | +119.5 ms | +16.5 ms | 1/9 |

At 9854 the backed path improves pure checking in eight of nine
pairs. Its 95% bootstrap interval for the paired cold median
spans −38.1 to +52.7 ms. Backend time increases by 8.0 ms at the
paired median and rises in all nine pairs. The earlier-cut series
shows a 66.0 ms increase in lifetime analysis at the paired
median versus ordinary checking.
[9854 phases](phase-9854.json.gz) ·
[548343 phases](phase-548343-final.json.gz).

The corrected build's 24-pair plain CLI repeat at 9854 gives
ordinary and worker medians of 1,764.9 and 1,878.4 ms. Its
paired median is 107.2 ms slower and it wins two pairs. The
95% bootstrap interval runs from +52.3 to +142.2 ms. Local
CPU pressure was higher during this repeat.
[Plain repeat](plain-9854.json.gz).

## Restore the allocation layout after checking

A separate experiment copies 60 MiB of the durable backed
windows to anonymous pages, with the original addresses retained.
The copy takes 5.1 ms at the median. Under the higher load of this
series, the code-generation penalty versus ordinary drops from
17.8 ms to 6.0 ms at the paired medians. End to end, the extra
copy changes cold time by −2.1 ms relative to the backed path,
with a wide interval, and still takes 52.4 ms longer than
ordinary checking. The exact output matrix passes.
[Remapping timings](rehome-phase.json.gz) · [Remapping audit](rehome-proof.json.gz).

Two backed regions hold checker scratch. After the checker
returns, the runtime restores their allocation cursors. The
scratch retirement option checks each cursor before replacing
its freed ranges with anonymous pages. It releases four ranges
covering 25–26 MiB on this input. The scratch-only and combined variants pass
the exact proof.

| Seven-round layout series | Paired cold difference | Paired pure checking difference | Cold wins |
|---|---:|---:|---:|
| Backed windows | +48.0 ms | +3.5 ms | 2/7 |
| Remap durable windows | −5.5 ms | +0.9 ms | 4/7 |
| Retire checker scratch | +80.8 ms | +3.9 ms | 1/7 |
| Both changes | +43.0 ms | +10.4 ms | 1/7 |

The scratch-only path changes cold time by +1.9 ms at the paired
median against backed windows. Remapping durable windows helps
some rounds and leaves a wide cold interval. The results here
use the same executable across all five arms.
[Layout timings](retire-phase.json.gz) · [Combined proof](retire-proof.json.gz).

The durable remap's 24-pair plain CLI repeat is 56.4 ms slower
at the paired median, with five cold wins and a 95% bootstrap
interval of +23.7 to +67.6 ms. The ordinary and worker medians
are 1,617.3 and 1,658.6 ms. Other host workloads raise the median
CPU pressure during both arms.
[Remap repeat](rehome-plain.json.gz).

The experiments leave a repeatable cold speedup unproven.
The immediate opportunity is the remaining ordered adoption
work. The 9854 phase trace spends about 13.6 and
15.1 ms in the two joins. Publishing ready rows and their
allocation claims earlier can remove part of that budget.
It requires separating the relocation-independent packet work
from the parts that depend on the coordinator's current IDs.

A larger path is to give each checker a local allocator for
body state and append rows, plus read-only access to stable
declarations. The coordinator can assign specialization IDs
in ordinary demand order and resume suspended callers with
those IDs. This would avoid changing memory for the whole
typed-program layout and allow work beyond the two current
groups. It requires changing which checker operations allocate
shared rows and defining a deterministic handoff for effects
and dependencies. The measured 29 ms of adoption is a bound
for eliminating the existing handoff at these two joins.

With the experiment disabled, all 10,061 usual equivalence
comparisons match the previous compiler.
[Ordinary equivalence](ordinary-equivalence.json).

The [body index publication follow-up](../body-index-publish/README.md)
keeps the ordinary coordinator mappings and ships populated
index entries from the workers.

## Reproduce

Generate the [guarded worker compiler and runner](../launch-mirror/README.md#reproduce).
The input C SHA-256 is
`c7ed6c00d4428fa5d31bea70d1ffa42059689df3f2dcb652b983323c1e194b6d`.
Apply `arena.py` and `trace.py` to the C, and `run.py` to the
guarded runner. The first 9854 phase series uses the C before
`trace.py`. Use the same Clang invocation.

Use [the inherited check script](../launch-mirror/check.sh) and the
previous root-transfer arguments it supplies. Pass `--mirror-guards
--mirror-pages`, `--launch 9854`, and the pinned
`--dual-hybrid-plan PLAN_DIR/hybrid.txt`. Substitute the corresponding
plan for 548343.

- Use `--arena --validate-mirror-pages --rounds 0 --plain-output`
  for the audit and output matrix.
- Use `--compare-arena --rounds 9 --no-proof` for the phase comparison.
- Use `--arena --rounds 24 --plain-output --no-proof` for the
  plain repeat.
- For the copied fallback, remove all `W` lines from the `T 4`
  section of a separate plan. Supply it with `--arena
  --arena-plan FILE --expect-arena-copy --only trial --plain-output`.
- To regenerate the slot trace, apply `slots.py` to the guarded C
  and `slots-run.py` to the guarded runner. Use
  `--only install --mirror-guards --mirror-pages --plain-output`.
- To run the anonymous-layout trial, apply `rehome.py` after
  `trace.py` and `rehome-run.py` after `run.py`. Use
  `--arena --compare-rehome --data-pages --rounds 9 --no-proof`.

To reproduce scratch retirement, apply `retire.py` and `retire-run.py`
after the corresponding remapping steps. Run with
`--arena --compare-retire --compare-rehome --rounds 7 --no-proof`.
For the combined proof, use `--arena --retire --rehome
--validate-mirror-pages --rounds 0 --plain-output`.
