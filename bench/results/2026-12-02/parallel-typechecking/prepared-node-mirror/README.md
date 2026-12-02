# Prepare the later workers' node mirror before launch

The four-worker experiment still needs a snapshot of the coordinator's
live nodes. Giving the later workers private node pages restores 94 MiB
of the coordinator's huge-page coverage. At the previous launch, the
coordinator spends 9.18 ms at the cold median building that snapshot.
[Node-window experiment](../dispatch-join-ahead/README.md).

The selected windows cover 18,407 four-KiB pages in the mapping check.
The write inventory touches at least 256 pages in 36 of the 37 candidate
windows. A 384-page threshold would drop six windows and save at most
about 12 MiB of copying, or around 1 ms at the observed copy rate,
while returning those windows to shared copy-on-write. This experiment
keeps the selected windows and moves destination allocation and faulting
out of the launch.

## Retain the prepared mapping

The earlier two-worker helper allocates table-relative extents in a
temporary memory file. In its touch mode it faults the pages and drops
the virtual mapping before launch. The coordinator remaps the file when
it needs the snapshot. The new path can retain the faulted mapping for
the node-only plan and can ask the kernel to back it with huge pages.

The helper only prepares empty file pages. The coordinator copies the
live node rows at the original call boundary. It validates the table's
length and each selected range before taking ownership of the mapping.
Unselected pieces are unmapped. The earlier fork skips the prepared
writable view, and the later three workers inherit the usual protected
views after the copy. A mapping that cannot be retained still uses the
ordinary remapping path.
[Generator](prepare.py) · [Benchmark runner](runner.py).

## Time the unchanged workload

Seven rotating rounds use the same Clang 23.1.5 `-O2` executable
on CPUs 0–7 of the Ryzen 7 7800X3D. Each fresh process compiles
frozen Blot2 and stdlib to direct Wasm64 `-O0 --jobs 8` with no
compiler cache. All 35 outputs and warning streams match and all
28 worker builds install all four packets.

| Mode | Early preparation median | Copy median | Launch stage median | Paired pure check change vs ordered |
| --- | ---: | ---: | ---: | ---: |
| Ordered | | | | |
| Copy at launch | | 6.98 ms | 8.39 ms | −4.52 ms |
| Touch file early and remap | 36.55 ms | 5.42 ms | 7.16 ms | −9.77 ms |
| Keep the touched mapping | 33.97 ms | 4.54 ms | 7.05 ms | −6.37 ms |
| Keep the mapping and request huge pages | 4.77 ms | 4.77 ms | 4.92 ms | −8.72 ms |

The huge-page arm saves 3.52 ms of staging at the paired median
against the copy-at-launch control, with a resampled interval of
3.38 to 4.26 ms saved. The coordinator waits a median 0.013 ms
for the preparation helper. Its paired pure-check saving against
ordered checking is 8.72 ms with an interval of 2.99 to 15.90 ms
saved. End-to-end wall time in this phase screen changes by
−3.92 ms against ordered checking, with an interval of −28.09
to +9.94 ms.
[Phase readings](prepared-view-phase.json) · [Phase trace](prepared-view-phase.log.gz).

An independent 25-round cold series compares the ordered checker,
ordinary snapshot staging, and the prepared huge-page mapping. All
75 builds match Wasm and warnings. Every worker build installs all
four results.

| Mode | Wall median | Paired wall change vs ordered | Paired wall change vs copy at launch |
| --- | ---: | ---: | ---: |
| Ordered | 1,507.25 ms | | |
| Copy at launch | 1,519.13 ms | +13.22 ms | |
| Keep the mapping and request huge pages | 1,511.35 ms | +5.37 ms | −12.13 ms |

The prepared mapping wins 18 of 25 comparisons against ordinary
staging. Its paired interval spans 2.40 to 24.72 ms saved. Staging
saves 3.44 ms with an interval of 3.28 to 3.87 ms saved and wins
all 25 pairs. Against ordered checking, the cold interval spans
−2.33 to +10.19 ms, with nine wins out of 25.
[Cold readings](prepared-view-cold.json) · [Cold trace](prepared-view-cold.log.gz).

Separate mapping probes observe 72 MiB of shared huge-page mappings
in the prepared file with huge pages requested and none in the
retained mapping without the request. Both probes reproduce the
Wasm and warnings.
[Huge mapping sample](prepared-view-map-huge-mapping.json) · [Retained mapping sample](prepared-view-map-retain-mapping.json).

The six output checks at 1, 4 and 8 jobs match checked IR, Wasm, and
warnings. The ordered shadow matches 1,607,143 node rows, 113,751
symbols, and all 3,327 specialization rows in order. It reproduces
the earlier scratch tag and index-tail differences, with every
populated entry in that index matching.
[Output and timing summary](summary.json) · [Ordered shadow](prepared-view-shadow.log.gz).

The first worker's separate launch still stages a sparse 41.6 MiB
mirror. Preparing that destination early could remove some of
its roughly 6 ms staging cost. Copying is still required, so the
whole 6 ms is a ceiling. The longer path is to launch from
immutable parsed rows and publish worker-local checked rows and
specialization keys in order. That eliminates the later node
snapshot and gives independent checking more room to overlap.
It changes checker allocation and the consumers of checked nodes.
The cold gain for that architecture is unmeasured.
[Ordered install follow-up](../ordered-alias-scans/README.md).

## Reproduce

Generate `planned.c` and `measure-recovery.py` from the
[node-window experiment](../dispatch-join-ahead/README.md#reproduce).
Set `probe` to this report and `tmp` to scratch.

```sh
python3 "$probe/prepare.py" "$tmp/planned.c" "$tmp/prepared-view.c"
python3 "$probe/runner.py" "$tmp/measure-recovery.py" "$tmp/measure-prepared-view.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/prepared-view.c" -lm -ldl -o "$tmp/goosew-dispatch-prepared-view"
```

The generated C digest begins with `948a70dc1e25` and the executable
digest with `dd3821fef71d`. Use the same frozen inputs, cohorts,
launcher and [node-only plan](../dispatch-join-ahead/dispatch-nodes.txt).
Select the prepared-view executable and runner.

- For the phase screen use the node-only comparison flags and add
  `--compare-node-image all --phase-stats --serial-spans
  --profile-parts --rounds 7`.
- For `prepared-view-cold`, keep the node-only comparison flags
  and use `--compare-node-image huge --rounds 25`.
- For the proof, run the node-only proof command at 1, 4 and 8 jobs
  with `--pair-image huge`. Keep that flag in the eight-job Wasm
  ordered shadow.
- For the two mapping samples, run `mapping.py COMPILER OUTPUT COMMAND ...`
  with the compiler's basename and the eight-job Wasm proof command.
  Supply `--pair-image retain` and `--pair-image huge` in the
  respective commands.
- Run `summary.py --proof-directory REPORTS PAIRED_HELPER REPORT ...` with the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
