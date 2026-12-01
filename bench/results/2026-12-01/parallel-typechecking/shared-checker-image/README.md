# Reuse sealed checker arenas at the Blot2 handoff

The [private checker thread](../private-checker-thread/README.md)
displaces 909 body checks and 47 specializations. This variant reuses
some of its launch pages from arenas that already have file backing.
The ordinary demand and ordered installer are the same.

## Measure the checkout footprint

The forked access probe records which original pages the worker
reaches. A sample just before packet encoding covers body checking,
and the second includes encoding. Across checked IR and Wasm at
one, four, and eight jobs, the union has 15,409 pages before
publication and 15,945 after. Encoding adds 536 pages, or 2.20 MB
at 4,096 bytes per page. This is the increment in tracked accesses.
It is small relative to the 105.92 MB staged by the thread. The
recording omits untracked tables and allocations after launch.
[Access counts](access-summary.json) · [Run records](phase-access.json) ·
[Access trace](phase-access.log.gz).

## Borrow the original backing

The trial combines the existing scratch and durable arena plans.
At the launch boundary, the coordinator retains a private mapping
and seals the backing. The worker maps covered ranges privately
from that file. Its packet encoder reads the same ranges through
an immutable view. Uncovered pages still use the sparse copied
image. The guard covers omitted worker pages in both kinds of
mapping. The plan selects the same frozen checker as before.

The first run maps 12 arena extents spanning 130.62 MB on the
coordinator. The worker borrows 36.80 MB of the staged pages and
copies 69.12 MB. The private launch takes 13.12 ms, down from
19.07 ms in the same smoke. The arena remap and seal take another
0.65 ms. The remainder of the report uses matched series.
[Smoke](backed-smoke.json) · [Smoke log](backed-smoke.log.gz).

## Verify output and state

All 12 output comparisons match at one, four, and eight jobs.
They cover checked IR, direct Wasm64, and the four ordinary
warnings. The ordered trial compares 1,341,126 node rows and
matches all 39 state tables. Removing the node-table pages from
the checkout plan produces a guard miss at page 10322, rejects
publication, and falls back to the exact ordinary output.
[Output proof](backed-proof.json) · [Ordered audit](backed-smoke.log.gz) ·
[Guard rejection](backed-reject.json) · [Guard trace](backed-reject.log.gz).

## Measure the shared backing on the hot path

The nine-round screen compares all three arms in one binary on
frozen Blot2 at eight jobs. The phase medians use the diagnostic
timers. The measurements cover direct Wasm64 `-O0`, with the
compiler cache disabled on CPUs 0–7 of a Ryzen 7 7800X3D.

| Arm | Stage private worker | Coordinator prefix | Check or join after demand | Elapsed through return |
|---|---:|---:|---:|---:|
| Ordinary | | 80.83 ms | 36.85 ms | 118.67 ms |
| Sparse thread | 19.33 ms | 109.92 ms | 15.03 ms | 125.01 ms |
| Thread with backed arenas | 13.40 ms | 123.90 ms | 16.92 ms | 141.19 ms |

Backing reduces staging by 5.66 ms at the paired median versus
the sparse thread. The coordinator's prefix increases by 14.08 ms
and its system CPU increases by 14.20 ms. From prefix through
return the regression is 15.57 ms. The resampled interval is
12.55 to 22.44 ms, with a regression in every round. The phase
breakdown attributes the loss to the coordinator's path. It
cannot distinguish kernel faults for remapped pages from other
concurrent memory costs.
[Phase runs](backed-phases.json) · [Paired summary](backed-phases-summary.json).

The separate 25-round cold series has a 1,595.97 ms ordinary
median and a 1,646.11 ms backed median. The paired median
regression is **44.08 ms**. The resampled interval is 30.74 to
54.20 ms. The candidate wins 3 pairs and installs with exact
Wasm64 and warnings in all 25. Keep backing as an opt-in
experiment.
[Cold runs](backed-cold.json) · [Paired summary](backed-cold-summary.json).

## Next experiment

A small follow-up can select backing from pages both sides read
without writing. The prior [read and write inventory](../compile-predecessor/inventory-matrix.log.gz)
contains 7,020 such token pages out of 7,570 worker token pages.
That is 28.75 MB before allowing for allocation and protection
granularity. Test it with guard misses and compare coordinator
system CPU. The observed 5.66 ms staging reduction from borrowing
36.80 MB gives the scale of the likely direct saving. The costs
of remapping and split access rules could consume that saving.

A larger change can separate durable declarations and parser
input from mutable body results before scheduling the worker.
Allow a worker to allocate and publish a private body overlay
as it checks. The coordinator can then reuse accepted results
across several returns without translating an entire snapshot.
New IDs, effects, and expansion charges still need exact ordered
publication. The [3,030-body closure](../../../2026-11-30/parallel-typechecking/closure-sweep/README.md)
has about 92 ms of serial work available, versus roughly 37 ms
here. That is a measured budget for the larger closure. Its
speedup remains an estimate until duplicate checks, publication,
and installation fit within the overlap window.

## Reproduce

Follow the [earlier instructions](../private-checker-thread/README.md#reproduce)
to generate `publish.c`, `indexes.c`, the extended `measure.py`,
and `read-plan.txt`. Set `experiment` to this report directory
and `tmp` to scratch, and use Clang 23.1.5 as before.

```sh
python3 "$experiment/footprint.py" instrument "$tmp/indexes.c" "$tmp/phase-access.c"
python3 "$experiment/build.py" "$tmp/publish.c" "$tmp/backed.c"
python3 "$experiment/runner.py" "$tmp/measure.py" "$tmp/measure-backed.py"
cat "$experiment/../compile-predecessor/arena-durable.txt" \
    "$experiment/../compile-predecessor/arena-scratch.txt" > "$tmp/arena-combined.txt"
for source in phase-access backed; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
```

Generated C SHA-256 prefixes are `22f1df50ef93` and `1505f813afb0`.
Executable prefixes are `371e9e7c9168` and `25302e2fe99a`.
The concatenated plan's prefix is `03a09cc1937b`.

Pin all measurements to CPUs 0–7 and use the same frozen
`relocation-directory/lane-cold.json` for flags and hashes.
The matrix covers direct Wasm64 `-O0` and checked IR.

- Run `compile-predecessor/measure.py COMPILER REFERENCE REPORT`
  with `goosew-phase-access` and `--variants inventory --proof
  --rounds 0`. Run
  `footprint.py summarize REPORT.log.gz SUMMARY.json` on the trace.
- Use `measure-backed.py COMPILER REFERENCE REPORT` for all backed
  runs. Pass `--arena-plan arena-combined.txt --private-plan read-plan.txt`.
- The smoke compares `ordinary fast-sparse-checkout
  backed-sparse-checkout trial-backed-sparse-checkout` at `--profile`.
- The proof runs `--variants ordinary backed-sparse-checkout --proof --rounds 0`.
- The guard injection runs only `backed-sparse-checkout --allow-rejected`
  with `read-guard-only.txt` as the private plan.
- The phase screen runs `--variants ordinary fast-sparse-checkout
  backed-sparse-checkout --profile --rounds 9`.
- The cold series uses `--variants ordinary backed-sparse-checkout --rounds 25`.
- Run the preceding `analyze.py REPORT SUMMARY` for the timings.
  Add `--compare fast-sparse-checkout` to the phase screen summary.
