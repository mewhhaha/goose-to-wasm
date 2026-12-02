# Shorten the snapshot stage for four live Blot2 checks

The combined probe reduces the time inside the two snapshot stages
by **5.87 ms** at the paired median. All four live body results
still install. This experiment builds on the
[prepared node mirror](../prepared-node-mirror/README.md), whose
25-round cold series left a 5.37 ms paired gap to ordered checking.
That earlier cold gap is a reference run.

## Choose work with enough coverage

The preliminary [arithmetic census](arithmetic-census.json) examines
post-check Blot2 IR. It finds 9,686 reachable, nonsynthetic scalar
arithmetic and bitwise operators with equal operand and result types.
Of those, 811 fall in connected groups of two or more operators
when arbitrary leaf expressions stay in the ordinary checker.
Restricting leaves to names and literals leaves 342 operators.
These counts describe the checked IR and neither estimate adoption
nor include any handoff cost. They give little reason to build a
second checker for just these trees.

The four-body path already replaces real body checks. A fresh
baseline spent 4.10 ms copying the first launch image and 5.01 ms
copying the later one. Both copies already use multiple threads.
They run before the corresponding forks, when the input rows are
stable and each writer owns its destination. Changing those copies
can reduce overhead without changing checker ownership or moving
the adoption boundary.
[Census script](census.py) · [Baseline launch](snapshot-copy-control.log.gz).

## Copy the same bytes with less setup at launch

The first probe compares the existing `memcpy` with AVX2 streaming
stores. The CPU check, byte-count and alignment guards leave the
ordinary copy available. Each streaming range fences its writes
before the consuming thread can see the snapshot. The mappings,
page ranges and publication order are the same.
[Copy routine](copy.c) · [Generator](build.py).

| Policy over seven paired rounds | First copy change | Later copy change |
| --- | ---: | ---: |
| Stream stores in first copy | +0.01 ms | −0.31 ms |
| Stream stores in later copy | +0.46 ms | −1.50 ms |
| Stream stores in both copies | +0.17 ms | −1.44 ms |

The later-only arm saves 1.33 to 1.98 ms in the later copy's
resampled interval and wins all seven pairs. Its first copy is the
control algorithm. Changes in either copy that keeps the control
algorithm reflect variation between runs. The first copy allocates
file pages on demand. The later copy already uses an image the
helper allocated and touched ahead of launch.
[Stores timings](snapshot-copy-stores.json).

The second probe prepares an empty first image at driver entry,
using the same type of shared memory file as the original first
mirror. At launch the checker calculates the exact required byte
count. It adopts a ready mapping that covers that count and copies
the current bytes into the original packed offsets. The existing
guards and publication still run. An early image of 64 MiB proved
too small for a 158,707,712-byte first image and exercised the
ordinary launch. The timing series reserves 176 MiB.
[First image routine](first-image.c) ·
[Capacity fallback](snapshot-copy-image-smoke.log.gz).

| Policy over seven paired rounds | First stage change | Later stage change | Sum of stage changes |
| --- | ---: | ---: | ---: |
| Prepare the first image | −2.15 ms | +0.94 ms | −2.07 ms |
| Stream later, with existing first image | +0.81 ms | −1.20 ms | −0.15 ms |
| Prepare the first image and stream later | −2.49 ms | −1.25 ms | −3.74 ms |
| Prepare the first image and stream both | −4.88 ms | −1.32 ms | −5.87 ms |

Each entry compares the option setting with the existing four-body
arm in the same binary. The sum is paired within each round before
taking the median. Preparing and streaming both stages wins all
seven pairs, with a resampled interval of 3.17 to 10.82 ms saved.
The early allocation takes 13.08 ms at the median in that arm and
overlaps the compiler front end. It touches the entire reservation
while the final copy reads only the selected source ranges. Parse
time changes by −1.17 ms at the paired median with an interval of
−3.45 to +40.24 ms. Pure checker time changes by +4.27 ms with an
interval of −46.17 to +20.61 ms. Concurrent builds increased
variation in those aggregate phases. All 91 phase-screen builds
match the pinned Wasm and warnings.
[Image timings](snapshot-copy-images.json).

## Cold builds and verification

The independent cold series rotates four arms for 13 rounds.
All 52 builds match the pinned output and warnings. Both worker
arms install their four body results in every run.

| Arm | Wall median | Paired wall change vs ordered |
| --- | ---: | ---: |
| Ordered | 2,902.36 ms | |
| Duplicate ordered | 3,460.26 ms | +30.43 ms |
| Prepared mirror | 2,591.30 ms | +38.23 ms |
| Prepare first and stream both | 3,512.76 ms | +137.72 ms |

The combined arm saves 8.99 ms at the paired median inside the
two stages against the prepared mirror. The paired wall change
against that mirror is +55.13 ms with an interval of −59.07 to
+134.89 ms. Against the ordered arm the resampled interval is
16.74 to 605.33 ms slower. Cold elapsed time varied as other jobs
ran on the host. This series does not establish a cold speedup.
[Cold timings](snapshot-copy-cold.json).

All six checked IR and direct Wasm64 checks at 1, 4 and 8 jobs
install the four results and match warnings. The ordered shadow
reaches 1,607,143 identical checked node rows, 113,751 symbols,
and 3,327 specialization rows in order. It reports the known
variable scratch tag and up to two unused index tails. The
prefaulted run reports both tails. Its live indexes match the
ordinary checker. The matched control reports one tail.
[Proof and shadow](proof-summary.json).

## Prefault only observed file ranges

The [hint](first-image.hint) merges the 11,774 four-KiB pages copied
by the first launch in one capture. It tells the early allocator
which offsets to touch. Every launch still copies its own live rows.
Malformed or missing hints take the ordinary path. The
[unaligned range test](snapshot-copy-invalid-hint.log.gz) rejects
the reserve and retains all four installs.

The sparse and full preparations use the same 176 MiB capacity
and stream both copies. Sparse preparation touches 46 MiB and
takes 20.64 ms at the median. Full preparation takes 13.07 ms at
the median in the same seven rounds. The sparse arm's paired parse
saving is 2.41 ms. It gives back 2.63 ms across the two launch
stages, with a resampled interval of 2.30 to 3.55 ms slower.
There is no cold wall improvement in this phase screen. All 42
output and warning pairs match. Six additional sparse builds
install all four results and match checked IR, Wasm, and warnings
at 1, 4 and 8 jobs. The full prepared image remains the stronger
launch candidate.
[Sparse timings](snapshot-copy-sparse.json) · [Capture](snapshot-copy-capture.log.gz).

## Repeat the cold comparison with less host contention

A 17-round repeat reverses the arm order and uses the same binary,
image capacity, and workload. The ordinary median is 1,632.92 ms.
The combined arm is 17.22 ms slower at the paired median, with a
resampled interval of −16.49 to +22.41 ms. It saves 4.06 ms inside
the two snapshot stages against the prepared mirror, with an
interval of 3.90 to 4.45 ms saved and a win in every round. All 68
compiles reproduce the reference output and warning stream.
[Cold repeat](snapshot-copy-cold-repeat.json).

## Prepare the first image after parsing

The full reservation moves work into the same period as parallel
parsing. The delayed variant starts its helper when declaration
checking begins. It adopts a prepared image in every one of the
seven phase rounds. Against preparation at driver entry, delaying
reduces parse time by 6.34 ms and increases checking time by 8.01 ms
at the paired medians. Time inside the two snapshot stages is
within 0.02 ms at the paired median.

Against ordered checking, the delayed four-body arm reduces the
combined parse and pure checker time by **15.41 ms**. Its interval
is 3.47 to 18.40 ms saved and it wins all seven rounds. Its separate
lifetime delta is +32.31 ms, with a resampled interval of −9.58 to
+71.76 ms, and direct emission adds 3.16 ms. The latter stages
leave full wall time 27.97 ms slower at the paired median in this
phase screen, with a −41.35 to +69.94 ms interval.
[Delayed phase timings](snapshot-copy-start.json).

The two matched mapping diagnostics reach 94–96 MiB of anonymous
huge pages for nodes after the fourth install, compared with 96 MiB
in the ordered build. The effect and return-root heads reach 10 and
12 MiB, compared with 28 MiB in ordered checking. These diagnostics
establish which mappings differ at the boundary. Their association
with later elapsed time needs a separate test. Six more builds
verify that delayed preparation preserves checked IR, Wasm, and
warnings at 1, 4 and 8 jobs.
[Mapping trace](snapshot-copy-layout.log.gz) · [Output proof](proof-summary.json).

The plain delayed comparison runs 17 additional rounds. Each of the
68 builds reproduces the pinned output and warnings. The delayed
arm adopts its early image and installs all four results in all 17
runs. It saves 4.17 ms across the two snapshot stages against the
prepared mirror, winning all 17 pairs. Cold elapsed time is
0.28 ms faster at the paired median against ordered checking, with
a resampled interval of 29.42 ms faster to 36.54 ms slower. Cold
speedup remains unproven.
[Delayed cold timings](snapshot-copy-delay-cold.json).

The [lifetime handoff follow-up](../post-check-handoff/README.md)
measures input identity and follows the extra minor faults into the
lifetime work arrays. Dedicated scratch regions reduce the fault
count. The independent cold comparison remains inconclusive.

## Engineering implications

Streaming the later mirror copy is the smaller change. It preserves
adoption and consistently saves around 1.5 ms in that stage. The
prepared first image allows a larger local saving and needs more
memory and a choice of when to fault it. Both changes remain
experimental at the application level.

A larger redesign would keep parsed rows and prepared declaration
facts immutable, with worker-local checked rows and IDs that can be
published in order. It could remove the remaining copy expense and
avoid disturbing the coordinator's layouts for subsequent passes.
This touches node allocation and all consumers of checked rows.
The best snapshot-stage medians are still about 7.5 ms in the phase
runs. A larger gain has to come from wider checker coverage,
cheaper ordered publication, or lower cost after publication.

## Reproduce

Generate `prepared-view.c` and `measure-prepared-view.py` from the
[prepared mirror](../prepared-node-mirror/README.md#reproduce).
Keep its frozen Blot2, standard library, launcher, node-only plan and
first mirror configuration. Set `study` to this directory and
`tmp` to scratch storage.

```sh
python3 "$study/build.py" "$tmp/prepared-view.c" "$tmp/snapshot-image.c" --first-image
python3 "$study/runner.py" "$tmp/measure-prepared-view.py" "$tmp/measure-snapshot-image.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/snapshot-image.c" -lm -ldl -o "$tmp/goosew-dispatch-snapshot-image"
```

Select the new binary and runner in the launcher. Use the existing
node-only switches with `--compare-node-image huge --no-proof`.
Add `--snapshot-study images --snapshot-reserve-mib 176 --phase-stats
--serial-spans --profile-parts --rounds 7` for the image comparison.
For the stores-only comparison omit `--first-image` on the generator
and use `--snapshot-study stores` with the same phase settings. For the
plain cold run use `--snapshot-study cold --snapshot-candidate
stream-image --snapshot-reserve-mib 176 --rounds 13`.
The phase and cold runs use CPUs 0–7 of the Ryzen 7 7800X3D, Clang
23.1.5 `-O2` for the compiler, and direct Wasm64 `-O0 --jobs 8` for
the workload. All runs start fresh without a compiler cache or Wasm
execution.

For the output matrix use the prepared mirror's proof flags with
`GOOSE_FIRST_SNAPSHOT_IMAGE_MIB=176` and
`GOOSE_SNAPSHOT_STREAM_STORES=both`. Use the same options for the
ordered shadow. Pass the JSON reports with their gzip traces to
`summary.py`, using `--shadow` for the shadow report. To reproduce
the arithmetic census, run the ordinary frozen build with
`--dump-ir` and pass stdout to `census.py`.

The image compiler's C digest is
`43ae0eb0907d87ae3404097d960dd9a1b422da11ad2b1295439d2e8fea687159`.
Its executable digest is
`f2764a51aaad5eb28becab0df9a700a434f09e6f31b4c375fe213748ebecb45a`.

For the sparse variant, run `sparse.py` on `snapshot-image.c` and
build with the same Clang invocation. Set
`GOOSE_FIRST_SNAPSHOT_IMAGE_CAPTURE=1` for one ordinary four-body
proof and pass its gzip trace to `hint.py`. Use the resulting
path with `--snapshot-study sparse --snapshot-hint PATH` and
the same phase flags. Set `GOOSE_FIRST_SNAPSHOT_IMAGE_HINT` to
that path in the sparse output matrix. The sparse C and executable
digests begin `46a8b5e0edbe` and `3f8da8bcc0f3`.

For delayed preparation, run `delay.py` on `snapshot-image.c`
before the Clang build. Use `--snapshot-study start` with the phase
settings. Add `--data-pages --rounds 2` for the diagnostic layout
comparison. Use `--snapshot-candidate delayed-image` for the plain
cold run and `GOOSE_FIRST_SNAPSHOT_IMAGE_AFTER_PARSE=1` for
the delayed output checks. The delayed C and executable digests
begin `9e9d4b04350` and `f312b54b41f`.
