# Reuse ordered predecessor bodies in the fourth Blot2 check

The coordinator now forwards its completed `lowerWithOrigins`
check to the `prepare` worker. The worker skips the duplicate body
and publishes its result 18.03 ms earlier at the paired median.
The four-worker cold build gains 32.91 ms against the previous
four-worker build. It remains 20.36 ms slower than ordered checking.
The ready-only path installs all four results and preserves checked
IR, specialization order, Wasm, and warnings.

## Find a body that covers the wait

The [previous result](../dispatch-specializations/README.md) measured
a 23 ms wait for the fourth packet. Three new traces add the
coordinator's predecessor body tape and compare the prepare events
with each of its upstream producers. The two workers that check
`initOpen` and `complete` account for about 7 ms and 20 ms of repeat
checking already finished when the receiver enters. The coordinator
predecessor accounts for 40.45–44.94 ms. These sets can overlap. After
deduplication and a model that advances demand by previously skipped
time, the three traces show 52.52–56.38 ms of candidate work before
transfer and validation. Each candidate still requires validation of
its live dependencies.
[Overlap data](estimate.json.gz) · [Trace generator](trace.py) · [Analysis](estimate.py).

The biggest predecessor opportunity is `lowerWithOrigins`, which
takes 38.03–42.41 ms in the fourth worker. The coordinator finishes
it 7.53–12.72 ms before the receiver enters. The receipt forwards
154 effects and 48 return roots, then the receiver checks their
identity and ordering using the existing summary decoder. An
unavailable or rejected summary leaves the ordinary worker check
in place.
[Predecessor route](predecessor.py) · [Transfer trace](predecessor-ready.log.gz).

## Preserve specialization order as demand advances

The receiver reaches `checkProjectMode` earlier after skipping
`lowerWithOrigins`. In one trace it arrives 0.35 ms before that
result is published and instead reuses the already completed
`checkProjectInto` receipt. Skipping and rechecking different bodies
changes the worker's specialization row numbers. The old fixed
row selection for the `std::sort` tree then leaves 28 extra rows.

The updated projection finds the unique worker alias of the
already matched coordinator root. It still checks the root
template, bindings, symbol and function identities, and matching
allocation tree before mapping its ranges. This admits the worker's
different sort pairs while preserving all 3,327 specialization
rows in order.
[Initial rejected projection](predecessor-shadow.log.gz) · [Alias and wait implementation](advance.py).

A second receiver variant lets the fourth worker wait up to
3 ms for the already requested `checkProjectMode` result. That
raises reuse of that particular body from six to eleven of
thirteen cold runs. It gives little further movement through
the ordered join and has a worse cold median. The ready-only
variant is the measured improvement.

Both variants pass six direct checks each at 1, 4 and 8 jobs.
Every check installs all four results and reproduces exact
checked IR, Wasm, and warnings. Separate ordered shadows cover
one run that uses the enclosing project receipt and one that
checks it locally. Both match all 1,607,143 node rows, 113,751
symbols and the specialization tables. The shadows differ
only in a variable scratch tag and empty index tails, with all
populated entries matching.
[Ready-only audit](advance-ready-shadow.log.gz) · [Bounded-wait audit](advance-shadow.log.gz) ·
[Proof and analysis](summary.json).

## Measure the real compile

The same Clang 23.1.5 `-O2` binary rotates all four modes over
13 rounds on CPUs 0–7 of the Ryzen 7 7800X3D. The inputs are
frozen Blot2 and stdlib. Each run emits uncached direct Wasm64
`-O0 --jobs 8`. All 52 runs reproduce the Wasm and warnings,
and all 39 worker builds install all four packets.

| Mode | Wall median | Paired wall change vs ordered | Prepare checking | Prepare packet after demand |
| --- | ---: | ---: | ---: | ---: |
| Ordered checker | 1,516.48 ms | | | |
| Previous four-worker schedule | 1,566.09 ms | +53.28 ms | 116.73 ms | 21.22 ms |
| Ready-only predecessor receipt | 1,540.77 ms | +20.36 ms | 98.22 ms | 3.66 ms |
| Predecessor receipt with bounded wait | 1,557.90 ms | +36.31 ms | 97.50 ms | 0.77 ms |

The ready-only paired wall reduction against the previous schedule
is 32.91 ms, with a resampled interval of 7.57 to 38.86 ms saved.
Its interval against the ordered checker is 17.01 to 30.60 ms
slower. The fourth packet shrinks from 11.21 MB to 8.62 MB.
[Cold rounds](advance-cold.json) · [Cold trace](advance-cold.log.gz).

In seven separate phase rounds, ready-only forwarding saves
23.10 ms of pure checking against the same four-worker control
at the paired median. The comparison with ordered checking is
+3.32 ms, with an interval of −4.38 to +5.88 ms. The median
fourth join now takes 13.80 ms, including 1.13 ms of packet
lateness, compared with 17.83 ms for the ordered body.
[Phase rounds](advance-phase.json) · [Phase trace](advance-phase.log.gz).

## Forward the second uniqueness check

After the first receipt, `uniqueness.explain` repeats part of the
uniqueness checker. Three fresh traces show 14.01–15.45 ms in that
body and a predecessor receipt available 34.61–37.73 ms before
entry. The first transfer carries a single effect. Its consumer
signature still has an unresolved result, so the declared-result
guard declines the receipt. The updated handoff validates the
shared signature ID, concrete void result, and empty return-root
list, then sets the result through the checker's ordinary type
index update.
[Ready-body analysis](after-estimate.json.gz) · [Initial transfer](explain-smoke.log.gz) ·
[Result inference](inferred.py).

With both receipts, the fourth worker skips the duplicate sort
tree altogether. The projection leaves all 3,327 specialization
rows in order without needing a mapping for that tree. Six installed
proof runs at 1, 4 and 8 jobs match checked IR, Wasm and warnings.
The ordered shadow again matches all checked nodes, symbols and
specializations, with the same scratch tag and empty syntax-index
tail differences.
[Ordered shadow](inferred-shadow.log.gz) · [Proof and analysis](summary.json).

In a separate 13-round comparison all 39 outputs and warnings
match and all 26 parallel builds install all four packets. The
second receipt cuts fourth-worker checking by 13.46 ms at the
paired median and shrinks the packet from 8.62 to 6.78 MB.
The result is ready **17.22 ms before demand** at the median,
and the join takes 12.59 ms. The paired wall change from adding
this receipt is +1.27 ms, with a resampled interval from −5.63
to +5.68 ms. It remains 32.85 ms slower than ordered checking
in this separate series. The earlier packet creates an interval
for adoption work to run ahead of demand.
[Cold rounds](inferred-cold.json) · [Cold trace](inferred-cold.log.gz).

The seven phase rounds report pure checking at +2.85 ms paired
against ordered checking, with an interval of −5.88 to +3.68 ms.
The median fourth join takes 12.98 ms while the ordered body
takes 17.27 ms. The caller therefore saves time at this join
even though the whole checker remains near parity.
[Phase rounds](inferred-phase.json) · [Phase trace](inferred-phase.log.gz).

A smaller experiment is to validate the ready ownership tape
and build relocation maps before demand. The 17 ms lead covers
the current 13 ms join at the arm medians. Coordinator writes
remain ordered, so the removable share is bounded by the
planning and validation work. A larger change is to publish
checked-body ranges into shared read-only storage with a common
specialization namespace. The two receipts eliminate duplicate
execution and over 4 MB of packet data on this workload.
Reducing the remaining launch and adoption costs requires
changing how the worker publishes typed state and how the
coordinator installs it. The gain from that change remains an
estimate.
[Early matching and follow-up measurements](../dispatch-join-ahead/README.md).

## Reproduce

Generate the [dispatch specialization variant](../dispatch-specializations/README.md#reproduce).
With `probe` pointing to this report and `tmp` to scratch, run

```sh
python3 "$probe/trace.py" "$tmp/projected.c" "$tmp/traced.c"
python3 "$probe/predecessor.py" "$tmp/traced.c" "$tmp/predecessor.c"
python3 "$probe/advance.py" "$tmp/predecessor.c" "$tmp/advance.c"
python3 "$probe/runner.py" "$tmp/measure-sort.py" "$tmp/measure-predecessor.py"
for source in traced predecessor advance; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-dispatch-$source"
done
```

The generated C digests begin with `c43e2a4c153a`,
`d618e240f3ac`, and `693d704828e6`. The binaries begin with
`bde8095384ca`, `a0a52a05fb13`, and `d1666649e680`.
Use the frozen dispatch inputs and the same launch wrapper.
Add token 941758 to the inherited sibling cohort.
Set `GOOSE_DISPATCH_SORT_PROJECTION=1` and use the new runner.

- For the prior overlap traces select the trace executable and set
  `GOOSE_FIRST_NATIVE_PROFILE_OVERLAP=1`. With effects and returns
  enabled, add `--only install --profile-overlap --pack-split`.
  Run `estimate.py` on the compressed traces.
- For the original predecessor receipt use the predecessor executable
  and `GOOSE_DISPATCH_PREDECESSOR_RECEIPT=1`. Add
  `GOOSE_DISPATCH_TRACE_REUSE=1 GOOSE_PREPARE_SPEC_TRACE=1` for the
  rejection trace and `--three-audit-prepare` for the ordered shadow.
- For the corrected install select the advance executable and set
  `GOOSE_DISPATCH_PREDECESSOR_RECEIPT=1`. Add
  `GOOSE_DISPATCH_PREDECESSOR_WAIT=1` for the bounded wait. Run
  `--only install --pack-split --only-jobs JOBS --output-kind KIND`
  with effects and returns enabled for each matrix row. Add
  `--three-audit-prepare` at eight jobs for each ordered shadow.
- For cold rounds use `--compare-prepare-reuse --compare-predecessor
  --rounds 13 --no-proof`. For phase runs add `--phase-stats
  --serial-spans --profile-parts` and use seven rounds. The
  runner selects the receipt switches for each arm.
- Run `verify.py` with the raw results directory and the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).

To reproduce the second receipt, add `explain.py` and `inferred.py`
after the advance variant. Apply `compare-explain.py` to the extended
runner. Compile the two C sources with the same command.

```sh
python3 "$probe/explain.py" "$tmp/advance.c" "$tmp/explain.c"
python3 "$probe/inferred.py" "$tmp/explain.c" "$tmp/inferred.c"
python3 "$probe/compare-explain.py" "$tmp/measure-predecessor.py" "$tmp/measure-explain.py"
```

The explanation and inferred C digests begin with `13972527a7ec`
and `53213b1b1394`. Their binaries begin with `87654f898d86` and
`6e9a8591670d`. Add token 947325 to the inherited sibling cohort.
The proof and shadow use `GOOSE_DISPATCH_EXPLAIN_RECEIPT=1` on top
of the ready-only predecessor flags. The comparisons use
`--compare-explain` in addition to the earlier comparison flags. Use
13 rounds for `inferred-cold` and seven with the phase switches for
`inferred-phase`.
