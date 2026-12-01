# Live checker inputs from complete to prepare

The `prepare` worker checked Blot2 using two root lists transferred
from a concurrent `complete` checker. It previously used values taken
from an ordered trace. The deferred form preserved the ordered row
mapping and made the `prepare` packet early in 8 of 9 cold runs.
Neither live form showed a repeatable cold speedup over ordinary
checking.

## What the workers exchange

The experiment keeps the existing `initOpen` and `prepare` installations
and lets the coordinator run `complete` in order. A third process starts
`complete` from the worker image, receives the same `initOpen` input
through a separate signal, and writes the two lists to shared memory.
Each receipt carries root values with stable symbol IDs. The consumer
allocates its own row IDs. The donor exits after publishing the lists.
This duplicates `complete` while isolating the cost of the new dependency.

- Symbol 4817 supplies the three-row view used by the two copies in
  the earlier checker body. The separate `prepare` flow still checks
  the early producer for its local root list and aliases the transferred
  copy to the coordinator's version at the join.
- Symbol 3312 starts with 19 rows. The donor traverses the actual
  checker list back to that launch head and publishes 38 additions in
  write order. The eager consumer waits when entering body
  `877958`. The deferred consumer reserves the same 38 row IDs there.
  Its first read requiring the new version is in body `1362494`.
  Earlier scopes that require the 19-row list retain their existing
  view. The join compares the received ordering with the coordinator's.

The symbol selection, row counts, and old-version scopes are pinned to
this Blot2 workload. The trace of the standalone `complete` worker placed
the two publications at 19.4 and 60.0 ms into checking. The final
38-row list finished 6.3 ms before return. The standalone `prepare`
trace reached its first addition to that list 44.2 ms into checking.
[Complete trace](complete-trace.log.gz) · [Prepare trace](prepare-trace.log.gz)

## Matched cold results

Frozen Blot2 and stdlib from the
[previous continuation experiment](../complete-prepare-continuation/README.md).
Clang 23.1.5 built all arms into one native executable. Each round
rotated the arm order. Runs were uncached, on CPUs 0–7, using
`--jobs 8 -O0` and direct Wasm64 emission. Packet timing is the
signed interval from canonical demand to the final packet becoming
available. Negative values mean the coordinator already had the packet.

| Second checkpoint input | Prefix wait, median | Packet vs. demand, median | Ready at demand | Cold paired change vs. ordinary |
| --- | ---: | ---: | ---: | ---: |
| Frozen input values | — | −17.3 ms | 9/9 | +62.9 ms |
| Live, wait at call | 30.8 ms | +13.5 ms | 0/9 | +61.5 ms |
| Live, wait at first use | 11.8 ms | −6.5 ms | 8/9 | +103.7 ms |

The 4817 receipt arrived about 1 ms ahead of its first use. Acquiring
it took a median 2 µs in each live arm. The 3312 receipt was available
53.4 ms into donor checking at the deferred-arm median. The paired
cold interval for that arm spans +33.7 to +202.5 ms by resampling.
Cold wall time varied substantially across pairs.
[Runs](paired.json.gz) · [Traces](paired.log.gz) · [Summary](summary.json)

Seven further rounds with phase timings showed +17.6 ms median paired
pure-check overhead for deferred inputs against ordinary (+10.4 ms for
frozen inputs). The deferred cold delta was +33.9 ms, with a resampling
interval of −24.0 to +65.6 ms. Lifetime deltas varied across pairs.
[Phase runs](phased.json.gz) · [Phase summary](phased-summary.json)

## Correctness

All 24 combinations of arm, worker count (1, 4 and 8) and output
format (Wasm64 and checked IR) matched the frozen hashes and warnings.
All three worker arms installed both checker checkpoints in the proof
runs. The deferred ordered audit reproduced the existing comparison.
Nodes, symbols, ordered specializations and root lists match. The
audit reported 34 exact tables of 37, with two lengths differing by
empty index tails and one scratch row differing. The audit command
stops after the comparison by design.
[Output proof](summary.json) · [Ordered audit](audit.log.gz)

## Implications

Publishing the lists from the existing `complete` worker could remove
the duplicate checker run. The coordinator spent 51.3 ms in ordered
`complete` in the traced `prepare` run. Replacing it would also bring
`prepare` demand forward. The measured 5–7 ms median deadline margin
for deferred inputs is the room available before that application
starts waiting. A three-checkpoint trial needs to time both installs
against the new demand before attributing any of the 51.3 ms to a
speedup.

A larger change is to schedule smaller typed regions using versions of
the state they read. For this boundary, a root write that only checks for
a duplicate could record an addition while its input list is in
flight. A full-list read would then need the published version and
the local additions in order. That requires auditing every read and
write, and verifying the resulting IDs and diagnostics in ordered
state. The measured 11.8 ms median residual wait is the ceiling for
eliminating the remaining synchronization at this specific input.

## Reproduce

Start with the exact generated C and overlap runner from the
[continuation reproduction](../complete-prepare-continuation/README.md#reproduce).
The C input SHA-256 begins `2aad9efd129f`. With
`experiment` set to this directory and `tmp` to a scratch directory,
apply the two source transforms and the runner patch.

```sh
python3 "$experiment/receipts.py" complete-prepare-continuation/guard-delta.c "$tmp/receipts.c"
python3 "$experiment/defer.py" "$tmp/receipts.c" "$tmp/defer.c"
patch -s -o "$tmp/receipt-measure.py" complete-prepare-continuation/overlap-measure.py "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/defer.c" -lm -ldl -pthread -o "$tmp/goosew"
```

From the frozen workload's `live-native` directory, use
`launch-mirror/check.sh` with that binary, runner, and output JSON.
Use the inherited flags below and the previous experiment's
`guarded.txt` as `guarded`.

```sh
bash launch-mirror/check.sh "$tmp/goosew" "$tmp/receipt-measure.py" "$tmp/paired.json" \
    --launch 9854 --index-bounds --early-ownership --stream-call 1035240 \
    --stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys \
    --capture-owner-spans --mapped-declarations --plain-output \
    --prepare-root-mode early --prepare-root-prefix --prepare-body-roots body-root-versions/bodies.txt \
    --prepare-copy-root --prepare-install --compare-live-inputs \
    --dual-hybrid-plan "$guarded" --mirror-guards --mirror-pages --shard-mirror-copy --rounds 9
python3 "$experiment/analyze.py" "$tmp/paired.json" "$tmp/summary.json"
```

Omit `--plain-output` and use `--rounds 7 --no-proof` for phase timing.
For the audit, replace `--prepare-install --compare-live-inputs --rounds 9`
with `--only audit-second --prepare-origins --prepare-differences
--deferred-prepare-prefix --dump-dependencies DIR`. The frozen-input
trace uses `--prepare-root-trace`; for the `complete` trace, retain
the prior experiment's target and overlap settings.
