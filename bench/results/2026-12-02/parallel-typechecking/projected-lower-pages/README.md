# Give the Blot2 lower worker a private input image

Copying the pages read only by `lower` avoids **2,124 coordinator faults**
at the paired median. The coordinator spends 2.57 ms packing the image
and reaches the final `compile` install with a longer wait. The measured
pure-check change is +3.45 ms against the trimmed two-worker reference.
The private image remains an experimental option.
[Matched phase runs](phase.json) · [Paired analysis](phase-summary.json).

## Select and transport the pages

The [two-worker access traces](../compile-snapshot/README.md#adopt-two-independent-workers)
identify 2,138 pages that the coordinator writes and only `lower` reads.
These pages total 8.35 MiB across 358 ranges. Bridging gaps of up to
seven pages, as long as `compile` never reads the gap, packs 10.02 MiB
into 146 ranges. The extended plan covers 5,352 coordinator writes
instead of the previous union plan's 3,199. It omits 21,926 pages in 234
ranges, including the private copies.
[Exact grouping](project-0.json) · [Bridged grouping](project-7.json).

The coordinator gathers the selected bytes into a sealed `memfd` before
fork. It applies `MADV_DONTFORK` to the extended plan, then restores its
own original advice after the fork. The first child reserves every hole
as inaccessible. The `lower` child maps just its copied pages privately
at their expected addresses. The `compile` child keeps those pages
inaccessible. Live table geometry is checked before copying or omitting
anything. A packing or geometry failure takes the original omission path.
[Plan generator](plan.py) · [Copy and map implementation](projection.c).

The ordinary, trimmed and private-image arms produce identical Wasm,
warnings and raw specialization, binding and lookup tables. Both worker
arms install in the same order. Forcing a read from a projected hole
before it is mapped retires `lower`. The coordinator checks `lower` in
order and still installs `compile`, with the same Wasm, warnings and
ordered tables.
[Exact output proof](proof.json) · [Guard rejection](reject.json).

## Compare costs

Nine rotating rounds use one Clang 23.1.5 `-O2` executable, frozen
Blot2 and stdlib inputs, CPUs 0–7 of an AMD Ryzen 7 7800X3D, and direct
`-O0` Wasm64 with eight jobs. There is no compiler cache or Wasm host.
The reference and projected arms use the same 20 ms wait budget at
both installs. All 27 outputs and warnings match and both worker
arms install all 18 results.

| Cost | Trimmed pair median | Private image median |
| --- | ---: | ---: |
| Coordinator prefix faults | 10,429 | 8,308 |
| Coordinator prefix system CPU | 21.11 ms | 21.63 ms |
| Pack private image | | 2.57 ms |
| Map image in lower worker | | 0.24 ms |
| `lower` install | 5.37 ms | 2.67 ms |
| `compile` wait | 6.81 ms | 9.52 ms |
| `compile` install, including wait | 10.49 ms | 15.32 ms |

Relative to the trimmed pair, the projection improves prefix faults
in all nine rounds and changes prefix system CPU by +2.50 ms at
the paired median. Its pure-check interval spans −3.60 to +10.24 ms.
The full wall comparison is +5.96 ms with an interval of −39.52 to
+15.52 ms. The two-worker reference already has a ready `lower` result.
Moving the coordinator through that join faster can shift time into
the wait for `compile`. The existing ordered trace measures 10.19–10.94 ms
inside `effectHeaders` before either worker starts. Launching the
`compile` worker at entry could use that time, if the earlier input
still checks enough of the same body without a larger install cost.
[Ordered body trace](../body-schedule/README.md).

## Reproduce

Generate `pair-omit.c` and the raw and sparse two-result plans from
[the snapshot experiment](../compile-snapshot/README.md#reproduce).
Set `study` to this directory and `tmp` to scratch storage.

```sh
python3 "$study/build.py" "$tmp/pair-omit.c" "$tmp/projection.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/projection.c" -lm -ldl -o "$tmp/goosew-projection"
python3 "$study/plan.py" COMPILE_TRACE LOWER_TRACE "$tmp/project-7.txt" \
  "$tmp/project-7.json" --gap 7
```

Run the [probe driver](../lower-body-batch/probe.py) with the same frozen
entry, library, output hashes and two-packet plans as before. Set
`GOOSE_LOWER_CONTINUE_COMPILE=1`, `GOOSE_LOWER_COW_WINDOW=1`, and
`GOOSE_LOWER_COW_PLAN` to the original union plan. Point
`GOOSE_LOWER_COW_PROJECT` at `project-7.txt`. Use
`ordinary install:alternate install:fast-wait --stats --rounds 9` and
`--install-at effects --install-worker compile-pair-omit-project
 --alternate-worker compile-pair-omit --alternate effects COMPACT_DIR
 --alternate-wait --wait-us 20000`. For the output proof use `--state
 --require 2` with a 50 ms wait budget. For the guard proof set
`GOOSE_LOWER_PROJECTION_REJECT=1` and allow one ordinary fallback.
