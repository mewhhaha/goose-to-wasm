# Reduce adoption cost for the two streamed Blot2 checks

The guarded snapshot and separate writers shorten the measured
checker window by **17.0 ms** relative to the preceding parallel
installer. In 25 matched cold pairs, the candidate still takes
**43.7 ms longer** than ordinary checking. The `complete` result
arrives 40.1 ms after the ordered checker needs it in that series.
The worker still replaces the same 2,043 ordered body checks.
[Earlier installer](../early-two-checkpoints/README.md).

## Find the expensive work

Nine instrumented runs preserve the two live handoffs at launch
9721. The installer spends about 8 ms on node mapping and writes
and another 8 ms on the first specialization index. The first
index crosses its hash table growth threshold. The installer also
clears and reconstructs 1,301,828 owner-list rows even though the
installed packet leaves existing owners unchanged. The earlier
owner-prefix shortcut already certifies that condition and extends
those lists while the hash table grows.
[Phase runs](profile.json) · [Phase summary](profile-summary.json).

Seven rotating rounds compare that shortcut with the existing
parallel application paths. The multi-writer arm uses separate
node, table, syntax, and scope writes. The coordinator reserves
storage before concurrent mutation and joins each writer before
using the affected indexes. Stable scope names use the existing
prefix check. All 42 runs match the Wasm and warning hashes.

| Installer options | First adoption median | Paired change through second return |
|---|---:|---:|
| Previous streamed installer | 31.14 ms | |
| Retain specialization owners | 23.47 ms | +1.91 ms |
| One auxiliary writer | 25.54 ms | −7.19 ms |
| Separate writers and stable scope names | 22.70 ms | −12.71 ms |
| Separate writers, stable names, and retained owners | 14.44 ms | −10.41 ms |

The combined option saves 16.72 ms at the paired median in
first adoption. The compiler reaches the next demand sooner and
waits longer for the second packet. The retained-owners option
alone saves 7.16 ms of specialization indexing and little time
through the second return.
[Adoption runs](adoption-phases.json) · [Paired summary](adoption-phases-summary.json).

## Give the streaming worker a guarded snapshot

The snapshot builds on the guarded windows used for the earlier
[compile closure](../compile-predecessor/README.md). This run
records the streaming worker's reads through both returns and the
coordinator's writes through the first installation. The page plan
combines traces for Wasm and checked IR at one, four, and eight jobs,
and includes complete four-page tracking groups. The coordinator
keeps its existing mappings and the fork omits the selected windows.
The worker maps the original bytes at the same virtual addresses.
The guards reject accesses to any page missing from the snapshot.

The file-backed arm copies 15,552 pages, about 60.75 MiB, into a
private worker view with a read-only reference for change tracking.
The coordinator keeps its normal writable pages. This reduces
coordinator system CPU through the second demand by 21.26 ms at
the paired median in the separate-writer configuration. The copy
and guard setup takes 8.46 ms at its median.
[Page plan](stream-pages.txt) · [Plan inventory](stream-pages.json) ·
[Access matrix](inventory-checked.json) · [Access trace](inventory-checked.log.gz).

The next seven rotating rounds use one Clang 23.1.5 `-O2`
executable and emit direct Wasm64 `-O0 --jobs 8` on CPUs 0–7 of
a Ryzen 7 7800X3D. They use frozen Blot2 and stdlib inputs with no
compiler cache or Wasm execution. All 42 outputs match. Times in
the last column are paired against the previous installer in the
same series.

| Installer options | Median prefix to second demand | Median first adoption | Paired change through second return |
|---|---:|---:|---:|
| Previous streamed installer | 117.25 ms | 32.52 ms | |
| Copied anonymous snapshot | 105.26 ms | 22.58 ms | +3.27 ms |
| File-backed snapshot | 104.51 ms | 22.70 ms | −6.25 ms |
| File-backed snapshot and separate writers | 95.97 ms | 13.84 ms | −16.97 ms |
| File-backed snapshot, writers, and retained owners | 94.94 ms | 12.69 ms | −3.68 ms |

The separate-writer candidate improves the full window in all
seven pairs, with a resampled median interval from −23.99 to
−12.71 ms. It is still 38.73 ms behind ordinary checking through
that window. Its `complete` packet is 37.21 ms late at the median.
Subtracting the positive packet delay from each candidate sample,
with other timings held fixed, leaves a paired difference of
+0.03 ms. This arithmetic isolates the scheduling opportunity.
It does not measure a build where the packet is ready sooner.
[Snapshot runs](snapshot-phases.json) · [Paired summary](snapshot-phases-summary.json).

## Cold direct Wasm64 and correctness

The 25-round repeat rotates ordinary checking and the file-backed
snapshot with separate writers. It omits `--wasm-stats` in both
arms. The medians are **1,671.65 ms ordinary** and **1,719.60 ms
parallel**. The parallel path wins three pairs. Its +43.71 ms
paired change has a resampled interval of +21.78 to +72.28 ms.
All 25 parallel runs install both checkpoints and match the pinned
Wasm64 and warning hashes.
[Cold runs](snapshot-cold.json) · [Paired summary](snapshot-cold-summary.json).

The full trial compares all 39 and 40 checker tables and all
1,455,202 and 1,546,751 checked nodes at the respective handoffs,
including specialization order. The mixed trial audits the second
result after installing the first. Six actual installs reproduce
checked IR, Wasm, and four warnings at one, four, and eight jobs.
Removing the node-table read ranges makes the worker hit a guard
at node-table page 16,229. The coordinator performs ordinary
checking and emits the same Wasm and warnings with zero installs.
[Proof matrix](snapshot-proof.json) · [Audit trace](snapshot-proof.log.gz) ·
[Guard rejection](snapshot-reject-checked.log.gz).
With the worker flags disabled, the new binary matches all
10,061 corpus output and diagnostic comparisons against the
preceding executable. [Ordinary equivalence](ordinary-equivalence.json).

## Next experiment

A small scheduling change can start publishing `initOpen` as soon
as it returns while the worker advances to `complete`. First
encoding takes 4.81 ms at the candidate median, which bounds what
moving that stage alone could recover before accounting for new
synchronization. Keep the existing guarded windows and separate
writers as a reference.

The larger opportunity is to give `complete` its own writable
checker state and supply the required root lists explicitly. That
removes its wait for the full `initOpen` result and lets both checks
execute against the same immutable declarations. The current
37–40 ms delay is the measured time available to recover, with
allocation order, root validation, publication cost, and worker
contention still to account for. The
[earlier root-producer experiment](../root-producer-prelude/README.md)
has an implementation of early root delivery at a different cut.
Benchmark the independent worker against the same frozen workload
and retain the complete ordered comparison before taking timings.

## Reproduce

Generate `payload-pack.c` and `measure-early.py` using the
[earlier reproduction](../early-two-checkpoints/README.md#reproduce).
Set `experiment` to this directory and `tmp` to scratch.

```sh
python3 "$experiment/stream-snapshot.py" "$tmp/payload-pack.c" "$tmp/stream-snapshot.c"
python3 "$experiment/runner.py" "$tmp/measure-early.py" "$tmp/measure-adoption.py"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/stream-snapshot.c" -lm -ldl -pthread \
  -o "$tmp/goosew-stream-snapshot"
```

The generated C SHA-256 starts with `d9c40f531ef1` and the
executable with `9d9255d7a5ad`. Use the same frozen source,
stdlib, and utilities paths as the earlier report. Run the new
runner on CPUs 0–7 with these shared options.

```sh
--freeze --launch 9721 --payload-first-root --pooled-operation-keys \
  --omit-empty-events --early-mapped-declarations --early-type-declarations \
  --structural-keys --instance-aliases --stream-pack both
```

- Use `--profile-parts --serial-spans --prefix-trace --merge-profile
  --phase-stats --rounds 9 --no-proof` for the first profile. The
  adoption screen uses `--compare-first-join --profile-parts
  --serial-spans --phase-stats --rounds 7 --no-proof`. Both use
  `goosew-payload-pack`.
- Collect the page access traces with `--stream-inventory --rounds 0
  --plain-output` on the snapshot binary. Run the earlier
  [plan generator](../compile-predecessor/replica-plan.py) with this
  log and `--tracking-granule 4`.
- Use `--stream-plan stream-pages.txt --compare-stream-snapshot copy
  file file-writers file-combined --profile-parts --serial-spans
  --prefix-trace --rounds 7 --no-proof` for the snapshot screen.
- Use `--stream-plan stream-pages.txt --stream-snapshot file
  --first-join writers --plain-output --rounds 0` for the proof.
  Replace `--rounds 0` with `--rounds 25 --no-proof` for the cold
  repeat. Use `--stream-plan stream-pages-reject.txt
  --expect-sparse-reject --only install` for the guard rejection.
- Run `phase-summary.py REPORT SUMMARY --estimator
  ../batched-replay/batch-evaluate.py` for each phase or cold summary.
