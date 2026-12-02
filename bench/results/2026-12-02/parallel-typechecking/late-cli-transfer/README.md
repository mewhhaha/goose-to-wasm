# Stage live Blot2 CLI worker rows at ordered demand

The worker now publishes live checked rows, and the coordinator can
stage them into its ID space. The native audit compares all 29,085
appended nodes and 22,050 edits to existing nodes against the
ordinary check. The original CLI body still runs. This test exercises
the node transfer and measures its deadline before making it part of
a full checker-state commit.

## Publish from the real worker

The [previous shadow replay](../late-cli-context/README.md) identified
the correspondence between worker and coordinator allocations. The
layout file for this experiment contains row coordinates, ID ranges,
and field masks. It contains no checked row values. For inherited
fields, the receiver accepts the projected value if it already agrees
with the entry row. Otherwise the projected old value must agree
before staging the write. A late packet or an entry mismatch leaves
the ordinary check in control.

The first version sends whole before and after rows for edits to
existing nodes. The compact version sends only the changed fields,
reducing the packet from 4,860,256 to 2,778,464 bytes. The raw version
also sends the appended nodes in runs without translating them on
the worker. It relocates the fields on the coordinator using the
reference kinds observed in the layout capture.

The first whole-row packet missed five eight-job and four four-job
smoke runs. In the one-job IR run it arrived in time and matched both
node ranges. The compact and raw audits use a bounded diagnostic wait
when needed. Those runs check bytes and are excluded from timing.
[Layout generator](layout.py) · [Native probe](transfer.c) ·
[Compact packet](compact.py) · [Raw packet](raw.py).

## Cold timing and correctness

Two initial timing series used the earlier `--compare-explain`
schedule, which can publish a different `prepare` prefix. The
original layout expected 1,356,141 nodes at worker entry. A capture
under the earlier schedule had 1,305,668. The whole-row test rejected
all seven packets at the entry guard. A compact build using the new
capture staged once in nine attempts. The other attempts rejected the
entry layout. One run also failed the diagnostic stream comparison
because a numeric trace continuation was interleaved with a native
record, with the expected Wasm and the same four warning messages.
These attempted timings are kept as evidence of the rejected
configuration. The subsequent comparisons use the same fixed layout
as the output audits.
[Whole-row guard results](cli-transfer-timing.log.gz) ·
[Rejected paired schedule](cli-compact-timing.log.gz).

| Variant | Worker entry capture | Publication after checking | Staged without a wait | Receiver stage when ready |
| --- | ---: | ---: | ---: | ---: |
| Compact, relocated by worker | 0.61 ms | 1.73 ms | 1 of 9 | 1.04 ms |
| Compact, raw worker rows | 0.52 ms | 1.26 ms | 2 of 9 | 2.70 ms |

The times are medians within each nine-round series. The receiver
stage measures the one compact or two raw rounds that acquired
a packet. The two versions were measured separately. Moving
relocation to the coordinator lowered the worker's publication
median by about 0.46 ms and increased the time on the receiver.
Most packets still arrived too late for the first poll.

The compact transfer finished **0.56 ms slower** than its four
checkpoints control and **1.50 ms slower** than its receipt-only
control at the paired wall medians. The raw transfer finished
**7.17 ms slower** than its four checkpoints control and
**1.79 ms slower** than its receipt-only control. All 54 timed builds
reproduced the pinned Wasm and warning bytes. The ordinary CLI
body still ran in these measurements.

The compact and raw output audits both staged the exact 51,135
node rows at one, four, and eight jobs. Checked IR at one job and
Wasm at four and eight jobs matched the pinned outputs and warnings.
[Compact timed runs](cli-compact-stable.json) ·
[Raw timed runs](cli-raw-stable.json) · [Proof and timing summary](summary.json).

The direct Wasm64 `-O0` timed runs use eight jobs, the same
Clang 23.1.5 executable within each comparison, frozen Blot2 and
stdlib, CPUs 0–7 of the Ryzen 7 7800X3D, and fresh compiler processes.
There is no compiler cache or Wasm runtime. The timed arms retain
the four previously installed checkpoints. The receipt-only arm also
runs the CLI worker and supplies its usual dependency receipts.
The transfer arm adds publication and staging of the live rows.

## State still needed for a live commit

A scalar capture confirms that the ordered type-index length,
negative-extra count, identifier count, expansion charge, and flow
clock can be reconstructed from the projected worker result. The
effect hash must use its rebuilt live entry count. The two list
cursors, recent-effect memo entries, and scan stamps have corresponding
reset operations in the existing checkpoint installer. The remaining
work is to connect the other checker tables and restored caller
state to the same guarded commit. A node-only stage cannot replace
the ordinary check.
[Scalar comparison](cli-scalar-paired-state.json) · [Capture generator](scalars.py).

The incremental path is to pair the live row packet with the
already verified dependency, symbol, and index projections, then
measure an actual bypass with a late fallback. The prior 11.85 ms
ordered check is the gross ceiling for this call before installation
and contention. The time available to publish varies with the
`prepare` schedule. A larger change would make the worker's append
ranges directly publishable and give references stable identities
until the ordered commit. That would move less data and reduce the
need for a frozen layout. Its cold-build gain remains unmeasured.

## Reproduce

Generate `late-cli-context.c` and the eight-job capture
`cli-context-j8` from the [context experiment](../late-cli-context/README.md#reproduce).
Keep its frozen inputs, launcher, worker options, and affinity.

```sh
python3 "$probe/layout.py" "$tmp/cli-context-j8" "$tmp/late-cli-layout.h"
python3 "$probe/transfer.py" "$tmp/late-cli-context.c" "$probe/transfer.c" "$tmp/late-cli-transfer.c"
python3 "$probe/compact.py" "$tmp/late-cli-transfer.c" "$tmp/late-cli-layout.h" "$tmp/late-cli-compact.c"
python3 "$probe/layout.py" "$tmp/cli-context-j8" "$tmp/late-cli-layout-raw.h" --raw
python3 "$probe/raw.py" "$tmp/late-cli-compact.c" "$tmp/late-cli-raw.c"
python3 "$probe/runner.py" "$tmp/measure-late-initopen.py" "$tmp/measure-late-cli-transfer.py"
for source in late-cli-transfer late-cli-compact late-cli-raw; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-dispatch-$source"
done
```

The generated C hashes begin `e2fa81e92f58` for the whole-row variant,
`168ffccc349f` for compact, and `619b63d1f7e4` for raw. The executable
hashes begin `3c889f2f3ca0`, `b84027981586`, and `d2ff4f2091af`.
The two layout files begin `d064e2861db2` and `9b7b1a987f2d`.

For the proofs, use the context experiment's single-arm command and
add `GOOSE_FIRST_CLI_TRANSFER=audit` and
`GOOSE_FIRST_CLI_TRANSFER_WAIT=1`. Omit the wait for the whole-row
version. Compile checked IR at one job and direct Wasm64 at four and
eight jobs. For timing, use `--compare-late-cli-transfer
--stable-transfer-layout --pack-split --stream-snapshot file
--pair-image huge --member-dense --phase-stats --rounds 9 --no-proof`
with the same node-only plan and binding seed. Run `measure.py` on
the JSON reports beside their compressed traces.

To reproduce the scalar capture, generate `late-cli-scalars.c` from
`late-cli-context.c` with `scalars.py` and build it with the same
flags. Use the context export, then run `state.py` on the prefix.
The alternate layout capture uses one round of the earlier
`--compare-late-cli-transfer` schedule with
`--compare-node-image huge --compare-private-pages --compare-join-ahead
--compare-explain --compare-predecessor --compare-prepare-reuse`.
Exporting snapshots in that round is for layout discovery alone.
