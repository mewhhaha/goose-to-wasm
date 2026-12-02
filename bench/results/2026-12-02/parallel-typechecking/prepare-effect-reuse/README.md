# Reuse Blot2 project checks with foreign effect roots

The fourth checker worker can now reuse `checkProjectMode` from
`complete` after seeding its two declarations. The larger receipt saves
6.04 ms of `prepare` worker checking at the paired median and reduces
its packet from 12.17 MB to 11.21 MB. The fourth packet still reaches
demand late and projects 28 extra specializations. The matched cold
compile remains slower than ordered checking.

## Trace and resolve the roots

The [earlier receipt trial](../prepare-reuse/README.md) found four
structurally matched project functions and a set of inherited functions
that finish before the fourth worker needs them. Eight of the declined
functions share the same 120 unsupported effect roots. All 120 carry
effect kind 2, the mutating-borrow check. Of these, 118 are inherited
local symbols with shared IDs. The other two are the declarations
already resolved when the worker imports the earlier summaries.
The [root trace](effect-trace.log.gz) records the source declaration,
slot, type, flags, and owner of each.

The expanded receipt validates inherited local symbols against those
fields and maps the two later symbols through the previously validated
declarations. It keeps existing handling for inherited globals and
function parameters. The receiver checks the identities, permitted
function flags, and any preexisting effect prefix before appending
through the ordinary checker functions.

With those roots available, the worker can take a 755-effect receipt
at token 774568. The enclosing `checkProjectMode` has 769 effects and
two return roots. The original shape check rejects that return-root
list. The second arm serializes both rows in order and validates any
existing prefix. It keeps the other shape checks and uses the ordinary
routine to append return roots. The receiver installs
`checkProjectMode` from token 774401 instead of descending to the
smaller receipt. These are speculative worker-local installs. The
coordinator retains the specialization and state checks before
publication.
[Receipt implementation](receipt.c) · [Receipt generators](receipt.py) ·
[Expanded receipt trace](effect-return.log.gz).

## Measure the frozen input

All 36 processes used the same Clang 23.1.5 `-O2` binary and frozen
Blot2 and stdlib inputs on CPUs 0–7 of the Ryzen 7 7800X3D. They emit
uncached direct Wasm64 `-O0` with eight jobs. The four modes rotate
over nine rounds. No Wasm runtime is involved.

| Mode | Wall median | Prepare checking median | Packet arrives after demand | Prepare packet bytes |
| --- | ---: | ---: | ---: | ---: |
| Ordered checker | 1,501.42 ms | | | |
| Previous gated receipts | 1,598.93 ms | 124.31 ms | 34.42 ms | 12,171,597 |
| Wider effect roots | 1,573.86 ms | 117.83 ms | 25.25 ms | 11,245,504 |
| Wider effects and two return roots | 1,578.98 ms | 117.15 ms | 27.15 ms | 11,214,495 |

The effect-only arm saves 5.56 ms of checking against the same-binary
receipt control, with a resampled interval from 2.90 to 9.76 ms saved.
The arm with return roots saves 6.04 ms, with 3.25 to 10.07 ms saved.
Checking both arms against each other gives a paired median of 0.37 ms
saved and an interval crossing zero. Each expanded arm reuses its
target in nine of nine rounds. The broadest arm is 68.92 ms slower
than the ordered checker at the paired wall median, with a resampled
interval of 49.64 to 103.04 ms slower.
[Timing data](effect-pairs.json) · [Timing summary](timing-summary.json).

The coordinator still projects 3,355 specializations, whereas the
ordered return reaches 3,327. The same 14 prior candidates remain
among 342 unmapped rows. Reusing the enclosing body shrinks the
payload but leaves the specialization discrepancy intact. The ordered
shadow records a mismatch in 32 checker-state tables and stops at the
publication assertion. The guarded builds preserve all three earlier
installs and the exact checked IR, Wasm, and warning bytes at 1, 4,
and 8 jobs. Each of the six builds also records the 769-effect and
two-return-root reuse before the fourth packet is declined.
[Ordered shadow](effect-order.log.gz) · [Fallback proof](proof.json).

Tracing the first specialization creation that differs from the
ordered run is the smaller follow-up. The 14 prior candidates can
account for at most half the row-count gap and still require an
order check. A larger design would give each resumable body slice
a shared specialization ledger with coordinator-assigned IDs and
a dependency list. That would move deduplication ahead of the body
check and reduce the state copied at the join. It changes how the
checker creates and publishes specializations. The speed and cost
of coordinating those requests remain unmeasured.

The [specialization follow-up](../dispatch-specializations/README.md)
pairs the repeated sort tree and installs all four results.

## Reproduce

Build the [previous trace variants](../prepare-reuse/README.md#reproduce)
and use the same `lookup-reported.c`, `measure-reuse.py`, frozen inputs,
and launch wrapper. With `probe` pointing to this report and `tmp` to
scratch, run

```sh
python3 "$probe/trace.py" "$tmp/lookup-reported.c" "$tmp/effects-trace.c"
python3 "$probe/receipt.py" "$tmp/effects-trace.c" "$probe/receipt.c" "$tmp/effects-return.c"
python3 "$probe/measure.py" "$tmp/measure-reuse.py" "$tmp/measure-effects.py"
for source in effects-trace effects-return; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated trace and returns C digests begin with `98547b5cc4b7`
and `d6b8a21e2bc7`. The binary digests begin with `30c71864a87e` and
`6026213abec5`.

Select the `both` row of the previous [cohort list](../prepare-reuse/cohorts.tsv).
Set `GOOSE_DISPATCH_PREPARE_FRONTIER=1` and `GOOSE_DISPATCH_GATE_REUSE=1`.
Pass the list as `--sibling-peers` and `--sibling-body-tokens`, with
`--sibling-body-mode install --plain-output`.

- For the original root census, select the trace executable and enable
  `GOOSE_DISPATCH_TRACE_EFFECT_ROOTS=1`. Run `--only install`.
- For the expanded receipt trace, use the returns executable and set
  `GOOSE_DISPATCH_EFFECT_RECEIPT=1`, `GOOSE_DISPATCH_RETURN_RECEIPT=1`,
  `GOOSE_DISPATCH_TRACE_EFFECT_ROOTS=1`, and `GOOSE_PREPARE_SPEC_TRACE=1`.
- For paired timing, point `GOOSE_DISPATCH_RUNNER` to the extended runner
  and run `--compare-prepare-reuse --rounds 9 --no-proof`. The timing
  runner selects the receipt switches per arm. Pass the JSON and the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py)
  to `analyze.py`.

- For the fallback proof, use the returns executable with both receipt
  switches. Generate `effect-proof-JOBS-KIND` with `--only install
  --only-jobs JOBS --output-kind KIND` for jobs 1, 4, and 8 and output
  kinds `ir` and `wasm`. Pass the output directory to `proof.py`.
- For the ordered shadow, add `GOOSE_PREPARE_SPEC_TRACE=1`,
  `GOOSE_NATIVE_PREPARE_ORIGINS=1`, and `--three-audit-prepare` to an
  eight-job Wasm run. The state assertion records the fourth-packet
  divergence before this diagnostic run terminates.
