# Check a Blot2 root producer before its ordered checkpoint

The `complete` and `prepare` workers can now take a four-row
root list from a small checker invocation at the common launch.
The early process checks the actual Blot2 function
`revision_inputs.init` in a private snapshot. It sends only the
root list and exits. Both consumers compare the list and any
deferred scope checks against the live `initOpen` worker before
publishing either checkpoint. The coordinator retains the
existing ordered root and specialization checks at installation.
The [previous callee summaries](../codec-receipts/README.md)
stay enabled in both parallel configurations.

## Find the dependent operations

Three traces put the first unmasked read of the four-row list
25–101 µs after the receiver finished taking the list. Four earlier
reads in `valid` use the masked version. Moving the receive point
would expose at most about 0.1 ms in these samples.
[First trace](demand-1.log.gz) · [Second trace](demand-2.log.gz) ·
[Third trace](demand-3.log.gz)

The first demand for the 38-row prefix from `complete` is a
`check_copy_roots` call. In a separate variant, `prepare` copied
the future list's reserved head into two empty expressions and
deferred the wait until another operation inspected the rows.
It installed all checkpoints and matched checked IR. The delay
between the first deferred copy and the actual read was 13.4 µs.
This moved little work ahead of the same dependency.
[Prefix operations](prefix-ops.log.gz) · [Deferred copy](lazy-first.log.gz)

The isolated `init` probe took 0.40–0.44 ms of checking and
completed 24.1–26.7 ms before the existing publication in three
traced runs. It produced all four rows in order with stable IDs
and no diagnostics. This supported trying a live prelude alongside
the existing checkpoint workers.
[First producer trace](producer-1.log.gz) ·
[Second producer trace](producer-2.log.gz) ·
[Third producer trace](producer-3.log.gz)

## Certify the result

The first available list wins a shared notification. When the
early checker cannot supply a valid list, the existing publisher
delivers the input. When consumers take the early list, they
preserve the existing insertion order and scope masking. They
verify that the live list has the same stable root IDs, kinds,
and order, then check the recorded scope witnesses before
encoding or publishing their packets.

Both workers certified the input and installed all three
checkpoints in a checked-IR run. In a forced wrong-kind run,
the existing scoped replay rejected the result before the second
install. The ordinary fallback returned the expected IR and
warning hashes. The terminal ordered audit reproduced all
1,607,143 nodes and 113,751 symbols, including specialization
order. It matched 34 audited tables and reproduced the three
existing scratch or empty-index differences.
[Successful install](early-certified.log.gz) ·
[Forced fallback](early-miss.log.gz) · [Ordered audit](early-audit.log.gz)

The prototype uses the frozen workload's function and symbol IDs.
In ordinary mode the candidate matches the previous compiler on
all 10,061 corpus output and diagnostic comparisons.
[Ordinary-mode equivalence](ordinary-equivalence.json)

## Cold direct Wasm64 timings

The 23 rotating rounds use one native executable, Clang 23.1.5,
CPUs 0–7, frozen Blot2 and stdlib, and uncached direct Wasm64
`-O0 --jobs 8`. All parallel runs installed all checkpoints.
The early-input arm certified both consumers in every timed and
proof run. All 18 proof rows match checked IR, Wasm, and warnings
at 1, 4 and 8 jobs.

| Arm | Wall median | Paired change vs ordinary | Wins of 23 | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 1,702 ms | | | |
| Previous parallel pipeline | 1,699 ms | −30.1 ms | 14 | −98.0 to +7.1 ms |
| Parallel pipeline with early input | 1,625 ms | −7.7 ms | 14 | −70.2 to +21.9 ms |

The paired change against the previous pipeline is −13.6 ms
with a resampled interval of −74.1 to +44.0 ms. Cold speedup
is still unproven. Absolute medians and paired deltas answer
different questions in this series because the host varied
within rounds.
[Cold timing and proof](early-plain-summary.json) ·
[Raw timings](early-plain.json.gz) · [Raw trace](early-plain.log.gz)

| Median over the same plain runs | Previous pipeline | Early input |
| --- | ---: | ---: |
| Slower of the two `initOpen` receives | 10.10 ms | 0.02 ms |
| `prepare` wait for the next root copy | <0.01 ms | 8.55 ms |
| `prepare` wait for the 38-row prefix | 14.32 ms | 15.81 ms |
| `complete` packet relative to demand | 8.63 ms late | 5.37 ms late |
| `prepare` packet relative to demand | 1.54 ms early | 2.80 ms early |

The early checker spent a median 0.43 ms checking its single
producer. It started about 1.51 ms after its fork was requested
and finished about 24 ms before the live publication. The final
packet was ready at demand in 22 of 23 runs, compared with 18
of 23. A separate nine-round phase series moved the wait to
the same copy, but reported +18.1 ms of paired pure checking
against the previous pipeline. CPU pressure was uneven and the
resampled interval on that phase spans −2.5 to +158.4 ms.
[Cold wait timings](early-plain-inputs.json) ·
[Phase comparison](early-phases-summary.json) ·
[Phase wait timings](early-phases-inputs.json)

The elapsed dependency has moved along a chain of three
root lists. A short-term experiment could feed the three-row
copy from the same early worker and compare it with the
`complete` result before publication. The measured 8.55 ms
copy wait is its local ceiling. The longer prefix wait will
absorb some of that unless more checking can move before its
first content read.

A larger redesign can schedule the checker by the root and
specialization versions each body needs. It would keep bodies
with unresolved input versions off the ready queue and commit
checked results in ordinary allocation order. This would require
local row identities, explicit read sets and a cheaper body join,
but could move work across all three dependencies and apply
to larger ordered groups such as `dispatch`. No speedup for
that design has been measured.

## Reproduce

Start with `route.c` and `measure.py` from the exact
[codec receipt build](../codec-receipts/README.md#reproduce).
Use `experiment` for this directory and `tmp` for scratch.

```sh
python3 "$experiment/early-producer.py" "$tmp/route.c" "$tmp/producer.c"
python3 "$experiment/early-inputs.py" "$tmp/producer.c" "$tmp/early-inputs.c"
patch -s -o "$tmp/early-measure.py" "$tmp/measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/early-inputs.c" -lm -ldl -pthread -o "$tmp/goosew-early"
```

The generated source SHA-256 starts with `994ab7f997f3` and the
candidate executable with `9d8e56483831`. Use the same frozen inputs,
CPU affinity and flags as the codec receipt benchmark, including
`--join-plan parallel`. Replace its comparison selector with
`--compare-early-root --sibling-peers 565106,565615 --rounds 23`.
For phase timings omit `--plain-output` and use
`--rounds 9 --no-proof`. Run the codec receipt analyzer for the
matched deltas and `inputs.py` for the wait and certificate summary.

- Use `--only install --early-root-input --output-kind ir` for
  the positive smoke run. Add `--early-root-miss` for the forced
  fallback, or use `--three-audit-prepare` in place of
  `--output-kind ir` for the ordered audit.
- For the isolated producer diagnostic, use `early-producer.py
  --probe-only` on `route.c` and patch the runner with
  `probe-runner.patch`. Select `--only install --output-kind ir
  --prepare-root-trace` with both sibling tokens.
- For demand attribution, apply `trace-root-demand.py` to
  `route.c` and use `trace-runner.patch` with the same diagnostic
  flags. Apply `trace-prefix-operations.py` after the demand source
  transform to identify the first waiting operation.
- For deferred copies, apply `lazy-prefix.py` to `route.c`, use
  `lazy-runner.patch` and select `--only install --output-kind ir
  --lazy-prepare-copies` with both sibling tokens.
