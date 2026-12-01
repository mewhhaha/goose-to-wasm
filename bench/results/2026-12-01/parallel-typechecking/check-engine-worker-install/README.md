# Install worker-checked Blot2 bodies at ordered demand

The coordinator now installs the worker's results for
`lambdaExpression`, `providerBlock`, and `inferScheduledGlobal` and skips
those checks locally. The six successful candidate runs at jobs 1, 4,
and 8 match checked IR, Wasm64 and the four ordinary warnings. The
specialization and binding rows and the per-declaration specialization
heads match byte for byte at the return from `validateMemberRequirements`.
[Verified runs](summary.json) · [Eight-job Wasm proof](group-proof-wasm-8.json).

The three installs save **5.70 ms of pure checking** at the paired
median versus a run with the same worker and ordinary checking at demand.
Cold Wasm compilation still takes **57.40 ms longer** at the paired
median than the ordinary compiler. [Cold rounds](group-cold.json).

## Install an early result

The worker starts from the same inherited checker cut as the
[effect experiment](../check-engine-effect-frontier/README.md). It checks
`annotation` first, then enters `validateMemberRequirements`. Each
selected body sends a receipt immediately after returning. An ordinary
checker that reaches a matching body uses acquire publication, checks
its own incoming shape, untouched preimages and scalar state, and
installs the relocated result in its ordered allocation space. An
unavailable or rejected result leaves the ordinary body check in place.

The relocation plan is a frozen differential fixture for this Blot2
input and compiler. Its generators use the paired write captures. A
matching block uses bytes from the live worker with the captured XOR
translation. A block without a corresponding worker extent uses
coordinator-specific bytes from the capture. For `providerBlock`,
1,553,699 bytes take the worker path, including 1,478,098 that transfer
unchanged. The remaining 239,062 bytes use the capture. Guards compare
captured changes and boundary state, and the fixture assumes that the
unchanged dependencies are those of the pinned workload. A general
compiler path needs to derive relocation and verify dependency reads at
runtime.

The first single-body run installed `providerBlock` in 0.82 ms with
12.23 ms of lead. The repeated Wasm series installed it in all 11
candidate rounds and matched all 33 outputs and warning streams. Cold
wall time was +25.16 ms versus the ordinary checker at the paired
median, with a resampled interval of −25.00 to +121.21 ms.
[Single install](smoke.json) · [Single-body cold results](cold.json).

The three-body run captures each body in both checker images. Checked
IR uses a separate capture because it preserves additional token
information. With one job the original fixture fell back on the
identifier-table count created by a different parser path. A capture
from that path installs all three bodies and gives the same outputs
and specialization order. The four-job configuration accepts the
eight-job fixture after comparing all actual body rows.
[Guard fallback](group-proof-wasm-1.json) ·
[One-job Wasm proof](group-proof-wasm-1-matched.json) ·
[One-job IR proof](group-proof-ir-1-matched.json).

## Matched cold Blot2

Each round rotates the ordinary checker, the parallel worker with
ordinary checking at demand, and the same worker with live
installation. The compiler is a single Clang 23.1.5 `-O2` executable.
Runs use a fresh compiler process on frozen Blot2 and stdlib, with
direct Wasm64 `-O0 --jobs 8` and CPUs 0–7 of the Ryzen 7 7800X3D.
Compiler cache and Wasm runtime are outside the measurement.

All 39 runs match the Wasm and warning hashes, including 39
installations across the 13 candidate runs. The timing for each body
is measured at the receipt boundary.

| Body | Publication median | Ready before demand | Guard and installation median |
| --- | ---: | ---: | ---: |
| `lambdaExpression` | 0.49 ms | 18.78 ms | 0.53 ms |
| `providerBlock` | 0.88 ms | 12.30 ms | 0.83 ms |
| `inferScheduledGlobal` | 0.76 ms | 9.05 ms | 0.49 ms |

Against the same worker run, pure checking improves in 10 of 13 pairs,
with a resampled interval of −12.02 to −2.41 ms. Cold wall time spans
both directions against that arm. Against the ordinary checker, pure
checking costs 18.72 ms more at the paired median, with a resampled
interval of +14.75 to +22.54 ms. The cold wall interval against ordinary
checking is +12.37 to +94.40 ms. The full worker finishes before the
coordinator returns from the enclosing body in all 13 candidates.
[Paired comparisons](summary.json) · [Cold phases and checksums](group-cold.json).

## Stop after the last requested body

The larger probe also targets `projectTraitMethod`, `closedKey` and
`expandCheckedUse`. It exits the worker once all six receipts are
published. The initial early-exit run installs all six and matches
Wasm64, warnings and the specialization audit.
[Six-body proof](stop-smoke.json).

In 11 cold rounds with substantial CPU pressure, the early-exit arm
publishes all six every time and installs 62 of 66 results. Four
arrive after demand and fall back to ordinary checking. All 44 Wasm
and warning comparisons match. At the paired median the early-exit
arm takes 80.09 ms longer than ordinary checking. The resampled
interval spans −6.20 to +230.41 ms. These rounds leave the cold
speedup unproven. [Six-body cold series](stop-cold.json).

A small next step is to isolate the concurrent prefix cost. The
three-body series puts that cost at about 19 ms of pure checking
above ordinary, while three installations already recover about 6 ms
against the same launch. Replacing the forked prefix with a small
read-only checker image could reduce the copying and working-set cost.
To scale, the checker needs immutable body inputs, symbolic
specialization and storage IDs, and a dependency contract for ordered
installation. That requires refactoring the checker around semantic
inputs and results. It would also replace the captured byte
translation used in this experiment.

## Reproduce

Generate `prelude.c` and the mutation-capture executable from the
[effect experiment](../check-engine-effect-frontier/README.md#reproduce).
Let `$probe` be this directory, `$results` its parent and `$tmp`
a scratch directory. The generated `prelude.c` hash begins
`e559f1114c2e`. The Wasm captures at eight jobs are in the preceding
report's `footprints.tar.gz`. The added checked IR and one-job Wasm
captures are in [captures.tar.gz](captures.tar.gz). The archive paths
are `ir`, `ir-1`, and `wasm-1` for the extra modes, plus `multiple`
for the three extra bodies at eight jobs. The
[input fingerprints](inputs.json) hash the sorted `.goose` paths
relative to each root, a zero byte, and each file's binary SHA-256.

```sh
python3 "$probe/build.py" "$tmp/prelude.c" "$tmp/transfer.c"
python3 "$probe/group.py" "$tmp/transfer.c" "$tmp/group.c"
for stage in transfer group; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
patch -s -o "$tmp/measure.py" "$results/check-engine-effect-frontier/measure.py" \
  "$probe/runner.patch"
```

The generated C hashes begin `b9e6b12b5caf` and `b4949cc4a8b7`.
For each body listed below, pass the earlier `write-metrics.py`
reader, its `rows.<id>` prefix, and an output path to `plan.py`.
Use body 244625 and `--transfer-plan <file>` for the single-body
variant. For the grouped variant generate `transfer.<id>` for
244625, 286275 and 294074, then use `--transfer-plan <prefix>
--transfer-group`. Select the captures for the requested parser
and output mode.

Run `measure.py` with the executable, frozen entry, frozen stdlib,
and report path under `taskset -c 0-7`. Add `--effect-prelude 265628`.
`--cut 177` runs the worker without publishing receipts, `--cut
s:177` validates ready receipts, and `--cut i177` installs them.
The ordinary reference is included automatically. Add
`--audit-specializations` for the group output matrix, varying
`--jobs` and `--kind`. For the three-body cold series use
`--cut 177 --cut i177 --jobs 8 --kind wasm --phase-stats --rounds 13`.
Pass the reports to `summarize.py` for paired analyses.

For the six-body run, generate `stop.c` with `stop.py` using `group.c`
as input. Its hash begins `41b3c8899262`. Build it with the same flags.
Apply `stop-runner.patch` to the group runner. Generate and add the
three extra plans for body IDs 254267, 314513 and 315608 from the
`multiple` captures. Use `--transfer-expanded --cut 177 --cut i177
--cut q177 --jobs 8 --phase-stats --rounds 11`. The `q177` mode exits
after publication. The archived audit uses 8 jobs and all six plans.
