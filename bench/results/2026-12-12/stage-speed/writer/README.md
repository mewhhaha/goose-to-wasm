# Rejected Wasm writer experiment

We tested [a different way to rewrite local instructions](writer.patch) alongside the [lifetime cache](../README.md). During the last pass over local assignments, it computed the final byte count including width changes and removed instructions. It then filled one output slice and adjusted deferred offsets as it copied the remaining runs. An earlier draft skipped the last pass when no previous edit was recorded. That could miss a self-copy, so we corrected the draft before this comparison.

[Six alternating pairs per mode](paired.json) used the same frozen inputs and [harness](../measure.py) as the final comparison. These times compare the original compiler with **both** changes together. The lifetime-only run is a separate comparison. We used the backend phase within each pair to judge the writer.

| Compiler | Full build before | Full build with both | Median paired change in emission time | Faster emissions |
| --- | ---: | ---: | ---: | ---: |
| Native, one job | 1.163 s | 1.108 s | +6.0% | 1/6 |
| Native, eight jobs | 0.871 s | 0.859 s | +8.1% | 2/6 |
| wtime-aot, one job | 2.682 s | 2.786 s | +0.9% | 3/6 |
| wtime-aot, two jobs | 2.058 s | 2.066 s | −3.8% | 4/6 |
| V8, two jobs | 2.082 s | 1.988 s | −0.8% | 4/6 |

The [instruction probe](instructions.json) showed a small increase inside `wb_reuse_body` from 1.330 to 1.335 billion instructions. [Two cycle samples](cycles.json) suggested an improvement from 804 to 677 million cycles on wtime-aot. These diagnostic builds use [the counter host](../instructions.patch) with event 1 for instructions or 0 for cycles. A profile of the original guest put only 4.1% of its samples in this routine. Even a 16% saving there would be less than 1% of guest time if the rest stayed unchanged.

System load varied. We stopped a [follow-up](matched.json) when only one completed pair met the preset load limits, at most nine other busy CPUs and at most one CPU difference within a pair. That sample cannot settle the timing question. The native regression and lack of a consistent benefit on wtime-aot made the extra complexity hard to justify. The existing writer stays in use.

[Worker checks](checks.json) passed. The [qualification record](qualification.json) includes a successful unit rerun after fixing two environment issues. The temporary directory needed a copy of the Node entry point and the tests needed the absolute virtualenv interpreter path. An earlier attempt exhausted temporary storage.
