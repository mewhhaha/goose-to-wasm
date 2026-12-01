# Install the earlier Blot2 completion check

An earlier direct worker now replaces 1,313 ordered checking frames
in Blot2's `complete` call. Actual installation reproduces the pinned
checked IR, Wasm64, and four warnings at 1, 4, and 8 jobs. The packet
can arrive before demand. The measured cold compile still takes
longer than the ordinary compiler.

## Choose a boundary with overlap

The [build installer](../ordered-install/README.md) replaces 850
frames but generally receives its packet after demand. This survey
parameterizes both the ordered call and its declared body, and
traces the same worker against the frozen compiler input.

| Body and ordered call | Ordered frames | Ordered body in the survey | Packet relative to demand |
|---|---:|---:|---|
| `initOpen`, 1038202 | 730 | 22–23 ms | 1–55 ms early in the four applicable samples |
| `complete`, 1038347 | 1,313 | 43–49 ms at the four earlier cuts | 33 ms early at 548343, about 5 ms early at 9721 |
| `build`, 1038519 | 850 | 26–50 ms | 20–67 ms late in three samples |
| `dispatch`, 1038670 | 2,913 | 92–95 ms | 99–106 ms late in the two clean samples |

The two other `dispatch` samples produced a worker diagnostic.
At 9854 the worker checks 3,048 frames in 121.5 ms, and encoding
the 39.5 MiB packet takes another 25.4 ms. Its lead through demand
is 54.2 ms. The `dispatch` worker results remain outside installation.
These are discovery samples with the ordinary checker still producing
the outputs. Timed installation uses its own matched reference.

[Survey](survey-summary.json) · [Larger boundary](dispatch-survey.json.gz).

## Preserve the ordered completion state

The first projection of `complete` used the launch-time global
root state. Its expression-root journal rejected, and its effect
and return-root tables differed from the ordered check. Reusing the
three prerequisite checks from the [independent completion experiment](../../../2026-11-30/parallel-typechecking/merge-cost/README.md#compute-the-prerequisites-in-the-completing-worker)
restores the root versions. The worker now records the actual entry
frame after those prerequisites finish.

The coordinator already records the first writable-use token for
some variables. During merge it retains that earlier token when the
worker also recorded a first use. Unchecked syntax rows can hold a
namespace token in the scope field. Their relocation now recognizes
this case. The installer rebuilds the scanned format-symbol prefix
from canonical symbol rows and publishes the type-indexed render hook.
The first actual attempt exercised the fallback on a previously
uncovered render-hook write.

At launch 9721, the final shadow audit reproduces 42 staged tables
byte for byte. The effect index uses different capacity and bucket
positions and has the same 1,541 active keys. The expansion counter
matches at 12,618, the flow clock at 334,362, and the format-symbol
scan boundary at 101,633. The need-frame, dependency-edge and
specialization rows are in their ordered sequence.

[Initial projection](complete-shadow.log.gz) ·
[Prerequisite projection](complete-prelude-shadow.log.gz) ·
[Uncovered render hook](complete-first-install.log.gz) ·
[Final state audit](parallel-shadow.log.gz).

| Driver jobs | Direct Wasm64 `-O0` | Checked IR |
|---:|---|---|
| 1 | [Matched](proof-wasm-j1.json.gz) | [Matched](proof-ir-j1.json.gz) |
| 4 | [Matched](proof-wasm-j4.json.gz) | [Matched](proof-ir-j4.json.gz) |
| 8 | [Matched](proof-wasm-j8.json.gz) | [Matched](proof-ir-j8.json.gz) |

Each proof row requires an install marker and zero ordered-body time.
The `build` boundary also installs on the updated compiler.
With the experiment disabled, all 10,061 usual equivalence cases
match the preceding executable. [Build control](build-control.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Measure publication and cold compile time

All arms within a series use the same Clang 23.1.5 `-O2` executable,
frozen Blot2 and stdlib, and direct Wasm64 `-O0 --jobs 8` with no
compiler cache. Runs use CPUs 0–7 of an AMD Ryzen 7 7800X3D. Cold
differences are medians of within-round differences to ordinary.

The compact worker omits payload bytes for 18 indexes rebuilt from
authoritative rows. It retains table metadata and all original
diagnostics and resource guards. The coordinator uses the existing
list projection buffer as its staged index, avoiding a second prefix
copy. Parallel staging uses one helper for syntax and other indexed
rows and two helpers for independent specialization and effect
indexes. A single-job request retains the serial staging path.

| Nine plain CLI rounds, launch 9721 | Inline packet | Packet relative to demand | Row and index staging | Paired cold change |
|---|---:|---:|---:|---:|
| Segmented install | 8.68 MiB | 0.3 ms late | 22.1 / 17.6 ms | +140.3 ms |
| Compact packet | 6.31 MiB | 4.6 ms early | 21.7 / 11.7 ms | +131.0 ms |
| Compact packet and parallel staging | 6.31 MiB | 3.1 ms early | 13.5 / 8.9 ms | +118.6 ms |

The ordinary cold median is 1,506.3 ms. No worker arm wins a cold
pair against ordinary. Parallel staging reduces the two staging
phases by 8.2 and 2.6 ms at the paired medians against compact
publication. Its paired cold comparison against compact publication
is +2.7 ms.

A separate seven-round series collects phase statistics. The
parallel variant reduces pure checking by 16.2 ms against the
compact serial publisher at the paired median. Against the ordinary
compiler it still adds 63.0 ms of pure checking and 76.9 ms cold.
At the parallel join the allocation plan takes about 26 ms, before
the two staging phases and roughly 14 ms of installation. A separate
serial trace covers 74.7 ms from launch 9721 to demand, whereas the
parallel timed arm covers about 100 ms. That trace suggests
additional work before the join and comes from a distinct run.

[Plain CLI data](compare-plain.json.gz) · [Plain summary](compare-plain-summary.json) ·
[Phase data](compare-phases.json.gz) · [Phase summary](compare-phases-summary.json) ·
[Serial cut trace](complete-serial-cuts.json.gz).

## Separate writable pages at launch

The isolated keeper uses separate mappings for the complete node,
type, and symbol windows. The coordinator keeps its originals.
Preparing those copies takes 4.7 ms at the median. At demand the
isolated packet is 3.9 ms late instead of 3.5 ms early. The
coordinator's time from launch to demand falls by 3.7 ms at the
paired median.

In nine matched rounds the isolated arm takes 81.9 ms longer cold
and 62.1 ms longer in pure checking than ordinary. It adds 2.2 ms
of pure checking relative to the parallel arm using inherited
pages. Lifetime analysis differs by −68.5 ms against that arm's
paired samples, accounting for most of the apparent wall-time gain
between the worker arms. The isolated path also matches checked IR
in an eight-job install.

[Isolation comparison](isolate-comparison.json.gz) ·
[Summary](isolate-comparison-summary.json) ·
[IR proof](isolate-proof.json.gz) ·
[Ordinary equivalence](isolate-equivalence.json).

The smaller next experiment is to remove work from the ordered join.
Allocation planning and staging there total roughly 49 ms across
the measured phases. Only some of that can move before the call
because it depends on coordinator IDs. The packet's current lead
is about 3 ms, so moving work into that window alone has a small
ceiling. Directly updating verified indexes and transferring already
staged ranges may remove more work. This remains an estimate.

The larger design is to check independent specializations in
separate writable arenas and suspend at unavailable dependencies.
A coordinator can assign canonical IDs once and publish ready
results in ordinary order. The larger `dispatch` samples show why
this matters. Their worker checks more bodies than the coordinator
and spends 25–33 ms encoding a complete closure. A split at actual
dependencies would need to reduce both the extra checks and the
amount published at any one call. It requires changing allocation,
call continuations, and dependency scheduling together.

The [sparse join follow-up](../sparse-join/README.md) reduces the
time spent staging and publishing relocation results. The
single-checkpoint compiler remains slower than ordinary checking.

## Reproduce

Generate the C and runner from the
[ordered installer](../ordered-install/README.md#reproduce).
Apply `targets.py`, `prelude.py`, `compact.py`, and
`parallel-stage.py` to the C in order, then compile with the same
Clang command. Apply [run.py](run.py) to the ordered-install runner.

From the earlier benchmark directory, [survey.sh](survey.sh) takes
the compiler, generated runner, and output directory.
[check-complete.sh](check-complete.sh) takes the compiler, runner,
and output JSON followed by flags.

- Use `--launch 9721 --inventory --parallel-stage --without-baseline`
  for the shadow audit.
- Use `--launch 9721 --install --segments --compact --parallel-stage`
  for actual installation. Add `--ir` or change `--jobs` for the matrix.
- Use `--launch 9721 --compare-publication --rounds 9` for the plain
  comparison. Use `--rounds 7 --phase-stats` for the phase comparison.
- Use `--demand 1038670:1038112 --launch 548343 --launch 9721
  --launch 9854 --launch 663100 --split --survey --no-audit
  --without-baseline --late-receipts --peer-wait-us 50000` with the
  generated runner for the separate `dispatch` survey.

To run the isolation comparison, apply `isolate.py` after
`parallel-stage.py` and rebuild. Use
`--launch 9721 --compare-isolation --rounds 9 --phase-stats`.
