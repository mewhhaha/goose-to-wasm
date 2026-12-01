# Reclaim checker lists at the Blot2 body boundary

The remaining integer scratch allocation skew in the three
[effect-aligned checks](../check-engine-effect-frontier/README.md)
comes from `check_logical_capture`. A guarded rewind removes the
entire integer tail after each selected body while preserving
checked IR, Wasm64 and diagnostics across jobs 1, 4 and 8.
The coordinator still checks each body and produces the output.
[Append-site and rewind results](summary.json).

The trace instruments the two allocation paths in `Checker.integer_work`,
`check_list_push` and `check_push_type_chain`. Their counters account for
every appended row in the earlier mutation capture. Exactly one call
site has different counts. `check_logical_capture` saves the symbols
with active narrowing while the checker analyzes the right operand of
a short-circuit expression. The ordered and worker checks started
with different narrowing contexts.

| Body | Ordered appends | Worker appends | Extra appends from `check_logical_capture` |
| --- | ---: | ---: | ---: |
| `providerBlock` | 6,320 | 6,232 | 88 |
| `inferScheduledGlobal` | 3,389 | 3,352 | 37 |
| `lambdaExpression` | 2,622 | 2,574 | 48 |

The rewind compares the full prefix byte for byte to catch writes
through inherited lists. It also checks the persistent checker list
heads and tails, the type chain, active loop values, and queued
pointees. All three body checks in both lanes leave the prefix intact
and pass the root test in every candidate matrix run. The two lanes
then return with zero net integer scratch allocation for those bodies.
[Trace](trace.log.gz) · [Eight-job IR](trim-ir-8.json) ·
[Eight-job Wasm](trim-wasm-8.json).

The full-prefix copy is a probe and is excluded from speed claims.
For a short-term replay test, validate `providerBlock` at publication
with its scratch tail removed. The remaining comparisons include flow
tags and clocks, the builtin cache slot and other relocated table
state. The prior readiness estimate puts the aggregate for several
bodies at about 14 ms, so the first body is a correctness test with a
smaller possible gain. For a larger implementation, keep these
transient lists in the checker frame that owns them and publish only
the surviving typed state. That would make the packet independent of
its list allocation order and avoid the full-prefix scan. It also
requires checking which deferred and nested lists cross frame exits.

## Reproduce

Use the preceding [effect experiment](../check-engine-effect-frontier/README.md#reproduce)
to generate `prelude.c` with hash beginning `e559f1114c2e`. Set `$probe`
to this directory and `$tmp` to scratch storage.

```sh
python3 "$probe/build.py" "$tmp/prelude.c" "$tmp/trace.c"
python3 "$probe/trim.py" "$tmp/trace.c" "$tmp/trimmed.c"
for stage in trace trimmed; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
patch -s -o "$tmp/measure.py" "$probe/../check-engine-effect-frontier/measure.py" \
  "$probe/runner.patch"
```

Run the trace executable through `measure.py` with the same frozen
inputs, `--cut 177 --trace --effect-prelude 265628` and CPU affinity
0–7. The trace C hash begins `288cfad7411d`. Run the trimmed executable
with `--cut 177 --effect-prelude 265628 --trim-scratch`, varying
`--kind ir` and `--kind wasm` across `--jobs 1`, `--jobs 4` and
`--jobs 8`. The trimmed C hash begins `a9f6c0eb84ae`.
Pass the JSON files to `summarize.py` in trace, IR 1/4/8 and Wasm
1/4/8 order.
