# Publish populated entries from worker-local indexes

The Blot2 workers keep their dense index tables while checking.
Their packets now carry only the populated append slots and the
final logical lengths. The coordinator reconstructs the tails
in its existing allocations and installs the two worker-checked
bodies in ordinary order. Together those two installs replace
2,043 serial checking frames.

## Publish indexed rows by worker ID

The format covers nine checker indexes addressed by node or symbol ID. The
new packet encodes each non-default appended row with its
worker ID. The coordinator reserves the canonical length, fills
canonical default rows, and relocates the published entries.
The old prefix patch still carries updates to existing slots.
The dense variable lookup stays directly addressable because
the coordinator uses it to find variable aliases before
publication.

The first version attempted to compress that lookup as well.
The alias reader reached its raw-tail guard before the first
join. Retaining the dense representation for that table
restores the audit. [Rejected packet](initial-reject.log.gz).

| Packet at cut 9854 | Inline, previous | Inline, compact | Total, previous | Total, compact |
|---|---:|---:|---:|---:|
| `initOpen` | 7.54 MB | 5.93 MB | 22.81 MB | 16.65 MB |
| `complete` | 9.16 MB | 7.96 MB | 24.37 MB | 18.41 MB |

Across both packets, 110,552 of 1,532,051 indexed append slots
carry explicit rows. Those tails shrink from 13.07 MB to
0.96 MB, including the indexes in the new records. The totals
above include inline and shared append bytes. The workers
use private append storage for those indexed tables, and
the receiver keeps its normal native mappings.
[Packet summary](index-summary.json).

A cached high-water mark for each ordered ID map replaces
repeated end scans across the indexed tables. This still
accounts for aliases that point backward and entries beyond
the translated range. The coordinator also fills the 8-byte
nonnegative rows and the 20-byte list heads with typed loops.
In nine matched rounds the median first join falls from 13.0
to 10.6 ms. The second join increases from 21.4 to 22.2 ms.
The second packet reaches demand 9.2 ms late in the new path
versus 7.1 ms in the dense control.

## Verify the ordered result

The 9854 proof compares 39 tables after `initOpen` and 37 after
`complete`, with zero differences. It verifies the ordered
root bindings and specialization rows. A second audit installs
the first packet and compares only the second. The earlier
548343 launch also passes both table audits. The 1/4/8-job
matrix installs both bodies and reproduces the pinned checked
IR, direct Wasm64, and all four warnings.
[Output proof](proof-9854.json.gz) · [First audit](proof-9854.log.gz) ·
[Earlier audit](proof-548343.log.gz).

## Measure the real compile

Each timing series uses the [same frozen workload and flags](../launch-mirror/README.md#measure-cold-compilation),
direct Wasm64 `-O0 --jobs 8`, and no compiler cache. The
runner pins CPUs 0–7 of an AMD Ryzen 7 7800X3D and rotates
arms with the same Clang 23.1.5 `-O2` executable. The table
uses medians of within-round differences versus ordinary
checking. Pure checking excludes lifetime analysis.

| Nine-round phase series | Publication mode | Paired cold difference | Paired pure checking difference | Cold wins |
|---|---|---:|---:|---:|
| 9854 | Dense index tails | +25.3 ms | +4.7 ms | 3/9 |
| 9854 | Compact index tails | −51.7 ms | +2.9 ms | 5/9 |
| 9854 | Compact tails and cached bounds | +3.6 ms | +3.4 ms | 4/9 |
| 548343 | Dense index tails | +7.2 ms | −0.8 ms | 3/9 |
| 548343 | Compact index tails | +9.4 ms | −1.5 ms | 3/9 |
| 548343 | Compact tails and cached bounds | +9.3 ms | −4.1 ms | 4/9 |

The 9854 compact-tail cold result comes with 47.3 ms less
lifetime analysis at the paired median. Its 95% bootstrap
interval spans −72.5 to +114.1 ms. The changed packet code
executes before lifetime analysis. The earlier launch improves
pure checking by 4.1 ms with cached bounds and stays slower cold.
[9854 data](phase-9854.json.gz) · [548343 data](phase-548343.json.gz) ·
[Timing summary](timings.json).

## Encode local index rows concurrently

A worker helper gathers the non-default rows while the
regular encoders handle the node and remaining tables. The
helper owns its temporary arrays. The worker publishes them
after joining the helper. The records, ordered IDs and packet sizes match the
serial encoder. One-job builds use the serial path.

In nine matched rounds the first and second packing times
fall from 7.21 and 8.30 ms to 5.42 and 6.29 ms at the medians.
The second packet reaches demand 8.0 ms late instead of
8.9 ms late. Compared with the same binary's serial index
encoder, the paired pure checking change is −1.2 ms and the
paired cold change is +16.2 ms. Both modes improve pure
checking relative to ordinary in this series. The async
matrix passes at 1, 4 and 8 jobs.
[Async phases](encode-phase.json.gz) · [Async matrix](encode-proof.json.gz) ·
[Earlier async audit](encode-earlier-proof.log.gz).

## Repeat without phase instrumentation

The cached-bounds version is selected by its paired pure-checking
time in the phase tests. Both plain series use the same executable,
input, cut and flags. Both install the two worker results in every
candidate run and reproduce the expected Wasm and warnings.

| Plain series | Median paired cold change | Cold wins | 95% bootstrap interval |
|---|---:|---:|---:|
| First 24 pairs | −9.6 ms | 15/24 | −15.3 to +9.2 ms |
| Second 24 pairs | +7.3 ms | 11/24 | −5.1 to +25.6 ms |
| Combined, resampling within each series | −2.0 ms | 26/48 | −9.8 to +10.8 ms |

Ordinary median wall time shifts from 1,590.3 ms in the first
series to 1,411.0 ms in the second, as other host load decreases.
The paired results leave the cold speedup unproven.
[First repeat](plain-repeat.json.gz) · [Second repeat](plain-followup.json.gz) ·
[Resampling summary](repeat-summary.json).

The selected executable passes its own 1/4/8-job output matrix
and both ordered state audits. Its ordinary path matches the
previous compiler in all 10,061 usual equivalence comparisons.
[Selected proof](selected-proof.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

The current worker still builds every dense index slot while
checking and scans it when preparing the packet. One incremental
change is to keep effect-list and return-root heads in a sparse
worker-owned table before encoding. The two tables have few direct
checker access points. On these packets, this can avoid creating
over 416,000 empty appended heads, before accounting for the
cost of sparse lookups. The existing decoder can still fill the
coordinator's ordinary ordered indexes.

The larger change is to publish body-owned rows and effect summaries
as functions finish, with stable read-only declaration IDs and a
coordinator assigning ordered specialization and scope IDs. The
second packet still arrives about 8–9 ms after demand in this series.
Recording body results during checking could move encoding and
some validation before the join, while shared dependency requests
allow workers to cover more bodies. It needs a durable representation
of body state across suspended calls and proof of ordered publication
for the expanded set.

## Reproduce

Generate the [arena experiment](../arena-backing/README.md#reproduce)
through `trace.py` and `run.py`. The input C SHA-256 is
`1363c630bc2fdcf7c96d6c85903b60350002be4c042236d995dcf9391a868aa7`.
Apply `index-tail.py`, `bounds.py`, and optionally `encode.py`
to the C. Apply this directory's `run.py`, `bounds-run.py`, and
optionally `encode-run.py` to the preceding runner.
Build with the same Clang invocation.

Use [the inherited check script](../launch-mirror/check.sh) and
supply `--mirror-guards --mirror-pages --launch 9854
--dual-hybrid-plan PLAN_DIR/hybrid.txt`. Use the earlier
launch and its pinned plan for 548343. Both configurations
retain the ordinary coordinator allocations.

- Use `--index-bounds --rounds 0 --plain-output` for the
  full matrix and `--only trial --plain-output` for an isolated audit.
- Use `--compare-index-tails --compare-index-bounds --rounds 9
  --no-proof` for the first two phase comparisons.
- With the async encoder, use `--index-bounds --compare-index-encode
  --rounds 9 --no-proof` and `--index-encode --rounds 0
  --plain-output` for its proof.
- Use the selected option in [plain-selection.json](plain-selection.json)
  with `--rounds 24 --plain-output --no-proof` for the plain repeat.

To repeat the selected matrix with the final executable, use
`--index-bounds --rounds 0 --plain-output` after applying the
async encoder to the generated C and runner. The plain follow-up
uses the same selected flag and 24 paired rounds.
