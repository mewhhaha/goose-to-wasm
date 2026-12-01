# Check the early Blot2 compile closure on a private thread

A worker thread can check the early Blot2 `compile` closure
while the coordinator checks its predecessor. The coordinator
uses the existing ordered installer to replace **909 serial body
checks and 47 specializations**. The private thread resolves
the same frozen call pair as the [forked predecessor](../compile-predecessor/README.md).

The worker has its own native region registry and writable views.
The prototype rebinds 95 Program and Checker array fields, including
fields that share one header. It seals a live launch image, maps
the image privately for the worker, and uses the immutable bytes
for the existing changed-row encoder. The coordinator keeps its
original arrays. The worker restores the launch header identities
in the packet so the ordered installer can validate the scalar
state and retain the coordinator's own addresses.

## Bound the snapshot copy

The first prototype copies **238.26 MB** across 65 occupied
regions. The sparse variant uses the recorded worker page
accesses from the prior experiment, with a one-page margin
for encoded rows that cross page boundaries. It copies
**105.92 MB** of the same logical image. It still copies whole
live regions for tables outside the plan and verifies the
region layout before applying the plan.

Omitted pages are guarded in the worker's own address space.
A read or write to one of them rejects that result and returns
the selected call to ordinary checking. The guard injection
omits the read ranges for the node table. The worker faults on
page 10322, rejects its packet, and the final module and warnings
match the reference.
[Guard injection](guard-reject.log.gz) · [Output proof](guard-reject.json).

A separate variant shares worker append pages in the existing
packet format and moves disposal of the former worker mappings
onto a helper after publication. The packet falls from
17.71 MB to 13.07 MB, with the shared append bytes still
available to the coordinator. The diagnostic smoke shows
about 13.8 ms for the helper's reclaim work. It records
36.6 ms for the ordinary check, 21.5 ms to join and release
the synchronous sparse worker, and 17.1 ms for the variant
with shared appends and asynchronous release. These are
individual samples.
[Dense smoke](smoke.log.gz) · [Sparse smoke](sparse-smoke.log.gz) ·
[Publication smoke](publish-smoke.log.gz).

## Verify ordered state

The private worker's ordered trial matches **1,341,126
node rows and all 39 compared state tables**, including
the specialization sequence. The later sparse publication
trial repeats that audit with shared appends. The output
matrix compares the independent thread and ordinary results
at one, four, and eight jobs. It covers checked IR, direct
Wasm64, and the four ordinary warnings.
[Ordered trial](publish-smoke.log.gz) · [Output matrix](proof.json).

This is a frozen-input experiment. It checks the region shape
and guarded page reads around one body. It relies on the
existing ordered relocation and expansion checks at adoption.

With the experimental flags disabled, the generated binary matches
all 10,061 usual output and diagnostic comparisons with the preceding
compiler. [Ordinary equivalence](ordinary-equivalence.json).

## Measure cold compilation

The 25-round alternating series uses one Clang 23.1.5 `-O2`
binary, frozen inputs, no compiler cache, and direct Wasm64 `-O0`
at eight jobs on CPUs 0–7 of a Ryzen 7 7800X3D. Every worker
run installs its result and matches the Wasm and warning hashes.
The ordinary and private-thread wall medians are 1,650.02 and
1,631.87 ms. The thread wins 12 of 25 pairs. The **paired median
change is +2.58 ms** with a resampled interval of −48.50 to
+51.66 ms. The cold series does not establish a speedup.
[Cold runs](cold.json) · [Paired summary](cold-summary.json).

In that series the private launch costs 19.89 ms, checking takes
63.22 ms, packet encoding takes 20.32 ms, and the worker is ready
11.29 ms before demand, at the respective medians. These timings
were collected within the same frozen launch and include runtime
and ownership work in the worker's interval.

The seven-round phase screen on a busier host also compares the
previous guarded fork and the synchronous sparse thread. The
private thread with shared appends reduces the paired join by
30.41 ms versus ordinary checking. Its prefix takes 68.79 ms
longer, and the combined interval through demand and return
takes 38.38 ms longer at the paired median. Relative to the
guarded fork, that combined interval grows by 23.90 ms.
Shared appends and asynchronous reclaim together save 7.18 ms
through the return versus synchronous sparse publication at the
paired median. The resampled interval for the candidate minus
reference spans −20.07 to +9.09 ms. Host activity
varied substantially within the screen.
[Phase runs](phases.json) · [Paired summary](phases-summary.json).

## Next experiment

The smallest follow-up is to separate pages first touched by
checking from pages first touched by publication, then count the
minimum worker copy at launch. Guard every omitted page during
both phases and recheck the ordered table audit. The measured
19.89 ms staging cost bounds the direct saving from eliminating
that copy entirely. The existing read trace includes encoding,
so the share this change can recover still needs measuring.

A larger change is to put immutable declaration input and mutable
body state in separate storage before checking starts. Several
worker bodies could share the first and create smaller private
views of the second, amortizing launch over multiple ordered
returns. This needs explicit ownership of writable arrays and an
ordered merge for new specialization IDs and expansion charges.
Its potential is to recover both launch work and additional
serial body checks. The current single-body checkpoint quantifies
only the first of those savings.

## Reproduce

Generate `indexes.c` from the [prior experiment](../compile-predecessor/README.md#reproduce).
Set `experiment` to this report directory and `tmp` to scratch.
Use the same Clang 23.1.5 invocation for every generated source.

```sh
python3 "$experiment/build.py" "$tmp/indexes.c" "$tmp/checkout.c"
python3 "$experiment/sparse.py" "$tmp/checkout.c" "$tmp/sparse.c"
python3 "$experiment/publish.py" "$tmp/sparse.c" "$tmp/publish.c"
python3 "$experiment/runner.py" "$experiment/../compile-predecessor/measure.py" "$tmp/measure.py"
for source in checkout sparse publish; do
    clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
        -o "$tmp/goosew-$source"
done
python3 "$experiment/read-pages.py" \
    "$experiment/../compile-predecessor/inventory-matrix.log.gz" "$tmp/read-plan.txt"
```

The C SHA-256 prefixes for the three builds are `8f1f73fece6b`,
`97c961fa04ea`, and `2afb33eaf699`. Executable prefixes are
`e4f90d2a81b5`, `855b705563e9`, and `06df5480e708`.

Run `measure.py COMPILER REFERENCE REPORT` on CPUs 0–7.
Use the earlier frozen `relocation-directory/lane-cold.json`
as the reference for flags, input paths, and output hashes.

- The dense smoke runs `goosew-checkout` at
  `--variants checkout trial-checkout --profile`.
- For the publication trial, run `goosew-publish` with
  `--variants trial-fast-sparse-checkout --private-plan read-plan.txt --profile`.
- The guard injection uses `goosew-publish` and
  `--variants fast-sparse-checkout --private-plan read-guard-only.txt
  --allow-rejected --profile`. The output is exact and the
  path check reports the expected rejection.
- The output matrix compares `ordinary fast-sparse-checkout` with
  `--private-plan read-plan.txt --proof --rounds 0`.
- The phase screen runs `goosew-publish` with `--variants ordinary
  mirror-indexes sparse-checkout fast-sparse-checkout --private-plan
  read-plan.txt --plan ../compile-predecessor/mirror-union.txt
  --profile --rounds 7`.
- The cold series runs `goosew-publish` with `--variants ordinary
  fast-sparse-checkout --private-plan read-plan.txt --rounds 25`.
- Analyze the matched timing series with `analyze.py REPORT SUMMARY`.
- Run `tests/output_equivalence.py` from the repository with
  `--baseline` set to the preceding `goosew-indexes`, `--candidate`
  set to `goosew-publish`, and `--jobs 8`.
