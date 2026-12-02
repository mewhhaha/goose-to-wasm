# Install three ordered Blot2 checker results in one build

The `compile` worker and the two workers launched at
`validateModuleBodies` can now install all three results in the same
cold build. The three ordered calls account for 2,952 body checks in
the previous serial traces. Their ordered audits and actual installs
preserve specialization order, checked IR, Wasm, and diagnostics.
The best combined cold result is near parity with ordinary checking.

## Compose work done before the later joins

In the serial trace, the `validateModuleBodies` call occurs about 56 ms
after the early `compile` launch and before that worker's ordered demand.
The generated C now gives the two launches separate ownership tapes,
packet state, and option namespaces. Each worker records to its own
tape. The coordinator records ordered allocations in both active tapes
and only closes frames each tape saw enter.
[Generator](build.py) · [Coordinator hooks](hooks.c).

The first combined run installed `compile` and fell back at `initOpen`.
The later expansion ledger counted 8,759 charges in the checker and
only 8,080 on its tape. The early install supplied the missing 679.
The coordinator forwards those charges using the canonical node IDs
already assigned to the installed packet.
[Ledger before forwarding](before-forward.log.gz).

That passed the ledger check and exposed a duplicate write on node
349101. Both workers had checked the same body using distinct local
allocations. The coordinator keeps the early allocation spans, maps
the function identities through the early install, and builds keys
against the later snapshot. At the `initOpen` join, 88 events matched
the retained tape. Their spans supplied 2,185 node aliases and 108
symbol aliases in the first composed audit. The checked nodes then
matched. The two remaining table differences came from the transient
binding list. The earlier packet had carried binding links without
installing that list. Including it restores the binding IDs and
allows all three ordered audits to pass.
[Duplicate write](before-compose.log.gz) · [Binding audit](before-binding-work.log.gz).

## Verify both schedules

The full dense matrix compares both later joins at one, four, and
eight jobs. Each Wasm trial compares 39 and 37 tables, and each
IR trial compares 40 and 38. All are exact after installing
`compile`. A separate all-ordered trial also compares 40 tables
at `compile`. It finishes with the same checked output and warnings.
The guarded matrix repeats the later audits, including the mixed
install-and-audit case, and the six actual three-install runs.
[Proof matrix](proof.json) · [All three ordered audits](three-audits.log.gz).

## Measure the combined schedule

The comparisons use one Clang 23.1.5 executable per series,
frozen Blot2 and stdlib inputs, and CPUs 0–7 of a Ryzen 7 7800X3D.
The eight-job workload compiles cold to direct Wasm64 `-O0` without
a compiler cache or a Wasm host. The first worker uses its guarded
mirror and the later pair uses the earlier-cut prepared image.
All timing runs check the exact output, warnings, and claimed
installations.

| Configuration | Paired pure checking change vs ordinary | Median `initOpen` readiness | Median `complete` readiness |
| --- | ---: | ---: | ---: |
| `compile` alone | −1.42 ms | | |
| Later pair alone | +0.98 ms | 15.97 ms early | 14.34 ms early |
| Combined | +13.74 ms | 17.30 ms late | 3.88 ms late |

The table is from nine matched rotating rounds. Installing
`compile` advances the later demands. Against the pair alone,
`initOpen` readiness moves 33.18 ms later relative to its demand
at the paired median. The combined interval from the pair's
launch through `complete` still beats the ordinary interval by
6.15 ms. The full pure-check interval includes work before
that launch.
[Phase runs](phase.json) · [Paired analysis](phase-summary.json).

A separate 25-pair plain cold series installs all three results.
The ordinary and combined wall medians are 1,583.57 and 1,585.58 ms.
The paired difference is +10.57 ms, with a resampled interval of
−11.56 to +31.90 ms and nine combined wins.
[Cold run](cold.json) · [Paired analysis](cold-summary.json).

## Use the guarded payload before its ordered producer returns

The existing single-row payload handoff already checks that the
producer built four specific values for the frozen input. The probe
gives the worker that row at its first dependent read. The worker
still rebuilds and checks it inside the producer. The coordinator
uses the actual ordered row and validates the provisional and
rebuilt rows before accepting the packet.
[Prediction probe](predict.py) · [Ordered audit](predict-smoke.log.gz).

In nine matched rounds the first root wait falls from 16.18 ms
to 11 µs at the arm medians. That also moves the second worker's
root wait from 15.11 ms to 15 µs. `initOpen` goes from 17.64 ms
late to 0.21 ms early. Pure checking drops 16.89 ms at the paired
median against the combined waiting path. Against ordinary checking,
pure checking changes by −2.07 ms with a resampled interval from
−6.08 to +6.35 ms. The work between the later launch and
`complete` is 29.35 ms shorter at the paired median than ordinary.
[Prediction phases](predict-phase.json) · [Paired analysis](predict-phase-summary.json).

The direct cold comparison installs all three results in all 25
parallel runs. Ordinary checking has a 1,574.32 ms wall median and
the prediction arm has a 1,586.32 ms median. The paired change is
**+0.51 ms**, with a resampled interval from −8.42 to +56.20 ms
and 12 parallel wins. The phase improvement leaves the cold
speedup unproven.
[Prediction cold runs](predict-cold.json) · [Paired analysis](predict-cold-summary.json).

The prepared prediction matrix repeats both later ordered audits and
the six actual install checks. Injecting a payload mismatch keeps
`compile` installed and rejects both later packets. The serial
fallback emits the exact Wasm and warnings. With the worker launches
disabled, all 10,061 corpus output and diagnostic comparisons
match the early pair executable.
[Prediction proof](predict-matrix.json) · [Guard rejection](predict-reject.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## What remains

The `compile` packet is ready roughly 41 ms before its demand in the
prediction series. Moving work that prepares its join into that
interval is a bounded change. The join costs 10.85 ms at the cold
median and includes canonical writes that still happen in order.

The larger gap is setup outside the window that ends at
`complete`. That window improves by 29 ms at the paired median,
and whole pure checking improves by about 2 ms in the same phase
screen. Sharing immutable input and retaining per-worker writable
tables would reduce the cost of the overlapping launch. A useful
comparison would replace the first fork with the
[private checker thread](../prepared-compile/README.md)
while keeping the three exact installations and validating both
later workers against the same ordered coordinator state. The
[combined private-thread experiment](../combined-private-thread/README.md)
measures that replacement and the effects of staggered preparation,
mapping exclusion, and sharded packet encoding.

## Reproduce

Generate `indexes.c` from the
[standalone compile experiment](../../../2026-12-01/parallel-typechecking/compile-predecessor/README.md#reproduce)
and `declarations.c` and its runner from the
[early pair](../late-declarations/README.md#reproduce). The sources
begin with SHA-256 `28a99daaf916` and `c6ba8990a206`. The build
uses Clang 23.1.5 and its Python bindings to discover the first
worker's C declarations.

```sh
python3 "$probe/discover.py" "$tmp/indexes.c" "$tmp/names.txt"
python3 "$probe/build.py" "$tmp/indexes.c" "$tmp/declarations.c" \
    "$tmp/names.txt" "$tmp/combined.c"
python3 "$probe/predict.py" "$tmp/combined.c" "$tmp/predict.c"
python3 "$probe/runner.py" "$tmp/measure-cut.py" "$tmp/measure-combined.py"
for s in combined predict; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$s.c" -lm -ldl -o "$tmp/goosew-$s"
done
```

The generated combined C and binary hashes begin with
`6d3325fb21e7` and `9bdc2fa7b361`. The prediction variant
hashes begin with `0245e4288d48` and `15cfbf1ed532`.
Use the frozen early pair workload, CPU affinity and arguments.
Source `first.sh` and use `GOOSE_EARLY_FRONTIER_IMPORT=1` and
`GOOSE_EARLY_FRONTIER_DECLARE=1` for the worker arms.

- Run the dense matrix with `--only trial` and `--only install`
  for each job and output combination. Add `--plain-output`.
  To audit all three joins, set `GOOSE_FIRST_NATIVE_STATE=trial`
  and use `--only trial --plain-output`.
- For the guarded series source `mirror-first.sh` with the compile
  experiment's `mirror-union.txt` as its argument. Add
  `--stream-snapshot file --stream-plan ../late-declarations/pages.txt
  --pair-image touch --restore-prepare-pages full`.
- Use `--compare-combined --rounds 9 --no-proof --profile-parts
  --serial-spans --prefix-trace` with the combined binary.
  Use `--compare-prediction` in its place with the prediction binary.
- For cold timings use `--rounds 25 --no-proof --plain-output`.
  Enable the prediction on that binary with
  `GOOSE_EARLY_PAYLOAD_PREDICT=1`. Run `summarize.py` on each JSON.
- Run the prepared proof with `--rounds 0 --plain-output`.
  To exercise rejection with the prediction enabled, omit the
  terminal restore and set `--only install --expect-prediction-reject
  --plain-output`.
