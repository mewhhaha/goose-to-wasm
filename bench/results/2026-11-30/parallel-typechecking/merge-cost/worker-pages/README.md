# Prepare writable tables in the forked worker

The forked worker can take writable copies of the hot tables before
it checks `complete`. The coordinator gets on with its regular check
and uses no page preparation or mapping repair. This keeps a single
parse and may let the coordinator keep its original huge pages where
the worker's copy finishes before the corresponding coordinator writes.
Only the worker's mappings change. Its logical state and the ordered
handoff are the same as in the [original experiment](../README.md).

The initial address test covered only four windows because the node
array starts inside a huge-page boundary. The corrected probe uses the
same 2 MiB windows as the coordinator restoration experiment and covers
40 windows. The worker takes **23.9 ms** to prepare them at the median.
The mapping probe finds **60 MiB** of node huge pages after installation,
compared with 30 MiB in the initial four-window probe and 92 MiB in the
ordinary compiler. It verifies all 37 durable tables and 173,153 ordered
root lists by content.
[Four-window mapping trace](worker-pages-install.log.gz) ·
[Corrected mapping trace](worker-pages-aligned-install.log.gz) ·
[Ordered-state audit](worker-pages-aligned-audit-second.log.gz).

| Variant | Median cold wall | Paired cold change | Paired pure checking change | Median packet arrival |
|---|---:|---:|---:|---:|
| Ordinary | 1,684.8 ms | — | — | — |
| Coordinator preparation and asynchronous repair | 1,722.9 ms | +28.1 ms | +7.4 ms | 18.5 ms early |
| Worker writable-page preparation | 1,719.5 ms | +23.7 ms | +18.0 ms | 8.9 ms late |

All 39 rows pass in eight matched rounds with exact IR, Wasm, and
ordered diagnostics at one, four, and eight jobs. The worker's new
copies consume the earlier packet lead and leave the cold regression.
[Matched comparison](worker-pages-paired.json.gz).

## Copy independent ranges in parallel

The worker splits the aligned node portion into four ranges and copies
those ranges, types, and symbols into new anonymous mappings. Each
successful copy replaces the corresponding inherited range at its
original virtual address. The worker starts change tracking after all
six copies finish. No compiler pointers or table contents change.

This reduces preparation to a **5.4 ms** median and restores a **14.9 ms**
median packet lead. The coordinator retains **62 MiB** of node huge pages
in the mapping probe. Its prefix still uses 20.4 ms of system time and
the join takes 14.5 ms. In twelve matched rounds, median cold wall is
1,759.4 ms and the ordinary compiler is 1,739.3 ms. The within-pair wall
median is **41.8 ms slower**, with three wins. Pure checking is 8.6 ms
slower at the paired median. All 32 rows pass, including the 37-table
ordered audit and identical checked IR, Wasm, and diagnostics at every
job setting. [Paired results](worker-copy-paired.json.gz) ·
[Mapping trace](worker-copy-install.log.gz) ·
[Ordered-state audit](worker-copy-audit-second.log.gz).

The packet arrives early enough to move some mapping and row preparation
before demand. The 14.5 ms total join bounds that incremental saving.
A larger path is to share immutable parsed syntax and signatures while
allocating mutable checker state privately from the start. That would
address both the copied pages here and the comparable parsing penalty
in the [independent frontend](../private-frontend/README.md). It requires
separating checker mutations from parser-owned rows and preserving ID
assignment at ordered publication. The archived runs verify the handoff
on this workload and put a cost on each isolation mechanism.

## Reproduce

Generate the [private worker scheduling compiler and runner](../private-frontend/README.md#reproduce).
Apply [worker-pages.py](worker-pages.py) to that C and
[worker-pages-run.py](worker-pages-run.py) to that runner. For the
four-window mapping diagnostic, use [worker-pages-unaligned.py](worker-pages-unaligned.py)
in place of `worker-pages.py`. For the parallel copy, apply
[worker-copy.py](worker-copy.py) and [worker-copy-run.py](worker-copy-run.py)
after the aligned versions. Build each variant with Clang 23.1.5
using the existing native compiler flags. Pin CPUs 0–7 for every run.
Each timing arm uses direct `-O0` Wasm64, eight jobs and no compiler cache.
Use the same five runner arguments and these common options.

```sh
--freeze --ordered-prelude 362578,1021135,1020802 \
  --root-audit --split-apply --launch 9721
```

For the writable-page comparison use `--rounds 8 --async-collapse
--prefault-plan prefault-smallpages.txt --compare-worker-pages`. For
parallel copy use `--rounds 12 --worker-copy`. For diagnostic mapping or
audit runs add `--data-pages` and `--only install` or `--only audit-second`.
