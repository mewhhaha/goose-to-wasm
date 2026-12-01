# Prepare the larger Blot2 checker before parsing

Preparing the private checker image before parsing cuts launch from
18.57 ms to 10.54 ms in the phase screen. The worker installs the
`compile` closure across the existing ordered call boundary. It
replaces 909 serial body checks and 47 specializations. Two independent
cold series still show no repeatable speedup over ordinary checking.

## Prepare storage without reading checker state

The earlier [private compile worker](../../../2026-12-01/parallel-typechecking/private-checker-thread/README.md)
copies 105.92 MB of selected input at launch. This experiment starts
a helper just after native runtime initialization. A plan records
region sizes and ranges from the frozen input. The helper allocates
and faults in a shared file, reserves the private views, and protects
their omitted ranges. The plan holds geometry alone.

At launch, the coordinator validates the copy ranges against the
live region layout, copies the authoritative bytes into the file and
seals it. Matching worker views can be transferred without mapping
them again. A shape mismatch uses the original staging path.
The worker still checks the closure itself, and the ordered caller
validates and installs the result. [Implementation](prepare.c) ·
[Training trace](train.log.gz).

A separate control starts the same preparation at the Goose
`mainEntry` body. That leaves 19.31 ms of lead and costs a
25.88 ms wait in this sample. Native startup gives the helper
enough time to finish before launch. The coordinator waits about
16 µs for it in the phase screen. The helper itself takes 48.92 ms
at the median. [Entry control](entry.json) ·
[First startup sample](startup.json).

## Measure the ordered interval and the cold build

All comparisons use one Clang 23.1.5 `-O2` executable, frozen inputs
and CPUs 0–7 of a Ryzen 7 7800X3D. The eight-job builds emit direct
Wasm64 at `-O0` without a compiler cache or a Wasm host. The
instrumented phase screen rotates its four arms over seven rounds.
Each column below reports the median of that interval.

| Arm | Stage | Prefix | Check or join after demand |
| --- | ---: | ---: | ---: |
| Ordinary | | 81.92 ms | 37.10 ms |
| Private image at launch | 18.57 ms | 108.72 ms | 14.66 ms |
| Prepare file early | 12.96 ms | 106.03 ms | 14.39 ms |
| Prepare file and views early | 10.54 ms | 102.46 ms | 15.50 ms |

Preparing both cuts 7.97 ms at the paired median from staging
and 5.60 ms through the ordered return, compared with staging at
launch. Against ordinary checking it saves 21.17 ms after demand
and adds 19.99 ms to the prefix. The paired change through the
ordered return is −0.57 ms, with a resampled interval of −4.59 to
+5.50 ms. The worker checks for 62.00 ms and packs the result for
20.36 ms. It is ready 8.81 ms before demand in the median sample.
[Phase runs](phase.json) · [Paired analysis](phase-summary.json).

The two alternating cold series disable the phase and full-state
audits. They compare the prepared views with ordinary checking
31 times each. Every prepared run installs and all 124 builds
match the module and warning hashes.

| Series | Ordinary median | Prepared median | Paired median change | Resampled interval | Prepared wins |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 1,528.70 ms | 1,543.31 ms | +7.97 ms | −21.74 to +24.74 ms | 15 of 31 |
| Repeat | 1,545.76 ms | 1,572.10 ms | +6.01 ms | −7.85 to +29.89 ms | 14 of 31 |

The phase gain recovers most of the overhead in this checkpoint.
The cold results leave the speedup objective open. The ordinary
phase screen spends 262.76 ms in pure checking and another
1,153.46 ms in lifetime analysis. Pure checking accounts for
about 17% of cold wall time in that screen. [First run](cold.json) ·
[First analysis](cold-summary.json) · [Repeat](cold-repeat.json) ·
[Repeat analysis](cold-repeat-summary.json).

## Check ordered state and fallback

The 18-run output matrix compares both prepared variants with
ordinary checking at one, four, and eight jobs. Checked IR,
Wasm, and warnings match and all 12 prepared runs install.
The six separate ordered trials compare 39 Wasm tables or 40 IR tables with
zero differences, including checked nodes and the expansion
ledger. [Output matrix](proof.json) · [Ordered trials](startup-audit.json) ·
[Audit trace](startup-audit.log.gz).

Removing one copy range from the preparation plan forces normal
staging. The worker still installs the exact normalized result.
Preparing an intentionally incomplete node plan exercises the
other fallback. The worker receives the prepared views, hits the
guard on the missing node page and rejects. Ordinary checking
then produces the exact module and warnings.
[Layout fallback](layout-fallback.log.gz) · [Guard rejection](prime-guard.log.gz).

## Trace what the private checker reads

A separate instrumented executable opens each inherited page at its
first access and records whether the access happens during checking
or publication. Its six output proofs match the original. At eight
jobs the worker touches 49.86 MB while checking and first touches
another 2.15 MB while publishing. That is 52.02 MB of the 105.92 MB
copied at launch. At one job the corresponding total is 67.51 MB
because the allocation layout differs.
[First touches](access-summary.json) · [Trace](access.log.gz).

A follow-up stages only the touched page ranges. It checks the
region layout and retains the original guards. It also guards the
pages this plan newly omits. Page numbers still refer to the
frozen build's allocation slots.
[Plan generation](access-plan.py) · [Projection](project.c).

In the repeated phase screen using the projected executable, cutting
copy volume to 52.02 MB takes the median copy from 9.14 to
4.87 ms and stage from 9.99 to 5.80 ms. Startup preparation drops
from 49.00 to 26.22 ms. The worker's checking and publication
times stay near 62 and 20 ms, respectively. It is ready 9.08 ms
before demand. The paired median from launch through the ordered
return improves by 7.38 ms versus ordinary checking, with an
interval of −9.60 to +0.51 ms.
[Matched phase runs](projected-phase.json) ·
[Paired analysis](projected-phase-summary.json).

The separate 31-pair cold run keeps the same projection. It uses no
phase or state audit. All workers install and all 62 outputs match.
Ordinary checking takes 1,568.07 ms at the median and the projected
worker takes 1,575.76 ms. The paired change is +13.29 ms with
a resampled interval of −7.05 to +32.11 ms and 12 wins for the
worker. This smaller copy gives a reproducible staging gain.
Neither the larger nor the smaller prepared image establishes
a full cold speedup.
[Cold run](projected-cold.json) · [Paired analysis](projected-cold-summary.json).

A modest change can move ownership or packet bookkeeping earlier
once its inputs are sealed. The worker already publishes ahead of
demand and the measured join takes about 15 ms. That is the ceiling
for eliminating the remaining join cost at this checkpoint, before
accounting for the canonical ID relocation that must remain ordered.
More tuning of the remaining 4.87 ms copy has a lower ceiling.

The larger experiment is to share immutable declaration and type
inputs across a batch, give each worker its own checked body rows,
and commit new specializations in the serial order. That would
avoid preparing a separate checker image for each new boundary
and could displace more than the roughly 39 ms of serial work
at this one demand. It requires a change to the checker state model.
The 263 ms of pure checking across Blot2 sets the approximate
upper bound on the cold saving from this part of the compiler.
Lifetime analysis is outside that bound.

The projected variant also installs exact IR, Wasm, and diagnostics
at one, four, and eight jobs. Its six ordered trials match the 39
Wasm or 40 IR state tables and all the expansion ledgers. Dropping
page 10322 from slot 52 triggers the guard and produces the exact
ordinary output. With the experiment disabled, there are zero
differences in 10,061 corpus output and diagnostic comparisons
against the previous private-checker executable.
[Projected proofs](projected-proof.json) · [Guard trace](projected-guard.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Reproduce

Generate `publish.c` and the previous `measure.py` from the
[private thread experiment](../../../2026-12-01/parallel-typechecking/private-checker-thread/README.md#reproduce).
Set `probe` to this report and `tmp` to scratch storage.

```sh
python3 "$probe/build.py" "$tmp/publish.c" "$tmp/prepared.c"
python3 "$probe/access.py" "$tmp/prepared.c" "$tmp/access.c"
python3 "$probe/project.py" "$tmp/prepared.c" "$tmp/projected.c"
python3 "$probe/runner.py" "$tmp/measure.py" "$tmp/measure-prepared.py"
for source in prepared access projected; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The `publish.c`, `prepared.c`, `access.c`, and `projected.c` digests
start with `2afb33eaf699`, `34954b4f1ed4`, `45a11e96a7b5`, and
`b3c30b5788f5`. Run the resulting
`measure-prepared.py COMPILER REFERENCE REPORT` on CPUs 0–7.
Use the earlier frozen `relocation-directory/lane-cold.json`
as the reference for flags, input paths and output hashes.
Supply the private thread's `--private-plan read-plan.txt`
and `--prime-plan "$probe/layout-{kind}-{jobs}.txt"`.

- Train the preparation layouts with `--variants fast-sparse-checkout
  --proof --rounds 1 --layout`. Pass the compressed trace and
  output directory to `layout.py`. The output is byte-identical
  for jobs four and eight within each of the two output modes.
- Use `--variants ordinary fast-sparse-checkout
  prime-file-fast-sparse-checkout prime-views-fast-sparse-checkout
  --rounds 7 --profile` for the phase comparison. Analyze the timing
  JSON with `analyze.py REPORT`.
- Use `--variants ordinary prime-views-fast-sparse-checkout
  --rounds 31` for each cold series.
- For the output and ordered trials use `--proof --rounds 0` with
  `ordinary prime-file-fast-sparse-checkout
  prime-views-fast-sparse-checkout` and
  `trial-prime-views-fast-sparse-checkout`, respectively.
- Delete the first R record from the eight-job Wasm layout and
  decrement the H record's range count. Run the prepared views
  arm with that file and `--allow-rejected` to check layout fallback.
  Use the private thread's `read-guard-only.txt` and this report's
  `layout-guard.txt` to check the missing page fallback.
- Run the access binary with `--variants prime-views-fast-sparse-checkout
  --access --proof --rounds 0`. Run `access-plan.py TRACE DIRECTORY`
  to extract the touched pages and summarize their first use.
- Train the projected storage layout with the projected binary and
  `--variants project-fast-sparse-checkout --proof --rounds 1 --layout
  --projection-plan "$probe/touched-{kind}-{jobs}.txt"`. Run `layout.py`
  on that trace into a separate directory and use those layouts with
  `--projected-layout 'DIRECTORY/layout-{kind}-{jobs}.txt'`.
- For the projected comparison, include the two projection flags
  above. Run `ordinary prime-views-fast-sparse-checkout
  project-prime-views-fast-sparse-checkout` for seven phase rounds
  with `--profile`, then compare ordinary with the projected views
  for 31 cold rounds.
- Run the projected variants with `--proof --rounds 0` for install
  and ordered audit. To exercise rejection, remove page 10322
  from slot 52 of the eight-job Wasm touched ranges, train its
  separate projected layout and pass `--allow-rejected`.
- Use `--prime-at-entry` for the one-run control that prepares inside
  `mainEntry`.
- For ordinary corpus equivalence, run `tests/output_equivalence.py`
  with `goosew-publish` as baseline and `goosew-projected` as candidate
  at eight jobs.
