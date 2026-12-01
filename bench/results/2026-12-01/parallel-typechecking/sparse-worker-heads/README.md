# Test sparse list heads in the Blot2 workers

The workers can skip initializing 416,782 empty effect and return-root
list heads across the two Blot2 checkpoints. Both ordered joins remain
exact. This change saves less than a millisecond of packet encoding per
worker and shows no compiler speedup. The benchmark keeps the dense
worker tables as its reference.

## Keep the worker's logical indexes

The [previous packet](../body-index-publish/README.md) already omits
default rows. This experiment extends the worker's logical table length
and tracks written tail slots in a bitmap. Unwritten reads return the
usual empty head. The first write initializes just that row. Existing
prefix rows still use their original addresses and mutation tracking.
The packet encoder sorts written slots by worker ID and uses the
existing format. The coordinator uses its ordinary dense tables.

| Checkpoint and list | Logical appended heads | Written heads |
|---|---:|---:|
| `initOpen` effects | 112,250 | 314 |
| `initOpen` return roots | 114,944 | 180 |
| `complete` effects | 95,902 | 614 |
| `complete` return roots | 94,888 | 94 |

The output proof compares 39 tables after the first join and 37 after
the second. It also checks the second join after actually installing the
first, and checks both joins from the earlier launch at 548343. All
table, specialization and ordered root binding comparisons pass.
Both installs reproduce checked IR, direct Wasm64 and four warnings at
1, 4 and 8 jobs.
[Output proof](proof.json.gz) · [Audit trace](proof.log.gz) ·
[Earlier launch](earlier.log.gz)

## Compare cold Blot2 builds

Twelve rounds rotate ordinary checking, the dense worker with compact
packet tails, and sparse worker heads. Each arm uses the same Clang
23.1.5 `-O2` executable, frozen Blot2 and stdlib, and direct Wasm64
`-O0 --jobs 8` with no compiler cache. The runner is pinned to CPUs 0–7
on a Ryzen 7 7800X3D. Pure checking excludes lifetime analysis.

| Comparison | Paired pure checking change | Paired cold change | Cold wins |
|---|---:|---:|---:|
| Dense workers vs. ordinary | −1.0 ms | −7.6 ms | 7/12 |
| Sparse heads vs. ordinary | −0.4 ms | +12.3 ms | 5/12 |
| Sparse heads vs. dense workers | +0.7 ms | +34.0 ms | 4/12 |

First and second packet encoding medians move from 7.37 and 8.54 ms
to 6.86 and 8.22 ms. The second packet still reaches demand roughly
10 ms late. The 95% resampling interval for the cold change against
dense workers is −38.1 to +102.8 ms. The paired lifetime change is
+34.4 ms and accounts for most of the apparent cold regression.
[Measurements](phase.json.gz) · [Timing summary](phases.json)

## Attribute the remaining join cost

A separate seven-round run profiles the dense workers. The first join
takes a median 10.3 ms and the second 22.7 ms. The ownership phase of
the second join takes 13.8 ms. This includes waiting for the worker tape
and building the ordered ID maps. Node application accounts for 2.6 ms
and the serial row installs account for 1.9 ms. Rebuilding the effect
index takes 0.05 ms.
[Join breakdown](joins.json) · [Profile trace](merge-profile.log.gz)

The immediate experiment is to signal ownership as soon as the worker
finishes checking. The join can then build its map while rows encode.
The packet keeps a separate readiness check. The profile suggests
roughly 2–3 ms of coordinator mapping work is available for overlap.
The larger design is to publish a sealed result for each finished body
and start a dependent check as soon as its prerequisite results arrive.
The [ready-body survey](../../../2026-11-30/parallel-typechecking/ready-groups/README.md)
measures about 91 ms of checking inside early-ready groups, with an
estimated 56–68 ms of potential savings if each handoff costs 1–5 ms.
That estimate depends on proving that individual body results can
carry their effect state and specialization inputs.

## Reproduce

Generate the [encoded-index compiler and runner](../body-index-publish/README.md#reproduce).
The input C SHA-256 is
`fdda8891de181aadee68fec9c4248f37ae8ba1854776bebbe5cb736b037448b7`.
Apply [sparse-heads.py](sparse-heads.py) to the C and [run.py](run.py)
to the runner. Build with Clang 23.1.5
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the [same check script](../launch-mirror/check.sh) and the frozen input
plan with `--mirror-guards --mirror-pages --launch 9854`.

- Use `--sparse-heads --rounds 0 --plain-output` for the output and state proof.
- Use `--sparse-heads --only trial --plain-output` with the 548343 launch and
  its plan to repeat the earlier audit.
- Use `--index-bounds --compare-sparse-heads --rounds 12 --no-proof` for
  the timings.
- Use `--index-bounds --rounds 7 --no-proof --profile-parts` for the join
  breakdown. Pass the JSON and compressed trace to
  [merge-summary.py](merge-summary.py).
