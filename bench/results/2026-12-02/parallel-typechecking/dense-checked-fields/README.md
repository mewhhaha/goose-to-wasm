# Check Blot2 with private node attributes and shared syntax

The first worker in the [three-checkpoint schedule](../combined-compile/README.md)
can write flags, types, symbols, and scopes outside the inherited node
table. The coordinator still installs all three results and assigns
canonical IDs in the original order. Packing directly from the split
representation preserves the exact output. The first implementation
adds 21.41 ms at the paired cold median against its ordinary control.

## Measure what the workers change

The inventory reads the compact packet before the coordinator remaps
any of its fields. It counts inherited mutations, excluding newly
appended nodes. The four checked fields account for most changed
values, but both syntax changes and attributes share many pages.

| Worker | Changed inherited rows | Rows with checked fields only | Of those, rows with all changed IDs inherited |
| --- | ---: | ---: | ---: |
| `compile` | 189,782 | 140,800 (74.2%) | 20,751 |
| `initOpen` | 52,676 | 36,694 (69.7%) | 5,238 |
| `complete` | 55,149 | 39,614 (71.8%) | 5,039 |

The first packet has 3,569 original node pages with changes. Every one
has at least one attribute-only row. Most of the IDs written on such
rows still require ordered relocation. The table counts a row as
inherited only if all its changed IDs fall below their launch limits.
[Inventory probe](inventory.py) · [Raw inventory](inventory-full.log.gz).

## Give checked fields a direct address

A separate generated call graph runs only inside the `compile` worker.
It contains 449 functions and routes 947 direct field sites to a dense
array of checked attributes. A whole-node read combines the four
checked fields with the original syntax. Syntax outside those fields
keeps its existing address and write tracking. Appended nodes keep the
ordinary layout. The ordered coordinator and later workers use the
original generated functions.
[Build](build.py) · [Field access](attributes.c).

With the node copy omitted from the first mirror plan, the worker
inherits all its source node pages through the fork. The first
implementation writes back the checked fields just before the existing
encoder runs. The fused implementation instead reads the old syntax,
current syntax, and checked fields to emit the same compact node
mutations. Its owner seal reads the same checked type fields when
constructing specialization keys. Neither encoder publishes raw
worker-local IDs as canonical.
[Write-back seal](materialize.c) · [Fused seal](pack.c) · [Integration](fuse.py).

The fused run initializes 1,067,531 rows, using 25.62 MB for its private
fields. It records 3,685 inherited node pages saved by the syntax
tracker at the median, including neighboring pages saved with its
four-page granule. Only **nine additional pages** have checked changes
without already being backed up for syntax. Splitting many row writes
therefore saves little of the existing page backup work.
[First exact fused run](fused-smoke.log.gz).

## Measure cold Blot2

The phase screen rotates five arms over nine rounds. Each build uses
Clang 23.1.5 `-O2`, the frozen Blot2 and stdlib inputs, and CPUs 0–7 of
a Ryzen 7 7800X3D. At eight jobs, the compiler emits direct Wasm64 at
`-O0` without a compiler cache or Wasm runtime. All parallel runs install
all three packets, and all outputs and diagnostics match.

| First worker layout | Check and preparation median | Encode median | Pure checking vs the guarded schedule, paired median |
| --- | ---: | ---: | ---: |
| Original guarded copy | 64.77 ms | 12.78 ms | |
| Inherit nodes, keep ordinary row writes | 67.21 ms | 11.79 ms | +13.49 ms |
| Private fields, write back at seal | 87.13 ms | 11.76 ms | +17.92 ms |
| Private fields, encode directly | 84.08 ms | 14.91 ms | +18.33 ms |

Removing the first mirrored node copy changes the coordinator's cost
before any attribute change. Compared with that inherited-row control,
fusion adds 6.61 ms to pure checking at the paired median, with a
resampled interval from −7.76 to +13.11 ms. The full phase path adds
18.33 ms against the original guarded schedule, with an interval of
+2.93 to +28.39 ms.
[Phase runs](dense-phase.json) · [Paired analysis](dense-phase-summary.json).

The 25-round plain cold comparison also runs the preceding executable
with its workers disabled. The two ordinary controls differ by
1.53 ms at the paired median, with an interval spanning both directions.
All 100 builds match the pinned output and diagnostics. All 50 builds
with workers install every packet.

| Cold arm | Wall median | Paired change vs same executable, ordinary | Resampled interval |
| --- | ---: | ---: | ---: |
| Ordinary | 1,524.26 ms | | |
| Preceding ordinary executable | 1,530.43 ms | −1.53 ms | −9.94 to +22.31 ms |
| Original guarded schedule | 1,531.39 ms | −1.73 ms | −14.71 to +23.00 ms |
| Private fields with fused encoding | 1,541.97 ms | +21.41 ms | +1.16 to +37.94 ms |

The fused arm is 15.47 ms slower than the preceding ordinary executable
at the paired median, with a resampled interval of +2.92 to +37.16 ms.
It wins seven of 25 comparisons against either ordinary control.
[Cold runs](fused-cold.json) · [Paired analysis](fused-cold-summary.json).

## Keep the guarded node copy

The guarded version retains the first worker's original mirror and
initializes attributes only for the allowed node pages. Direct hot
reads check the same page mask as the syntax view. The fused encoder
skips the guarded holes and reads the saved original for changed
syntax pages. It also honors the mirror's clean-file-page shortcut.
[Guarded layout](guarded.py) · [First exact run](guarded-smoke.log.gz).

In the separate nine-round phase screen it initializes 6,709 of
16,681 node pages and spends 2.40 ms populating attributes at the
median. The encoder records 16 additional pages with checked changes
that did not need a syntax backup. The window through `complete`
changes by −1.55 ms against the original guarded schedule, with a
resampled interval from −7.35 to +5.01 ms. Full pure checking changes
by −0.31 ms against ordinary checking, with an interval of −8.07 to
+3.13 ms.
[Guarded phase runs](guarded-phase.json) · [Paired analysis](guarded-phase-summary.json).

The 25-round plain repeat matches all 75 outputs and diagnostics and
installs every packet in all 50 worker runs. The guarded fused arm
takes 1,530.00 ms at the median. Ordinary checking takes 1,529.30 ms.
The paired median difference is **+19.09 ms**, with a resampled
interval from −6.11 to +40.91 ms and nine wins. Relative to the
original guarded schedule, the paired cold difference is −8.58 ms,
with an interval from −26.62 to +20.59 ms. The two guarded layouts
remain within a few milliseconds through the last ordered return.
[Guarded cold runs](guarded-cold.json) · [Paired analysis](guarded-cold-summary.json).

## Verify output and fallback

All three variants match the pinned checked IR, Wasm, and warnings
at one, four, and eight jobs. The fused and guarded variants also
pass all three ordered state comparisons of 40, 39, and 37 tables,
including specialization order and expansion records. A missing
node page rejects the guarded worker, checks `compile` in order,
and keeps both later installs. The output and warnings stay exact.
With workers disabled, the guarded executable matches all 10,061
corpus output and diagnostic comparisons against the previous
combined compiler.
[Proof summary](proof.json) · [Fused audits](fused-audits.log.gz) ·
[Guarded audits](guarded-audits.log.gz) · [Fallback](guarded-fallback.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Identify the first writes on the remaining pages

A separate diagnostic executable records the first protected syntax
write in each backed-up node granule. Its guarded fused run repeats
the exact output and all three installs. Of 804 recorded writes, 468
hit the `first`, `last`, or `next` fields, 182 hit `integer`, 98 hit
`aux`, and 56 hit `kind`. The four checked fields never trigger one
of these original-row faults. These are first-write counts in one run.
They identify the writes that first trigger a backup and do not
measure the total number or cost of stores.
[Fault trace](fault-sites.log.gz) · [Field and function counts](fault-summary.json).

## Size the remaining opportunity

Keeping the original guarded copy is the smaller choice. It avoids
initializing a separate 25.62 MB array and keeps the measured first
packet ahead of demand. Fusing the seal removes the explicit write-back
step, but its remaining scan still covers the first worker's full
inherited prefix.

The larger layout change is to allocate parsed and checked rows by body
from the outset, with an explicit release or continuation when another
body supplies a specialization. That could reduce both the one-million-row
initialization and the scan needed to publish 190,000 edits. The measured
mutation inventory gives the input for sizing those body partitions.
The first-write trace makes the list links a concrete next target.
Keeping their rewrites in the same body-local storage could avoid
tripping the original-row backup even when a body updates both
attributes and links. Rewriting an earlier shared or partially typed
body would still need an ordered publication contract.
The [private-link follow-up](../private-node-links/README.md) measured
that change and tested an expanded mirror from the same fault trace.

## Reproduce

Generate `predict.c` and `measure-combined.py` from the
[combined experiment](../combined-compile/README.md#reproduce). Set
`probe` to this report and `tmp` to scratch storage.

```sh
python3 "$probe/inventory.py" "$tmp/predict.c" "$tmp/inventory.c"
python3 "$probe/build.py" "$tmp/predict.c" "$tmp/dense.c"
python3 "$probe/fuse.py" "$tmp/dense.c" "$tmp/fused.c"
python3 "$probe/guarded.py" "$tmp/fused.c" "$tmp/guarded.c"
python3 "$probe/runner.py" "$tmp/measure-combined.py" "$tmp/measure.py"
for source in inventory dense fused guarded; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated source digests begin with `b462d196ec3e`, `cfba92cccb9a`,
`f028055a27f5`, and `aaf9f295761a`. Use the combined experiment's eight-core
affinity, frozen inputs, mirror flags, and two-worker run arguments.
Enable `GOOSE_EARLY_PAYLOAD_PREDICT=1`.

- Use `--inventory-fields --only install --plain-output` on the inventory
  executable.
- Use `--compare-dense-fields --dense-node-plan "$probe/node-free.txt"` on
  the fused executable with `--rounds 9 --no-proof --profile-parts
  --serial-spans --prefix-trace`.
- Use `--compare-fused-cold --reference-compiler "$tmp/goosew-predict"
  --dense-node-plan "$probe/node-free.txt" --rounds 25 --no-proof
  --plain-output` on the fused executable for the cold series.
- Use `--compare-guarded-fields` with the phase flags on `goosew-guarded`.
  Repeat with `--rounds 25 --no-proof --plain-output` for the cold series.
- To reproduce the matrices, select `--dense-layout materialize`, `fused`,
  or `guarded`, followed by `--rounds 0 --plain-output`. Use the node-free
  plan for the first two layouts. Set `GOOSE_FIRST_NATIVE_STATE=trial`
  with `--only trial --plain-output` to audit all three joins.
- With `--dense-layout guarded --expect-dense-reject --only install`,
  set `GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN` to the
  [missing node plan](../combined-worker-image/missing-nodes.txt) after
  sourcing the mirror flags.
- Generate paired reports with `summarize.py REPORT PAIRED_HELPER`, using
  the [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).

For the diagnostic trace, run `fault-sites.py` on `guarded.c` and
compile its output with the same flags plus `-fno-pie -no-pie`.
The diagnostic source and binary digests begin with `9810c7bc170d`
and `e47d9b21b449`. Use `--dense-layout guarded --only install
--plain-output` and pass the binary and gzip log to `fault-summary.py`.
