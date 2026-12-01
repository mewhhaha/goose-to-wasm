# Check Blot2's collectBatch before the ordered call

The existing early checker process can publish the complete effect
summary for `collectBatch` ahead of both main workers. The `prepare`
worker skips the group and the coordinator compares the receipt
against the `complete` worker before accepting `prepare`. The
isolated check saves receiver work and slows cold compilation in
the matched comparison.

## Choose a group and verify its ownership

The previous [specialization receipts](../keyed-sibling-bodies/README.md)
displaced individual decoder bodies. The live checker tapes retain
each body’s allocation frame, its resolved calls, and its need edges.
The new recorder dumps those records when the workers seal their
tapes. Those records identify `collectBatch` (450156) as nearly all
of the receiver's time in `runProjectChecks` (450332). Each interval
below is the range across three traces. Times include nested checks.

| Body in `prepare` | Time | Timed body entries | Matched inside the corresponding `complete` body |
| --- | ---: | ---: | ---: |
| `runProjectChecks` | 13.0–13.9 ms | 250 | 250 |
| `answerBatch` | 0.70–0.75 ms | 9 | 9 |
| `checkBatchLocally` | 0.09 ms | 1 | 1 |
| `collectBatch` | 12.0–12.9 ms | 237 | 237 |

Inside `collectBatch`, 277 resolved calls target 234 function IDs
checked within the group. Another 34 calls target nine bodies
checked earlier in `prepare`. The other 764 calls target 82 IDs
from the shared launch prefix. Those classifications describe
the observed owner and allocation order. They do not enumerate
all reads of mutable checker state.
[Trace summary](group-1.json) · [Raw dependency tapes](tapes.tar.gz)

## Validate the early result

The early process already publishes three root inputs. After those
offers it checks one additional body in its private snapshot and
uses the existing checker effect format to publish it. The first
read-only probes returned exactly the donor's 1,742 words for
`get` and 1,777 for `collectBatch`, 37.2 and 36.0 ms before
receiver demand respectively. The packet format rejects an effect
root in the larger `runProjectChecks` body, so that probe stays in
ordinary checking. The outer body covers less than 2 ms of extra
receiver work beyond `collectBatch` in the traced runs.
[Decoder shadow](early-get.log.gz) · [Collection shadow](early-collect.log.gz) ·
[Outer body rejection](early-project.log.gz)

When the ordinary sibling receipt is late, the receiver can use
the early receipt through the same signature, flags, and effect
guards. The coordinator accepts the third checkpoint only after
comparing the early words with the `complete` receipt. The
`complete` checkpoint already supplies the donor's checked bodies
and their canonical IDs.

All 24 Wasm64 and checked IR comparisons match the reference at
1, 4 and 8 jobs. Each of the six `collectBatch` candidates applies
441 effects and installs all three checkpoints. The early result
arrives 31–55 ms ahead of the receiver's call in these runs.

The two terminal audits, one for each admitted group, compare
1,607,143 node rows, 113,751 symbol rows, ordered specializations,
and 37 other checker-state table comparisons. The node, symbol
and specialization order match. Thirty-four of the 37 tables
match byte for byte. The previous scratch flow row and two
unused index tails account for the differences. Both audits
exit with SIGABRT after recording their comparison.

A forced certificate rejection retains the first two checkpoints
and runs ordinary `prepare`. Wasm at eight jobs and checked IR
at one job match, including all four warnings. The harness
marks these deliberate fallback rows as missing the third
worker install.
[Output proof](group-proof-summary.json) · [Ordered collection audit](audit-collect.log.gz) ·
[Ordered decoder audit](audit-get.log.gz) · [Forced Wasm fallback](apply-forced-fallback.json) ·
[Forced IR fallback](apply-forced-ir.json)

## Measure cold compilation

The 25-round comparison rotates four modes of the same Clang
23.1.5 executable on CPUs 0–7 of an AMD Ryzen 7 7800X3D. Each
fresh process emits direct Wasm64 at `-O0 --jobs 8` from frozen
Blot2 and stdlib without a build cache. All 100 runs match the
reference Wasm and warnings. The candidate uses `collectBatch`
in every round and retains the 19 prior reverse receipts. The
five keyed decoder sites are enabled in their own comparison arm.

| Mode | Cold median | `prepare` check median | Packet arrival relative to demand |
| --- | ---: | ---: | ---: |
| Ordinary checker | 1,463.6 ms | | |
| Three checkpoints with replay | 1,459.9 ms | 59.3 ms | 6.3 ms early |
| Replay plus keyed decoder receipts | 1,459.1 ms | 57.4 ms | 7.8 ms early |
| Replay plus early `collectBatch` | 1,473.3 ms | 50.4 ms | 22.1 ms early |

The receiver's check fell by **9.39 ms** at the paired median
against replay (−10.26 to −8.10 ms, faster in 25 of 25 rounds).
It fell by 7.03 ms versus keyed receipts. The early helper
takes 15.34 ms to check and encode the group at the median,
and its result leads receiver demand by 32.13 ms.

The candidate's paired cold time increases by **19.75 ms** versus
ordinary (95% resampled median interval +7.87 to +34.64 ms,
7 wins in 25). It increases by 9.11 ms against the keyed
baseline (−1.35 to +24.51 ms). The candidate adds 5.55 ms
to the coordinator through the first checkpoint at the paired
median versus replay. The first prefix's system CPU medians
are 16.67 and 20.66 ms. The copied snapshot and guard setup
stays near 8.2 ms in both modes. The third join already had
its result waiting in the replay baseline.

In seven separately instrumented rounds, the candidate changes
pure checking by −6.84 ms versus ordinary (−14.77 to +3.08 ms)
and +5.16 ms versus keyed receipts (+1.45 to +6.74 ms). The
three joins together take 29.8–30.0 ms across all three
worker modes at their respective medians. Opening another
earlier route for this receiver alone does little for the
coordinator's critical path.
[Cold summary](group-cold-summary.json) · [Cold timings](group-cold.json) ·
[Phase summary](group-phases-summary.json) · [Phase trace](group-phases.log.gz)

## Isolate the cost of the live launch snapshot

A separate nine-round control keeps the early helper alive for
15.36 ms at the median after its normal inputs are published.
It performs no additional checking. Replay, the real early check,
and the held helper use the same Clang executable with prefix
tracing enabled. All 27 runs retain the three accepted checkpoints
and match the Wasm and warning hashes.

| Compared with replay | Real early check | Idle helper held open |
| --- | ---: | ---: |
| Coordinator through the first checkpoint, paired | +6.52 ms | +6.75 ms |
| Ordered predecessor segment, paired | +4.52 ms | +3.94 ms |

The held helper reproduces the first-checkpoint delay without
computing the extra result. The ordered predecessor interval
accounts for most of it. That implicates the retained launch
snapshot. This probe does not attribute costs to individual
pages or show a cold improvement.
[Held-helper summary](group-hold-summary.json) · [Prefix trace](group-hold.log.gz)

The compiler with experimental flags disabled also matches
all 10,061 usual output and diagnostic comparisons against
the preceding compiler. [Ordinary equivalence](ordinary-equivalence.json)

## Where to move work next

The smallest useful test is to remove shared writable launch
pages from the helper before its optional body work. The
held-process control places about 6–7 ms on the first-checkpoint
path in this configuration. The existing
[arena backing](../arena-backing/README.md) provides one way
to isolate those pages, at the cost of additional mappings and
potential effects on subsequent lifetime analysis. Reclaiming
that entire delay would still leave the extra receiver result
arriving at a join that was already ready.

A larger redesign would let a producer check one closure in its
own writable arena and assign canonical IDs once during ordered
commit. The next target is owner-local checking that feeds one
of the first two joins. A useful experiment has to remove an
ordered check or reduce its join cost. The three joins currently
take about 30 ms together in the traced runs, with roughly 10 ms
at the first join. The achievable saving depends on how much
mapping and validation the checker can perform against immutable
inputs before the coordinator reaches that call.

## Reproduce

Use the [frozen inputs and keyed sibling compiler](../keyed-sibling-bodies/README.md#reproduce).
The input C SHA-256 begins with `5cbc44019079`. Set `experiment`
to this report directory and `tmp` to scratch.

```sh
python3 "$experiment/trace-groups.py" "$tmp/keyed.c" "$tmp/trace.c"
python3 "$experiment/probe-early.py" "$tmp/keyed.c" "$tmp/probe.c"
python3 "$experiment/accept-early.py" "$tmp/probe.c" "$tmp/accept.c"
python3 "$experiment/early-runner.py" "$tmp/keyed-measure.py" "$tmp/group-measure.py"
for source in trace probe accept; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

The generated C hashes begin with `8cc076bc53d3`, `1573d329db19`,
and `9019363abafa`. The Clang 23.1.5 binary hashes begin with
`2e54c1d0de01`, `bd86fa6b9baa`, and `e6c5140c4b99`.

Keep the preceding comparison's guard plan and replay selections.
Use `goosew-accept` with `group-measure.py`, set
`--sibling-peers 565106,565615,776094` and add
`--compare-early-group 450156`. Use `--rounds 25 --no-proof` for
cold timing, `--rounds 7 --no-proof --phase-stats --merge-profile`
for attribution, and `--rounds 0` for the output matrix. Run
`measure-groups.py ../batched-replay/batch-evaluate.py REPORT SUMMARY`
on each report and its adjacent compressed log.

For a single trace, use the preceding experiment's `--only install
--reverse-replay install` invocation with the 19-receipt plan and
omit the keyed sibling tokens and comparison options.

- Run `goosew-trace` with `GOOSE_GROUP_TRACE=PREFIX` and add
  `--reverse-body-trace`. Run `classify.py
  ../body-replay/replay-candidates.py REPORT.log.gz PREFIX OUTPUT`.
  The archived TSV tapes can also be extracted from `tapes.tar.gz`.
- For the initial result-only probes, use `goosew-probe` with
  `GOOSE_GROUP_EARLY_CHECK` set to 325700, 450156, or 450332
  and `--sibling-peers 565106,565615,776094,776384`.
- For actual installation, use `goosew-accept` with the selected
  function, `GOOSE_GROUP_EARLY_INSTALL=1`, and the default three
  peer tokens above. Add `--three-audit-prepare` for the ordered
  audit or `GOOSE_GROUP_EARLY_REJECT=1` for the forced fallback.
- For the held-process control, apply `hold-probe.py` to
  `accept.c` and `hold-runner.py` to `group-measure.py`.
  Build the new C with the same compiler and flags and add
  `--rounds 9 --no-proof --serial-spans --prefix-trace
  --group-hold-us 15300` to the comparison. Use the same
  analysis command on its report.
