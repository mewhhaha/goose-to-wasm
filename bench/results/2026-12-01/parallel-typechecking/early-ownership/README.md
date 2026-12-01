# Overlap ordered ID mapping with Blot2 packet encoding

The independent workers now have an experimental ownership-first
publication mode. The coordinator can match the sealed allocation
records and prepare canonical ID maps while the worker is still
encoding its rows. The second join is about 2 ms faster in the
phase comparison. Both ordered installations still replace 2,043
checking frames across `initOpen` and `complete`.

## Keep the two readiness checks separate

The [join profile](../sparse-worker-heads/joins.json) attributes
13.8 ms of a 22.7 ms second join to waiting for the worker and
mapping its ownership tape. Previously the worker signaled the tape
after packing its rows. At the terminal checkpoint the tape is already
sealed, so the worker can publish it first. The coordinator reads the
packet only after its separate ready signal. If the packet closes early,
the coordinator rejects the worker result before applying rows.

The change applies to the two independent terminal workers. Open
streaming checkpoints still encode and publish their tape in the prior
order. Matching scopes, declarations and specialization IDs and the
ordered state installation use the same code in both arms.

## Measure how much work overlaps

All comparisons use one Clang 23.1.5 `-O2` executable, frozen Blot2
and stdlib, and direct Wasm64 `-O0 --jobs 8` with no compiler cache.
The runner pins CPUs 0–7 of an AMD Ryzen 7 7800X3D. Pure checking
excludes lifetime analysis. Each delta below is the median of
within-round differences versus the corresponding packet-first arm.

| Index encoding | Second tape arrival | Second join | Pure checking | Cold wall |
|---|---:|---:|---:|---:|
| Serial, 12 rounds | −7.48 ms | −1.99 ms | −2.33 ms | +6.54 ms |
| Concurrent, 9 rounds | −5.67 ms | −1.82 ms | +4.72 ms | −30.39 ms |

With serial index encoding, the coordinator receives the second
tape about 2.6 ms after demand and the packet about 10.8 ms after
demand. This leaves time for 2.7 ms of map construction between
the two signals. Median second join time moves from 21.93 to
20.34 ms. The first join changes by −0.24 ms at the paired median.
The two cold intervals against their respective packet-first arms
are −14.3 to +53.4 ms and −50.0 to +45.5 ms.
[Phase data](phase.json.gz) · [Overlap summary](ownership.json) ·
[Concurrent encoding](combined-ownership.json) · [Timing summary](phases.json)

## Repeat plain cold compilation

The serial index encoder with ownership-first publication was selected
for two plain 24-pair runs against the same executable's ordinary
checker. Both variants emit the same Wasm64 and warnings in every pair.
The plain runs leave phase statistics off.

| Cold series | Paired median wall change | Wins | 95% resampling interval |
|---|---:|---:|---:|
| First | −7.5 ms | 14/24 | −44.1 to +13.0 ms |
| Second | +16.3 ms | 8/24 | −11.7 to +42.0 ms |
| Combined | +2.4 ms | 22/48 | −16.1 to +16.6 ms |

The ordinary path's median shifts from 1,555.4 to 1,487.6 ms
between the series. Resampling for the combined interval stays
within each series. The overlap reduces the second join and the
branch still lacks a repeatable cold speedup.
[First series](plain.json.gz) · [Second series](plain-repeat.json.gz) ·
[Resampling summary](repeat-summary.json)

## Check the ordered result

The 9854 proof checks 39 and 37 tables with zero differences,
including specialization order and root bindings. A separate
audit verifies the second join after installing the first.
Checked IR, direct Wasm64 and four warnings match across 1, 4 and
8 jobs. The concurrent index encoder passes the same matrix. Both
ordered audits pass at the earlier 548343 launch with that encoder.
[Serial proof](proof.json.gz) · [Concurrent proof](combined-proof.json.gz) ·
[Earlier audit](earlier.log.gz)

The abandonment test exits immediately after the second worker
signals ownership. The coordinator keeps the completed first
installation, rejects the closed second packet, and emits the same
Wasm64 and warnings. An exploratory host build at Clang `-O0`
rejected the worker before the planned interruption. The passing
test uses the same host optimization as the benchmark.
The executable with experimental modes disabled also matches
all 10,061 usual output and diagnostic comparisons.
[Abandonment check](abandoned.json.gz) · [Failure trace](abandoned.log.gz) ·
[Separate unoptimized-host trace](abandon-host-o0.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json)

## Next measured opportunity

The early tape is a small opt-in join improvement. In these runs,
the coordinator still waits about 10 ms for the second packet at
demand with serial encoding. The two workers' tapes also match
218 allocation events as duplicated at the second join. Matching
events is evidence of overlap in their work. It does not time the
cost of those events.

Instrument those paired events during checking to find the biggest
repeated subtree. A worker can send a sealed body result while it
continues checking the rest of the group. A receiving worker can
then validate the effect and specialization inputs before reusing
the result. This would remove duplicate checks and give the
coordinator smaller results to install closer to demand. It requires
versioned body state and ordered ID assignment for each publication.
The [ready-body measurements](../../../2026-11-30/parallel-typechecking/ready-groups/README.md)
show about 91 ms of checking in ready groups on the larger workload.
That window is the measured opportunity. The attainable cold gain
depends on publication costs and verified reuse.

## Reproduce

Generate the [encoded-index compiler and runner](../body-index-publish/README.md#reproduce).
The input C SHA-256 is
`fdda8891de181aadee68fec9c4248f37ae8ba1854776bebbe5cb736b037448b7`.
Apply [publish-owners.py](publish-owners.py) to the C and
[run.py](run.py) to the runner. Build with Clang 23.1.5
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the [same check script](../launch-mirror/check.sh) and the frozen input
plan with `--mirror-guards --mirror-pages --launch 9854`.

- Use `--index-bounds --early-ownership --rounds 0 --plain-output`
  for the proof.
- Use `--index-bounds --compare-early-ownership --rounds 12 --no-proof`
  for the phase comparison. Pass its JSON and compressed trace to
  [ownership-summary.py](ownership-summary.py).
- Replace `--index-bounds` with `--index-encode` to test the concurrent
  encoder. Use nine timing rounds for that comparison. For the earlier
  audit change to the 548343 launch and its plan, adding `--only trial`.
- Use `--index-bounds --early-ownership --rounds 24 --plain-output --no-proof`
  for the plain comparison.

For the abandoned-packet check, apply [test-drop.py](test-drop.py) to
the generated C and build that variant with the same Clang invocation.
Use `--index-bounds --early-ownership --only install
--expect-abandoned-packet --plain-output`. The control still expects
both worker installs.
