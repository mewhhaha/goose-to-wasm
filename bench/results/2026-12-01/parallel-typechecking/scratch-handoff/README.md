# Discard Blot2's temporary lists before publishing a checked body

The third Blot2 worker can discard about 3.3 MB of temporary list
rows at the earlier launch. The trimmed result also installs through
the actual at-demand body lease. Checked IR, Wasm, and diagnostics
match the ordered result. Cold compilation still favors ordinary
checking in each timed series.

The same frozen Blot2 inputs, standard library, Clang 23 `-O2`
build, and CPU affinity are used as in the
[namespace and receipt experiment](../namespace-plan/README.md).
Timings run the compiler directly with Wasm64 `-O0` and eight jobs.

## Keep the caller's live work

The checker holds temporary integer lists for call selection and
other work. A call may also append generic binding work. The probe
records the two lengths on entry and restores them on return when
the surviving lists stay within the caller's prefix. It preserves
integer work when a live type chain, active loop list, deferred use,
or pending pointee can still refer to the suffix. It preserves binding
work if the body created a contextual float record that can retain a
binding list. Caller-side temporary lookup cursors are cleared when
reclaiming integer rows.

Persistent specialization bindings are read by index and count.
Their copied `next` field referred to the temporary list. When
discarding binding work, the probe clears references into the removed
suffix and leaves the parameter, type, and literal flag in place.

At the earlier launch the worker drops 192,934 integer rows and
8,515 binding work rows. The coordinator's equivalent ordered body
drops 129,114 and 5,247 respectively. The worker's emitted packet and
shared tails together fall from **23.09 MB to 19.79 MB**. The seven
paired early runs keep the checked rows and output hashes identical.
Compared with the untrimmed early arm, the paired median cold change
is −25.6 ms and the body-to-publication change is +0.3 ms. Compared
with ordinary checking, the trimmed early arm still adds 74.0 ms.
[Early worker comparison](early-timing.json.gz).

## Install the trimmed body at demand

The at-demand lease runs the body in the worker and installs its
delta into the coordinator. The parent then resumes after the
call. The trimmed install matches the pinned checked IR, Wasm,
and diagnostics at one, four, and eight jobs. At the ordered
boundary, 92 of 95 table fingerprints agree before treating the
integer work, binding work and retained binding rows separately.
[Installed output matrix](lease-proof.json.gz) ·
[Ordered tables](ordered-reference.log.gz) ·
[Installed tables](lease-state.log.gz).

A separate run hashes the persistent bindings without their
temporary `next` field. All 4,939 bindings have the same digest
in order. With those rows accounted for, the two temporary work
tables are the remaining differences.
[Ordered normalized bindings](normalized-reference.log.gz) ·
[Installed normalized bindings](normalized-lease.log.gz).

| Nine paired cold runs | Trimmed lease vs untrimmed lease | Trimmed lease vs ordinary checking |
|---|---:|---:|
| With the two earlier worker installs | −13.5 ms | +115.4 ms |
| Isolated lease | −35.8 ms | +54.7 ms |

The nine-round isolated measurement uses the same binary and the
same exact body lease without the earlier handoffs. The whole
isolated lease takes 69.4 ms at its median, including 34.8 ms
checking in the worker, 25.2 ms packing, and 1.65 ms applying.
Trimming changes the lease's own timed bracket by about −1 ms at
the paired median. The cold differences between the two lease arms
are much larger than the local timing changes.
[Three-install timing](lease-timing.json.gz) ·
[Isolated lease timing](lease-only.json.gz).

The isolated trimmed lease samples 133.5 MB during packing, versus
42.5 MB after the two earlier installs. Its final packet is 4.78 MB
beside shared tails. That leaves a large gap between the bytes
examined and the bytes sent.
[Isolated table trace](profile-lease-only.log.gz).

## Overlap preparation

Once the canonical IDs are fixed, append relocation can run on a
native thread while the coordinator stages prefix edits, tokens,
and the other checked values. A separate option sorts the already
available coordinator ownership records before waiting for the
worker packet. The two options compose and the first respects a
one-job invocation.

Seven rotating rounds compare these options on the trimmed early
body. Table entries are paired changes from serial preparation.
The host load varies across the rounds, so the shorter stage
times are reported separately from the wall comparison.

| Change | Payload staging | Total wait and planning | Cold wall |
|---|---:|---:|---:|
| Parallel staging | −2.5 ms | −1.0 ms | +10.7 ms |
| Sort prior owners before waiting | −0.7 ms | −2.8 ms | +3.6 ms |
| Both | −3.6 ms | −2.4 ms | −94.0 ms |

The combined arm is still 216.5 ms slower at the paired median
than ordinary checking in this series. It still runs the ordered
body to audit the staged result. All 42 timed outputs and all
14 output matrix rows match the pinned values.
[Preparation timings](prepare-timing.json.gz) ·
[Preparation proof](prepare-proof.json.gz).

## Find the extra page scans

The isolated lease samples 67.3 MB of node rows to send 2.2 MB
of changed prefix bytes. The two earlier installs reduce that
node scan to 28.1 MB while leaving the emitted node ranges the
same in the two traces. Effect lists and return-root lists account
for another 22.1 MB of differences in scanned bytes.
[Isolated scan by table](scan-isolated.log.gz) ·
[Scan after the earlier installs](scan-with-earlier.log.gz).

A separate ordinary trace reaches call 629077 about 25.8 ms
before the `build` demand and call 325635 about 15.7 ms before
it. Both sites occur without the earlier workers. These are
launch windows in the ordinary checker, measured across three
runs. They bound the opportunity at those exact sites and do not
measure how long the independently launched worker would take.
[Ordinary launch clocks](profile.json.gz).

The new compiler's ordinary path also matches all 10,061 usual
equivalence cases. [Equivalence summary](ordinary-equivalence.json).

## Split huge mappings in the worker

The host uses transparent huge pages with 2 MiB PMD mappings.
An isolated worker splits the inherited mappings of large
tables by changing the protection of one base page per PMD
range and restoring write access before clearing soft-dirty.
It also marks that worker range as ineligible for huge pages
during the check. The coordinator's mappings and the shared
append tails stay in place.

Nine paired isolated-lease runs compare the same trimmed
worker with and without splitting. The emitted packet size
and changed byte counts agree in all pairs. Setup takes
2.7 ms longer at the paired median. The scan falls from
133.5 MB to 13.9 MB and packing is faster in all nine pairs.

| Metric | Trimmed lease | Trimmed lease with split mappings |
|---|---:|---:|
| Bytes sampled, median | 133.5 MB | 13.9 MB |
| Packing time, median | 25.8 ms | 6.7 ms |
| Whole lease time, median | 70.9 ms | 51.7 ms |

The paired reduction for the whole lease is 16.5 ms with a
reduction in every pair. The cold compile is 55.4 ms faster
than the lease control at the paired median. Ordinary
checking still wins the cold comparison by 23.7 ms at the
paired median, with five of nine rounds favoring it.
[Isolated split timing](split-only.json.gz). The installed split lease also matches
all eight checked IR, Wasm, and diagnostic matrix rows at one,
four, and eight jobs. [Split proof](split-proof.json.gz).

## Remaining work

An incremental path can keep the worker's smaller dirty
granularity and launch it earlier from the ordinary checker.
The current isolated lease takes about 52 ms and the earlier
ordinary launch window is about 26 ms. Enough overlap to move
some of that lease work ahead of demand could recover the
remaining cold gap. The early path also needs the durable
effect and root rows to relocate and install in order, and
its preparation adds latency.

The [direct launch experiment](../direct-build/README.md) implements this
earlier launch and measures how repeated checks delay publication.

A larger redesign would give workers private scratch and
stable identities for durable rows, with an ordered
coordinator receiving completed body state and specialization
requests. That would avoid discovering changed data by
scanning the inherited memory altogether. It requires a
closed account of the checker data that escapes a body and
a commit protocol for scope, effects, and recursive
specialization. The measured packet and wait times give
separate targets for that design.

## Reproduce

Generate the guarded C and runner from the
[namespace and receipt experiment](../namespace-plan/README.md#reproduce).
Apply `trim.py`, `prepare.py`, `scan.py`, and `split.py` in order
to obtain each successive C variant. Apply `run.py`,
`prepare-run.py`, and `split-run.py` to the runner in order.
Use the same Clang invocation and frozen inputs.

With the trim variant, use the common two-worker flags and
`--build-capture ordered-tails --trim-body-work both --rounds 0
--plain-output` for the installed proof. Use
`--compare-trim-body-work both --no-proof --rounds 9 --plain-output`
in place of the trim and proof flags for its timing. Use the
common guarded early flags and `--compare-extra-launch 629077
--compare-trim-body-work both --no-proof --rounds 7 --plain-output`
for the early measurement. For raw table fingerprints, run the
solo `--only install --build-hash --plain-output` with
`--build-capture span` and with `--build-capture ordered-tails
--trim-body-work both`.

With the prepare variant add `--trim-body-work both` to the
guarded early flags. Use `--compare-preparation --compare-extra-launch
629077 --no-proof --rounds 7 --plain-output` for the timing.
Use `--parallel-stage --prepare-priors --compare-extra-launch 629077
--rounds 0 --plain-output` for the output matrix. The prepare variant
also emits the durable binding digest in the two `--build-hash`
solos above.

Run `profile.py` on the scan variant and the same frozen inputs
for the isolated table scan and ordinary clocks. Run an
`ordered-tails` trimmed solo on that variant for the table scan
after two installs. Run `lease-only.py` on the trim variant
for the isolated lease without either earlier worker, and on
the split variant with `--compare-split` for the mapping test.
The split proof uses the installed proof flags with
`--split-worker-pages`.
