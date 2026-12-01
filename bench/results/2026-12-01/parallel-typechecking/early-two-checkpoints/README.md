# Move the two Blot2 checkpoints to an earlier launch

The existing streamed worker checks `run` once and publishes
`initOpen` and `complete` separately. The later exact cut at
9854 replaces 2,043 ordered body checks while preserving
checked nodes, specialization order, diagnostics, and output.
The earlier cuts offer more time to finish both packets.
This batch compares those cuts and tests faster encoding of
the already exact two-checkpoint path.
[Existing streamed worker](../../../2026-11-30/parallel-typechecking/streamed-checkpoints/README.md)
· [Handoff budget](../readonly-checker-arena/next-window.json).

## Align early checked nodes and symbols

The baseline at launch 10092 produces 62 excess checked node
rows at `initOpen`. Enabling the existing semantic keys for
operators on inherited pooled types removes 42 of them. The
remaining 20 belong to `select` and `selectAcross` in
`backend/opaque_storage.goose`. Each function has two empty
recursive entries and one allocation-producing entry per
checker. The identical body keys made the whole group
ambiguous under the existing matcher.

The new experiment omits recursive entries with unchanged
allocation cursors in every domain. It keeps entries that
allocate rows. Both affected bodies now match, removing the
remaining 20 excess node rows.
[Baseline](trial-10092.log.gz) · [Pooled keys](only-pooled-operation-keys.log.gz)
· [Ownership trace](origin-10092.log.gz) · [After the filter](unique-10092.log.gz).

All 24,112 differing nodes in that trial differ only in their
symbol IDs. There are 13 excess declaration symbols on nodes
already paired with ordinary ones. The existing mapped-node
aliaser pairs the 11 local value declarations with matching
name, type, scope and declaration. Extending the same checks
to the two ordinary type-declaration rows pairs those too.
The resulting projection matches all **1,455,202 checked
nodes**, the symbol rows, and ordered specializations at
`initOpen`. The launch remains in the audit path because
**eight other checker tables differ**.
[Symbol diagnosis](differences-10092.log.gz) · [Mapped declarations](mapped-10092.log.gz)
· [Checked node audit](types-10092.log.gz).

## Locate the effect dependency

At launch 9721, node roots, symbol roots, and return-root lists
match by content. Eight effect lists differ. Seven lack the
same invalidation and `initOpen` has a list order difference.
The missing symbol is parameter `value` of `remember` in
`reuse/dependency_payload.goose`. `remember` puts that root
in `links`. During the ordinary check, `Owner.deinit` sees
it when invalidating the pool. The worker enters `Owner.deinit`
before its own check of `remember` and sees an empty root list.
Downstream callers inherit the missing invalidation.
[Intermediate launch lists](dependency-lists-9721.json) · [Effect symbol locations](effect-symbols.json).

The live trace records the coordinator's root publication
0.30 ms after the worker enters `Owner.deinit` at launch 9721.
The analogous interval is 84.07 ms at launch 10092. At 10092
there are also 68 different node-root lists, two symbol-root
lists, and four return-root lists. Many involve the resolution
cache pools and the inactive effect and type pools. A blocking
receipt from the ordered coordinator would spend most of the
earlier timing advantage before reaching those other inputs.
[9721 root trace](roots-9721.log.gz) · [10092 root trace](roots-10092.log.gz)
· [Earliest dependency lists](dependency-lists-10092.json).

The expansion-ledger probe at 10092 rejects the worker and
falls back to the exact ordinary Wasm64 and warning hashes.
[Budget guard](expansion-ledger.log.gz).

The live forwarding trial receives the one-row list from the
coordinator and validates it against the ordinary root row at
the handoff. The worker's cleanup now records the invalidation.
The receipt waits 123 µs in that trace. All effect lists and
storage rows match the ordered check. The audit advances from
37 of 39 tables to 38 of 39. The only remaining differences in
that trial are two node-root heads inside the duplicate check
of `remember`, which sees the forwarded root on entry. The
ordinary producer sees the earlier empty list.
[Forwarded-root trial](payload-root-9721.log.gz).

Checking the duplicate `remember` under its original empty
entry list removes the two node-root differences. That check
rebuilds the same one-row list. The installer compares the
forwarded, rebuilt, and ordinary rows, then maps both worker
IDs to the single ordinary ID. Carrying that specific verified
equivalence into the second packet makes **both audits exact**
at launch 9721. The first audit matches 39 tables and 1,455,202
nodes. The second matches 40 tables and 1,546,751 nodes, with
specialization order preserved at both boundaries.
[Scoped producer](payload-scope-9721.log.gz) · [Both ordered audits](payload-carry-9721.log.gz).

The install path verifies the receipt before applying the first
packet. Six actual installs match checked IR, Wasm64, and the
four warnings at one, four, and eight jobs. The mixed audit
installs `initOpen` and checks `complete` against the ordered
reference. A deliberately different expected root kind rejects
the receipt before installation and produces the exact ordinary
Wasm64 and warnings.
[Earlier output and audit proof](payload-proof.json) · [Injected rejection](payload-fallback.log.gz).

## Encode both packets in parallel

The other arm uses the exact cut 9854 and enables the existing
four packet lanes and vectorized node masks on both checkpoints.
The first packet is ready earlier and the second packet still
waits on the same worker's remaining checks and packing. The
ordered state audits compare 1,455,202 and 1,546,751 nodes,
39 and 40 checker tables, and both specialization sequences.
The mixed audit installs the first packet before the second
comparison. All 12 installed output checks match the pinned
checked IR, Wasm64 and warning hashes at one, four, and eight jobs.
[Ordered audit](pack-audit.log.gz) · [Mixed audit](pack-mixed.log.gz) ·
[Output proof](pack-proof.json).

Nine phase rounds use one Clang 23.1.5 `-O2` executable,
CPUs 0–7 of a Ryzen 7 7800X3D, frozen Blot2 and stdlib,
and direct Wasm64 `-O0 --jobs 8`. At the per-arm medians,
encoding changes from 8.48 to 3.83 ms for `initOpen` and
from 17.02 to 7.91 ms for `complete`. The paired reduction
in pure checking versus the serial encoder is 19.98 ms.
Its resampled interval spans −30.75 to +6.25 ms. The second
packet still reaches demand 39.31 ms late at the median.
[Phase runs](pack-phases.json) · [Phase summary](pack-phases-summary.json).

The separate 13-round uncached series disables compiler phase
timers and retains every pair. The ordinary wall median is
1,456.70 ms. The parallel encoder median is 1,541.94 ms.
Its paired wall change versus the ordinary checker is
**+81.69 ms**, with an interval of +74.91 to +102.00 ms.
Compared with the serial encoder, `complete` encoding saves
8.86 ms and its packet arrives 11.45 ms earlier at the paired
medians. Cold wall time with parallel encoding changes by
−4.40 ms versus the serial encoder, with an interval from
−55.74 to +14.39 ms. All 26 worker runs install both checkpoints
and preserve Wasm64 and diagnostics.
[Cold runs](pack-cold.json) · [Cold summary](pack-cold-summary.json).

With the worker flags disabled the same binary matches all
10,061 corpus output and diagnostic comparisons with the
preceding executable.
[Ordinary equivalence](ordinary-equivalence.json).

## Measure the earlier installed launch

At launch 9721, all 15 cold worker runs install both checkpoints
and preserve Wasm64 and the warning hashes. The ordinary wall
median is 1,677.35 ms and the worker median is 1,773.90 ms.
The paired cold change is **+91.14 ms**, with an interval of
+63.10 to +154.59 ms. The payload receipt waits 0.44 ms at the
median. `initOpen` is ready 22.97 ms before demand, and the
`complete` packet is ready 20.94 ms after demand. These are
separate runs from the later-launch comparison.
[Earlier cold runs](payload-cold.json) · [Paired summary](payload-cold-summary.json).

In seven additional rotating rounds, the ordinary and worker
spans start at the same launch and end at `complete` demand
and return. Through the second demand the worker arm adds
40.18 ms at the paired median, including 34.95 ms of added
coordinator system CPU. From the second demand through return
it adds 10.81 ms. The total checking window adds 50.17 ms,
with an interval of +40.68 to +55.55 ms. The second packet
is a median 17.90 ms late in these runs, and the remaining
second join after packet availability takes 36.07 ms at
the median. Separating the wait leaves clear launch and merge
costs to address.
[Earlier phase runs](payload-phases.json) · [Span summary](payload-phases-summary.json).

## Next experiment

The first adoption takes 32.58 ms in the phase runs, including
17.95 ms of coordinator system CPU. A focused experiment can
keep the same exact receipt and isolate the part of that cost
from materializing writable pages inherited from the fork.
The measured 17.95 ms is a ceiling for eliminating that phase's
system CPU. A second packet-only change cannot recover the
50.17 ms regression through the second return.

A larger change can give `initOpen` and `complete` separate
writable body storage while sharing their immutable declarations.
The verified payload root can be passed explicitly as part of
each body's input, with the original empty producer view retained.
This lets `complete` begin before the first result is packed,
and can reduce coordinator copy-on-write and relocation passes.
The measured 17.90 ms packet wait and 34.95 ms extra system CPU
through second demand bound two parts of the opportunity. The
changes still need full state and cold comparisons on Blot2.

## Reproduce

Start with `lane.c` and `measure.py` from the
[relocation-directory experiment](../relocation-directory/README.md#reproduce).
Set `experiment` to this report directory and `tmp` to scratch.
Use Clang 23.1.5 and the recorded frozen source paths. The utility
module is `2026-11-30/parallel-typechecking/native-live-ownership/measure.py`
relative to the bench results directory.

```sh
python3 "$experiment/origin.py" "$tmp/lane.c" "$tmp/origins.c"
python3 "$experiment/unique.py" "$tmp/origins.c" "$tmp/unique.c"
python3 "$experiment/differences.py" "$tmp/unique.c" "$tmp/differences.c"
python3 "$experiment/mapped-types.py" "$tmp/differences.c" "$tmp/types.c"
python3 "$experiment/dependency-stage.py" "$tmp/types.c" "$tmp/dependencies.c"
python3 "$experiment/root-trace.py" "$tmp/dependencies.c" "$tmp/roots.c"
python3 "$experiment/payload-root.py" "$tmp/roots.c" "$tmp/payload-root.c"
python3 "$experiment/payload-scope.py" "$tmp/payload-root.c" "$tmp/payload-scope.c"
python3 "$experiment/payload-carry.py" "$tmp/payload-scope.c" "$tmp/payload-carry.c"
python3 "$experiment/payload-install.py" "$tmp/payload-carry.c" "$tmp/payload-install.c"
python3 "$experiment/pack.py" "$tmp/payload-install.c" "$tmp/payload-pack.c"
python3 "$experiment/pack.py" "$tmp/unique.c" "$tmp/packed.c"
python3 "$experiment/runner.py" "$tmp/measure.py" "$tmp/measure-early.py"
for source in origins unique differences types dependencies roots \
    payload-root payload-scope payload-carry payload-pack packed; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

For the exact early audit and install, generated C digests start
with `3a4a6c451026` and `8030d911e0df`. The executables start
with `77be52544d69` and `fefbea77b4af`. The earlier packing
executable starts with `bc2c16805c96`.

Run `measure-early.py COMPILER ENTRY STDLIB UTIL REPORT` pinned
to CPUs 0–7. Use `--freeze` for all trials and matched runs.

- To diagnose 10092, start with `--launch 10092 --only trial`.
  Add `--pooled-operation-keys`, then `--omit-empty-events`,
  then `--early-mapped-declarations --early-type-declarations`
  as each transformation becomes available. The retained origin
  traces also enable `--early-origin --structural-keys --instance-aliases`.
  The symbol-length diagnostic is in `goosew-differences`.
- To collect dependency lists with `goosew-dependencies`, use
  `--early-origin` and `--dump-dependencies` with a fresh directory.
  Read the snapshots with the previous `independent-checkpoints/dependencies.py`
  utility. The root trace uses the same flags without `--dump-dependencies`.
- To test the forwarded payload root use `--launch 9721 --only trial
  --early-origin --payload-first-root` and the same early matching flags
  with `goosew-payload-root`, `goosew-payload-scope`, or `goosew-payload-carry`.
  For installed runs use `goosew-payload-pack`. Omit `--only trial`
  and `--early-origin`, and add `--stream-pack both --rounds 0
  --plain-output` for the six output checks and two audits.
  For the rejection use `--only install --payload-root-miss
  --plain-output` without the parallel encoding flag.
- For the packing proof use `goosew-packed --launch 9854
  --omit-empty-events --stream-pack both`. Run `--only trial`
  and `--only audit-second` separately for the ordered comparisons.
  For the full output matrix use `--compare-stream-pack --rounds 0
  --plain-output` in place of `--stream-pack both`.
- For matched timings add `--compare-stream-pack --no-proof` and
  use `--profile-parts --rounds 9` or `--plain-output --rounds 13`.
  Run `analyze.py REPORT SUMMARY` for paired results.
