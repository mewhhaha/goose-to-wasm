# Move Blot2 list writes out of software page backups

The first worker in the [three-checkpoint schedule](../combined-compile/README.md)
can keep the `first`, `last`, and `next` node links in its private field
view. The worker still checks the same `compile` closure and produces
an ordinary compact node packet. The coordinator assigns canonical IDs
and installs all three checkpoints in order.

The larger reduction in page backups comes from including the worker's
own write locations in the original mirror plan. The four-page mirror
arm saves a median of 67 pages in software, down from 3,287 with the
original mirror, at the same frozen inputs and worker count. Cold wall time still
shows no repeatable speedup.

## Isolate the list links

The [first-write trace](../dense-checked-fields/fault-summary.json)
observed 804 node backup faults while the four checked fields were
already private. Of those, 468 began at `first`, `last`, or `next`.
Their count was an upper bound on the number of faults that moving
links could remove. Another syntax write can still back up the same
granule.

The first implementation redirected only the functions that had already
been cloned for checking attributes. It reached an omitted type page
and fell back to serial `compile`. The generator now includes four
link-only functions in the worker graph. One is `append_child`, which
both reads and writes the private links. The owner seal also resolves
its argument and formal links from the private view. The complete graph
contains 453 functions and 1,480 direct field accesses.
[Rejected partial graph](links-partial-graph.log.gz) ·
[Clone selection](lift-build.py) · [Link storage and publication](links.py) ·
[First exact install](links-full-smoke.log.gz).

## Include the worker's write windows

The original plan chooses its protected mirror windows from coordinator
writes. This arm adds all 804 first-worker node pages observed in the
fault trace to that write set and keeps every read range exactly as
before. The extra windows are still guarded by the original read
ranges. Their contents come from the current launch and the checker
can reject an omitted page before adoption.
[Plan generator](expand-mirror.py) · [Expanded plan](worker-mirror.txt).

The phase screen rotates seven arms over nine rounds. Each build uses
Clang 23.1.5 `-O2`, the frozen Blot2 and stdlib inputs, and CPUs 0–7
of a Ryzen 7 7800X3D. At eight jobs, the compiler emits direct Wasm64
at `-O0` with no compiler cache or Wasm runtime. All 63 outputs and
warnings match and every parallel trial installs all three results.
The old checked-field arm runs the preceding guarded executable. The
remaining arms use the new executable.

| First-worker layout | Software backup pages | Staged pages | Launch to protection | Check | Pack | Pure checker |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary checker | | | | | | 264.65 ms |
| Original mirror | 3,287 | 7,454 | 7.61 ms | 65.19 ms | 12.32 ms | 263.62 ms |
| Private checked fields | 3,283 | 7,426 | 7.55 ms | 80.23 ms | 12.77 ms | 266.73 ms |
| Private checked fields and links | 3,119 | 7,426 | 7.83 ms | 80.43 ms | 13.18 ms | 263.78 ms |
| Expanded mirror | 67 | 10,658 | 9.06 ms | 60.92 ms | 12.87 ms | 267.79 ms |
| Expanded mirror, one-page backup granules | 32 | 10,658 | 9.06 ms | 61.88 ms | 12.85 ms | 264.95 ms |
| Private checked fields and links with expanded mirror | 67 | 11,746 | 8.94 ms | 77.84 ms | 13.76 ms | 266.44 ms |

Private links increase the number of inherited rows updated entirely in
private storage from 140,800 to 162,224. Software backups fall by 164
pages at the arm medians and the check interval stays near 80 ms. The
expanded mirror removes nearly all backups with the existing node
layout. Combining it with private fields and links still incurs the
longer check interval. The paired pure-check intervals against ordinary
checking straddle zero for all six worker configurations.
[Phase readings](link-phase.json) · [Paired phase summary](link-phase-summary.json).

## Compare complete cold builds

A separate 25-round comparison rotates the ordinary checker, original
mirror, and both expanded mirror granules under the same workload
without phase logging. All 100 outputs and diagnostics match.
All 75 worker runs actually install all three packets.

| Arm | Wall median | Paired change vs ordinary | 95% resampled interval | Wins of 25 |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,501.91 ms | | | |
| Original mirror | 1,516.02 ms | +13.07 ms | −3.98 to +36.03 ms | 10 |
| Expanded mirror | 1,519.76 ms | +15.71 ms | −1.12 to +26.61 ms | 8 |
| Expanded mirror, one-page backup granules | 1,519.66 ms | +7.36 ms | −4.03 to +25.90 ms | 9 |

The four-page expanded mirror cut first-worker checking by 3.33 ms
at the paired median, with a −5.16 to −1.37 ms interval against the
original mirror. Staging grew by 1.48 ms with a +1.33 to +1.75 ms
interval. The first packet arrived 3.38 ms earlier relative to demand
and the original packet was already 39.09 ms early at its arm median.
The interval from the later pair's launch through `complete` fell by
1.53 ms with a −2.41 to −0.30 ms interval. The paired full-build
change against the original mirror was +1.92 ms with an interval of
−9.51 to +9.88 ms.
[Cold readings](mirror-cold.json) · [Paired cold summary](mirror-cold-summary.json).

## Verify output and fallback

Each of the four variants installed all three results and reproduced
checked IR, Wasm, and warning bytes at 1, 4, and 8 jobs. Each variant
also passed an ordered audit at all three joins, with 40, 39, and 37
tables compared and zero differences. A plan with a missing node page
rejected the first worker, installed both later results, and reproduced
the serial Wasm and warnings. With the workers disabled, the linked
compiler matched all 10,061 corpus output and diagnostic comparisons
against the preceding combined compiler.
[Proof summary](proof.json) · [Fallback trace](mirror-fallback.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Size the next change

The expanded mirror is a small change to the launch plan. It is
mainly useful where backup faults leave a result waiting at its ordered
call. The first worker already had ample lead time here, and adding
write windows moves some cost into staging. Changing its backup
granule again has little headroom on this schedule.

The larger opportunity remains at the allocation boundary. The first
worker still makes a private image from global live arrays and publishes
roughly 190,000 inherited edits. Allocating syntax and checked rows by
body would allow a worker to share unchanged input and publish only its
local rows. A real-body port would require changes to the node layout,
checker continuations, and how the coordinator publishes ordered
specializations. It has more potential than further tuning the first
worker's backups. About 264 ms of pure checking remains in the
eight-job profile, and the gain would depend on how much of that work
runs off the coordinator with a cheaper handoff. The link-only helper
failure gives a test for finding references that escape the body layout.
The [node publication follow-up](../ordered-node-spans/README.md)
measures how often these checked rows need ID translation and how much
application time overlaps other join work.

## Reproduce

Generate `predict.c`, `goosew-guarded`, `measure.py`, and the guarded
fault trace using the
[dense checked-field experiment](../dense-checked-fields/README.md#reproduce).
Set `previous` to that report, `probe` to this report, and `tmp` to
scratch storage. Use the reference compiler's unchanged frozen inputs
and launch flags.

```sh
cp "$previous/attributes.c" "$previous/materialize.c" "$tmp/"
python3 "$probe/lift-build.py" "$previous/build.py" "$tmp/build-links.py"
python3 "$tmp/build-links.py" "$tmp/predict.c" "$tmp/dense-links.c"
python3 "$previous/fuse.py" "$tmp/dense-links.c" "$tmp/fused-links.c"
python3 "$previous/guarded.py" "$tmp/fused-links.c" "$tmp/guarded-links.c"
python3 "$probe/links.py" "$tmp/guarded-links.c" "$tmp/links-full.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/links-full.c" -lm -ldl -o "$tmp/goosew-links-full"
python3 "$probe/runner.py" "$tmp/measure.py" "$tmp/measure-links.py"
python3 "$probe/expand-mirror.py" "$tmp/mirror-union.txt" \
    "$previous/fault-sites.log.gz" "$tmp/worker-mirror.txt"
```

The linked source and executable digests begin with `217c639b4e8d`
and `dbd842288ec4`. The expanded plan begins with `2ee916c340b2`.
Use the earlier frozen workload flags and `GOOSE_EARLY_PAYLOAD_PREDICT=1`.

- Use `--compare-links --reference-compiler "$tmp/goosew-guarded"
  --worker-mirror "$probe/worker-mirror.txt" --rounds 9 --no-proof
  --profile-parts --serial-spans --prefix-trace` for the phase comparison.
- Use `--compare-mirror-granules --worker-mirror "$probe/worker-mirror.txt"
  --rounds 25 --no-proof --plain-output` for the cold series.
- Use `--dense-layout guarded` to enable private links, and set
  `GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN` after sourcing the mirror
  environment to select an alternate plan. Use `--single-granule` to
  select one-page backup granules for the first worker.
- Use `--rounds 0 --plain-output` for the output and installed checks.
  Set `GOOSE_FIRST_NATIVE_STATE=trial` with `--only trial --plain-output`
  to audit all three joins.
- For fallback use [the missing node plan](missing-expanded-node.txt)
  with `--only install --expect-dense-reject --plain-output`.
- Summarize the timing data with `summarize.py REPORT PAIRED_HELPER` and
  the [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
