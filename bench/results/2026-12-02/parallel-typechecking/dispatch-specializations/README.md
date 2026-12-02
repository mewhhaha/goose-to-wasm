# Install the fourth Blot2 checker result in specialization order

The fourth result now installs at the early Blot2 dispatch cut.
The coordinator pairs one repeated `std::sort` specialization tree,
removing all 28 surplus rows. The ordered shadow matches all 3,327
specializations, all checked nodes, and all symbols. The four-result
schedule is still slower than ordered checking in the cold runs.

## Locate the repeated allocations

The [previous ordered shadow](../prepare-effect-reuse/effect-order.log.gz)
found 342 worker specialization rows with no predecessor alias. A
contiguous span of 32 rows belongs to the same `std::sort` tree
seen at the [earlier launch](../../../2026-12-01/parallel-typechecking/prepare-specialization-tree/README.md).
The worker has 117 unpaired rows before that span, 28 within it and
197 after it. Four of the 32 rows already have aliases. The remaining
314 unpaired rows outside the span equal the number of additions in
the ordered `prepare` call.

At dispatch, the worker creates the tree at row 1819, function
1303724. The coordinator creates it at row 1779, function 1300615.
Their 110 events have the same ordering and relative allocations
in the trace. Both allocate 1,527 nodes, 74 types and 32
specializations. Only 14 of the 28 unpaired rows have a unique
match by their currently relocated binding types, so pairing
one row at a time leaves descendants unpaired.
[Census](census.json) · [Census script](census.py).

## Project the whole tree

The projection requires the existing root specialization, function
and symbol aliases to agree, both templates to be `std::sort`,
and all root binding parameters, types and literal flags to match.
It applies the earlier allocation-tree checker to the new pair.
The checker compares corresponding event kinds, inherited or
relative function identities, and ordered extents in each allocation
domain. All 14 populated and mapped domains in the tree pair,
including 258 symbols, 229 scopes and the 32 specialization rows.
The experiment selects the root pair by row IDs on the frozen input.
It continues to use the coordinator's publication checks.
[Projection generator](projection.py).

The ordered shadow compares 1,607,143 node rows, 113,751 symbols,
and the specialization, binding and lookup tables. It verifies
33 state tables exactly. The two remaining differences are the
`seen` scratch tag in one variable row and a 1,210-entry empty
tail in the syntax index. All populated syntax-index entries
match. The diagnostic runner deliberately exits after the audit.

The six ordinary installation checks each install `compile`,
`initOpen`, `complete`, and `prepare`, and reproduce checked IR,
Wasm and warnings at 1, 4 and 8 jobs. Each confirms the larger
project receipt at the fourth worker before matching the sort tree.
The trace verifier accounts for the first compile worker's encoder
and join markers. The old verifier expected three worker packets
and reported the successful outputs as failed.
[Ordered shadow](sort-shadow.log.gz) · [Proof and analysis](summary.json) ·
[Trace verifier](verify.py) · [Runner adapter](runner.py).

## Cold and phase measurements

The same Clang 23.1.5 `-O2` binary runs all arms against frozen Blot2
and stdlib on CPUs 0–7 of the Ryzen 7 7800X3D. Cold runs use direct
Wasm64 `-O0 --jobs 8` with no compiler cache and no Wasm runtime.
All 36 outputs and warnings match and all 27 worker builds install
all four packets.

| Mode | Wall median | Paired wall change vs ordered | Prepare packet after demand |
| --- | ---: | ---: | ---: |
| Ordered checker | 1,515.40 ms | | |
| Four results, existing receipts | 1,573.46 ms | +56.13 ms | 34.87 ms |
| Four results, wider effect roots | 1,587.18 ms | +67.17 ms | 27.67 ms |
| Four results, effects and return roots | 1,551.83 ms | +36.43 ms | 24.38 ms |

The full receipt saves 8.12 ms of worker checking and 10.39 ms
through the fourth join against the existing receipts at the paired
median. Its cold wall interval against ordered checking is +2.42 to
+83.24 ms. [Cold rounds](sort-pairs-verified.json) · [Cold trace](sort-pairs-verified.log.gz).

A separate seven-round phase run measures the serial `prepare`
call at 17.29 ms. The speculative packet arrives late enough that
the fourth join takes 40.67 ms with the full receipt. Splitting
node encoding from the remaining tables reduces encoding from
12.98 to 8.39 ms and the join from 40.67 to 36.01 ms. The paired
reductions are 4.60 ms in encoding and 3.46 ms through the join.
Pure checking is still 14.08 ms slower than ordered checking at
the paired median. [Phase rounds](sort-phase.json) · [Phase trace](sort-phase.log.gz).

The separate nine-round cold split-packing run confirms that
all 18 worker builds install and all 27 outputs and warnings match.
The split arm has a 1,563.45 ms wall median, compared with
1,513.48 ms ordered. Its paired change is +59.48 ms against ordered
checking and −14.55 ms against the unsplit worker. The latter
interval runs from −46.15 to +3.55 ms.
[Cold split-packing rounds](sort-pack-cold.json).

At this cut the split packet still arrives about 23 ms after
demand, and adoption takes about 13 ms once it is ready. The
serial call takes about 17 ms. Moving the first ready part of the
prepared result forward and beginning validation while another
body is checking is a bounded change. Making the whole packet
ready by demand would save roughly 23 ms at this one join on the
phase measurements. The rest of the cold gap is outside that wait.

A larger change is to put the existing ordered allocation checks
on resumable body slices, with workers reading a shared ordered
specialization table. That would let `prepare` consume upstream
work as it is produced and leave the sort tree, and other existing
specializations, in place. It requires changing allocation and
dependency handling in the checker. The present results measure
the cost of copying and adopting these large speculative packets,
and leave the throughput of that design to be tested.

The [predecessor follow-up](../predecessor-receipts/README.md)
removes two repeated bodies and makes the fourth packet ready
before demand.

## Reproduce

Build the [previous effect-receipt variant](../prepare-effect-reuse/README.md#reproduce).
Using its returns C and runner, set `probe` to this directory,
`results` to the benchmark results root, and `tmp` to scratch.

```sh
tree="$results/2026-12-01/parallel-typechecking/prepare-specialization-tree/subtree.py"
python3 "$probe/projection.py" "$tmp/effects-return.c" "$tree" "$tmp/projected.c"
python3 "$probe/runner.py" "$tmp/measure-effects.py" "$tmp/measure-sort.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/projected.c" -lm -ldl -o "$tmp/goosew-dispatch-sort"
```

The generated C and binary hashes begin with `eeecf5e7960e` and
`c2fc8e20968f`. Use the same frozen inputs, cohort and launch
wrapper as for the previous effect experiment. Set
`GOOSE_DISPATCH_SORT_PROJECTION=1` and point
`GOOSE_DISPATCH_RUNNER` to `measure-sort.py`.

- With effects and returns enabled, use `--only install
  --three-audit-prepare` for `sort-shadow`. The process ends after
  printing the state comparison.
- With effects and returns enabled, use `--only install
  --only-jobs JOBS --output-kind KIND` for
  `sort-verified-JOBS-KIND`. Test jobs 1, 4, and 8 and both `ir`
  and `wasm`.
- For `sort-pairs-verified` use `--compare-prepare-reuse --rounds 9
  --no-proof`. The runner rotates the receipt switches per arm.
- For `sort-phase` add `--compare-dispatch-cost --phase-stats
  --serial-spans --profile-parts` and run seven rounds.
- For `sort-pack-cold` add `--compare-dispatch-cost` to the cold
  comparison. Run `verify.py` with the raw results directory
  and the [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
- Run `census.py` on the previous effect-receipt shadow trace to
  reconstruct the allocation evidence.
