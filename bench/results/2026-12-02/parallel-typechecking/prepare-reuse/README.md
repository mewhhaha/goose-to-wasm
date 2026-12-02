# Reuse completed Blot2 bodies after the prepare worker seeds its roots

The fourth checker worker can skip repeated project checks from
`complete`. On the early four-worker schedule, three reused
bodies cut `prepare` worker time by 27.1 ms at the paired median.
The remaining packet still arrives about 32 ms after demand and
projects 28 extra specializations. The coordinator keeps its three
previous installs and checks `prepare` in order.

## Find completed work in the early launch

The [dispatch probe](../dispatch-prepare/README.md) delivers two late
declarations independently to `complete` and `prepare`. The latter
then repeats a substantial part of `complete`. Three fresh runs on
the guarded binary record body intervals, declaration tokens, and
the installer's unique matches. Each recompiles frozen Blot2 to
the expected Wasm and warnings with the fourth packet rejected.

The producer and consumer share 963 body matches in all three traces.
Of those, 911–916 have the same source token and complete before the
consumer enters. Their exclusive time ranges from 50.0 to 54.4 ms,
with a 51.7 ms median. That is the pool of observed repeated work
before validating whether any particular effect receipt can be
reused. The bodies in the table overlap.

| Body | Median inclusive time in prepare | Minimum lead in the three runs | Identity |
| --- | ---: | ---: | --- |
| `checkProjectMode` | 28.91 ms | 40.04 ms | Independently allocated specialization |
| `runProjectChecks` | 26.06 ms | 43.10 ms | Shared declaration |
| `collectBatch` | 14.40 ms | 54.16 ms | Shared declaration |
| `project_packet_contexts.get` | 13.79 ms | 54.78 ms | Shared declaration |
| `project_packet_contexts.put` | 10.50 ms | 60.05 ms | Shared declaration |
| `publishModule` | 3.87 ms | 5.37 ms | Shared declaration |

[Overlap analysis](overlap.json.gz) · [Trace 1](reuse-profile-1.log.gz) ·
[Trace 2](reuse-profile-2.log.gz) · [Trace 3](reuse-profile-3.log.gz).

## Preserve the root-seeding boundary

The existing ready-only receipts for the two codecs work at this
earlier launch in all nine matched rounds. They reduce `prepare`
checking by 20.85 ms at the paired median, with a resampled interval
from 18.17 to 23.58 ms saved. The packet reaches demand 22.54 ms
sooner at the paired median and is still 33.29 ms late at the arm
median. The same 28 extra specialization rows cause rejection.
[Codec timings](reuse-codec-pairs.json) · [Paired analysis](codec-summary.json).

A broader recipient list initially skips `linkCheckingNames` and
other bodies before `prepare` validates the first root seeded from
the active checker. The expected 3116 root no longer links to the
same preexisting list. The checker process stops at that assertion
and the coordinator falls back to the exact ordinary result. The
runner now retains such traces and continues requiring the full
root prediction check for a successful install.
[First broader trial](reuse-cohort-parents-trace.log.gz) · [Runner](runner.py).

The new gate keeps the receiver on the ordinary path until its
existing root-seeding check has passed. The producer still publishes
eligible results as it checks. After the gate, the receiver observes
the ready-only checks and normal receipt validation. It reuses
`publishModule`, `put`, and `collectBatch` in every measured run.
The last reuse includes the repeated decoder subtree that the
codec-only arm takes at `get`.
[Gate generator](gate.py) · [Installed receipt trace](reuse-gated-smoke.log.gz).

## Check the independently allocated project bodies

The ordinary lookup scans the last 16 specialization rows. A separate
diagnostic exposes terminal slot outcomes and compares that scan with
the complete specialization table. Both lookups find the four selected
project bodies, with their producer results ready by 38.8–40.5 ms in the
short-lookup sample. Neither can reuse them. The producer declines
`checkProjectMode` at the prepared-body admission check. The other
three decline because an effect root lies outside the supported
inherited-global and formal-parameter set. Extending the lookup
changes none of those results. Both runs preserve the exact output
and three-checkpoint fallback.
[Lookup generator](lookup.py) · [Slot summary](lookup-summary.json) ·
[Short scan](reuse-lookup-short.log.gz) · [Full scan](reuse-lookup-all.log.gz).

## Time the gated reception

The same Clang 23.1.5 `-O2` binary rotates all four modes over
nine rounds on CPUs 0–7 of the Ryzen 7 7800X3D. Each fresh
eight-job process emits direct Wasm64 `-O0` without a compiler
cache or a Wasm runtime. All 36 processes match Wasm and
warnings. Each of the 27 nonordinary runs has three installs
and a guarded fourth rejection.

| Mode | Wall median | Prepare checking median | Prepare packet relative to demand | Paired wall change vs the four-worker attempt |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,503.17 ms | | | |
| Four workers, no body reuse | 1,622.57 ms | 149.31 ms | 58.83 ms late | |
| Two codec receipts | 1,587.90 ms | 120.55 ms | 30.66 ms late | −33.97 ms |
| Gated broader receipt list | 1,586.96 ms | 120.92 ms | 31.81 ms late | −34.41 ms |

The broader list saves 27.12 ms of worker checking against the
four-worker attempt at the paired median. The resampled interval
is 22.68 to 31.17 ms saved. Compared with the two codecs its
paired change is −0.68 ms, with a −5.63 to +6.46 ms interval.
Since `prepare` checks in order after the rejection, this is a
comparison of the cost of the attempted fourth result. It cannot
establish a cold speedup over ordinary checking.
[Cold fallback timings](reuse-gated-pairs.json) · [Paired analysis](gated-summary.json).

The six gated proof runs require all three receipts, the successful
root prediction, and the explicit specialization rejection.
They retain the three ordered installs and reproduce checked IR,
Wasm, and warnings at 1, 4, and 8 jobs. With worker options disabled,
the seeded executable matches 10,061 corpus output and diagnostic
comparisons against the preceding guarded compiler.
[Proof summary](proof.json) · [Ordinary equivalence](ordinary-equivalence.json).

The smaller change is to use the root gate when testing new
ready-only receipts. It allows a wider set to be examined without
replacing the known root producer, with no measured gain beyond
the codec receipts. A larger change is to give a worker a resumable
slice with a declared root and effect contract for each reused
body. That can address the other repeated and locally specialized
work. The overlap traces bound the observed work at roughly 52 ms
before synchronization and transfer; the coverage and gain of
a richer contract remain to be measured.

The [effect-root follow-up](../prepare-effect-reuse/README.md) reuses the
enclosing project checker body and measures the fourth worker again.

## Reproduce

Use the [previous four-worker setup](../dispatch-prepare/README.md#reproduce)
and its `guarded.c`, comparison runner, and frozen inputs. With
`probe` pointing to this report and `tmp` to scratch, run

```sh
python3 "$probe/gate.py" "$tmp/guarded.c" "$tmp/seeded.c"
python3 "$probe/lookup.py" "$tmp/seeded.c" "$tmp/lookup-reported.c"
python3 "$probe/runner.py" "$tmp/measure-span.py" "$tmp/measure-reuse.py"
for source in seeded lookup-reported; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

The generated seeded C and binary digests begin with
`19deb6e3d99b` and `41029bebe02f`. The lookup C and binary digests
begin with `7a5410c795fa` and `ea8c0f853e24`.

Place the binaries beside the prior report's launch wrapper and
set `GOOSE_DISPATCH_RUNNER` to the new runner. Set
`GOOSE_DISPATCH_PREPARE_FRONTIER=1` for all trials.

- For the three overlap traces use the original guarded binary with
  `--profile-overlap --only install --plain-output`. Summarize them
  with `overlap.py TRACE...`.
- The codec-only screen adds `--sibling-peers 565106,565615
  --compare-sibling-peers --rounds 9 --no-proof`.
- Use `GOOSE_DISPATCH_GATE_REUSE=1 GOOSE_DISPATCH_BINARY=goosew-seeded`
  for the four-mode screen. Pass the `both` row of [cohorts.tsv](cohorts.tsv)
  as `--sibling-peers` and `--sibling-body-tokens`, with
  `--sibling-body-mode install --compare-prepare-reuse --rounds 9
  --no-proof --plain-output`.
- For the six proof runs replace the comparison flags with
  `--only install --only-jobs 1|4|8 --output-kind ir|wasm --plain-output`.
- For the lookup diagnostic use the same cohort on
  `goosew-lookup-reported` with `GOOSE_DISPATCH_GATE_REUSE=1
  GOOSE_DISPATCH_TRACE_REUSE=1`. Set `GOOSE_DISPATCH_LOOKUP_ALL=1`
  for the full scan.
- Run `analyze.py REPORT PAIRED_HELPER` with the [existing paired
  helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py)
  to reproduce the timing summary.
