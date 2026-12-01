# Reuse Blot2's native-assets check with its dependencies

The early build worker now consumes the native-assets `prepare` receipt
and checks 275 fewer body entries. In nine matched rounds the packet
published **7.5 ms earlier** at the paired median. It still arrived a
median **48.3 ms after demand**. The ordinary checker remains faster
on the cold workload.

## Reconstruct the missing locals

The [direct launch experiment](../direct-build/README.md) found that
`prepare` could send its effects and return roots, but the worker had
yet to allocate a local referenced by an effect. That local belongs to
a specialization of `native_assets.goose:73` (`copyDefinition`).

The worker now uses the receipt's specialization key to identify the
original function, type parameter, and unique matching type in the shared
launch prefix. It calls the ordinary specializer, checks the resulting
owner key, and resolves the local again by source and slot. The next
missing local belonged to a second generic specialization. Replaying
both succeeded, then `prepare` still failed because another local was
owned by the unchecked `native_assets.goose:87` declaration
(`reusable_`). The second probe checks that declaration with the
ordinary checker. All three checks run in the isolated worker. The
receipt applies 75 effects and three return roots once its local and
return-root checks pass.
[Generic-only rejection](replay-smoke.log.gz) · [Complete replay](closure-smoke.json.gz).

The worker's body-entry count falls from 1,956 to 1,681 and its extra
source-backed entries fall from 1,096 to 825. The ordinary call still
checks 850 entries. Adding the existing `checkModule` receipt brings
the worker to 1,661 in a separate run. The two successful receipts play
back 75 and 736 effects respectively.
[Source origins](closure-origins.json.gz) · [Combined run](combined-smoke.log.gz).

## Cold timing and worker cost

The ordinary arm and both direct arms use the same Clang 23.1.5
`-O2` executable, frozen Blot2 sources and standard library, eight
jobs, and CPUs 0–7 of an AMD Ryzen 7 7800X3D. Each round rotates the
three arms. All compiles emit direct Wasm64 `-O0` without
`--cache-dir`. Both direct arms split worker mappings and use the same
receipt deadline. The candidate adds the dependency replay. The
ordinary wall median is 1,725.7 ms.

| Median stage | Receipt without replay | Receipt with replay |
|---|---:|---:|
| Launch to demand | 58.1 ms | 58.1 ms |
| Worker body check | 93.4 ms | 86.3 ms |
| Worker body user CPU | 61.1 ms | 61.1 ms |
| Worker body kernel CPU | 25.9 ms | 21.0 ms |
| Worker body minor faults | 15,310 | 13,869 |
| Packet ready after demand | 55.9 ms | 48.3 ms |
| Packet ready after ordered finish | 29.5 ms | 22.9 ms |
| Paired cold difference vs ordinary | +92.5 ms | +114.5 ms |

The worker applied the receipt in all nine rounds. It spent 6.4 ms less
kernel CPU in the worker check at the paired median. The candidate's
cold time changed by −24.9 ms at the paired median against the other
direct arm. Both arms still run the ordered body, and each beat ordinary
cold time in only one round. The paired medians use a separate
within-round difference for each comparison.
[Individual timings](closure-timing.json.gz) · [Timing summary](closure-timing-summary.json).

A separate five-round charge probe at later cut 325635 finds a similar
body count in the two processes, 870 worker entries and 850 coordinator
entries. Median user CPU is 38.2 ms in the worker and 18.9 ms in the ordered
check. Median kernel CPU is 12.1 and 7.9 ms, with 7,478 and 3,908 minor
faults. The packet misses ordered finish by 10.4 ms at the median.
Removing the extra measured kernel CPU alone would leave a gap even
before installation. The measurements do not identify the source of the
extra user CPU.
[Later probe](late-charge.json.gz) · [Later summary](late-charge-summary.json).

## Verify and inspect the next dependency

At one, four, and eight jobs, the worker applies `prepare` and publishes
with zero diagnostics. The ordered check produces identical checked IR,
Wasm, and warnings in all six rows. `checkModule` is applied in five
rows and falls back once. With the new mode disabled, 10,061 usual
equivalence cases match the previous direct compiler.
[IR, eight jobs](output-ir-j8.json.gz) · [Wasm, eight jobs](output-wasm-j8.json.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

The extended audit permits the combined receipt packet to arrive and
projects its state against the ordered build. The specialization and
binding counts reach the ordered totals of 411 and 491. The audit still
finds 278 excess nodes, 11 excess types, and four missing return roots.
These differences keep the packet out of the coordinator's output.
[Full projection audit](projected-audit.log.gz).

The next largest repeated source subtree has 118 entries under
`reuse/project_check_factory.goose:21` (`checkProjectMode`). The
coordinator and worker use IDs 1487327 and 1518443 respectively in the
combined trace. Their specialization keys agree word for word, including
the original declaration and the bound concrete type. The current receipt
routing only accepts a common function ID. Keyed routing for a
specialization created after launch would let the worker request this
known duplicate before its body. The result would still need validation
against the worker's local types, effects, and return roots. The 118 entries
measure the size of this subtree, with its time savings still unknown.
[Specialization keys](keyed.log.gz).

The [keyed specialization experiment](../keyed-specialization/README.md)
routes the result across those two IDs and measures the saved work.

A larger change can use the same specialization identity to assign
each body to one worker, with workers owning scratch data and the
coordinator committing durable results in order. It would also replace the
fork and inherited-page scan. The later-cut probe shows why that work
matters even after cutting most duplicate body entries. This requires
identifying the checker state that escapes a body and proving that workers
can suspend and resume around shared dependencies.

## Reproduce

Generate the returns C from the [direct launch experiment](../direct-build/README.md#reproduce).
Apply [replay.py](replay.py), [declaration.py](declaration.py), [charge.py](charge.py)
and [identity.py](identity.py) successively. Build each required variant
with the same Clang command. Use [run.py](run.py) on the direct launch
runner and pass the same compiler, sources, standard library, fixture
module and output arguments.

For the matched series select the charge variant and use the flags below.
For frame traces and generic-only rejection add `--trace-frames` and use
the replay variant for that rejection. Use `--replay-owner` in place of
`--compare-replay` for a single replay arm.

```text
--launch 363316 --split --no-audit --late-receipts --inherited 363250
--peer-function 96917 --peer-return-roots 96917 --compare-replay
--trace-charge --rounds 9 --peer-wait-us 50000
```

Add `--peer-function 446287` for the combined run. On the identity variant,
add `--trace-key-source 2036:reuse/project_check_factory.goose` for the key
trace. Use `--project --allow-rejected --audit-wait` in place of
`--no-audit` for the full projection. The audit can wait up to 200 ms
for the packet and is excluded from the timing series.
