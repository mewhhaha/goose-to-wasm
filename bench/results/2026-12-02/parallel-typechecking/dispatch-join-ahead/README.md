# Prepare immutable inputs before the fourth Blot2 join

The fourth result can now arrive early enough to match it against the
already accepted `compile`, `initOpen`, and `complete` worker tapes
before the coordinator asks for `prepare`. The two local savings in
this experiment are 1.44 ms through that join and 6.86 ms at the
earlier `initOpen` join. These measurements compare with the same
four-worker executable and frozen Blot2 input.
[Previous receipt measurements](../predecessor-receipts/README.md).

## Move matching ahead of demand

The previous phase trace put the fourth join around 13 ms. Preparing
the received choices and finding the matches occupied 0.81 ms at the
median. Building the domain maps took a further 1.20 ms. The remainder
included reading the ordered state, checking and relocating entries,
publishing table edits, and releasing the packet. The fourth packet
is available early, although the coordinator is still producing part
of the ordered state needed for relocation.

At the return from `complete`, the preparation helper checks for the
existing ownership-ready marker. It reads the sealed worker tape and
the accepted worker tapes and builds the three sets of matches. It
runs concurrently with the coordinator's work between `complete` and
`prepare`. The ordered join handles matches against its live
predecessor and builds the maps in the existing order, keeping the
same conflict checks. An unready tape, single-job run, or unavailable
helper takes the ordinary matching path.
[Helper](plan.c) · [Generator](plan.py).

## Reuse the specialization owner index

The `initOpen` join showed a larger cost. Its specialization hash
table grows, and the old path clears and rebuilds the dense owner
index as well. The ownership entries before the append boundary
match. The existing guarded owner-prefix option lets the join
preserve those entries and extend the chains for appended rows while
rebuilding the hash table at its new capacity. The reused prefix
contains 1,301,828 owner entries in the measured runs. The local
smoke test reduces the index stage from 7.44 to 0.41 ms.
[Owner-prefix implementation and previous evidence](../../../2026-12-01/parallel-typechecking/stream-adoption/README.md) ·
[Control trace](prefix-control.log.gz) · [Prefix trace](prefix-probe.log.gz).

## Verify and measure

The six output checks at 1, 4 and 8 jobs install all four results
with both predecessor receipts and reproduce exact checked IR, Wasm
and warning bytes. The ordered shadow matches all 1,607,143 node rows,
113,751 symbols, and 3,327 ordered specializations. The two remaining
comparisons differ in a flow scratch tag and an empty index tail.
[Ordered shadow](planned-shadow.log.gz) · [Verifier](summary.py).

Seven rounds rotate all five arms in one Clang 23.1.5 `-O2` binary
on CPUs 0–7 of the Ryzen 7 7800X3D. The inputs are frozen Blot2 and
stdlib, and the output is uncached direct Wasm64 `-O0 --jobs 8`.
Each of the 35 builds reproduces the expected output and warnings.
All 28 worker builds install all four results.

| Change | Paired `initOpen` join change | Paired `prepare` join change | Paired pure checker change |
| --- | ---: | ---: | ---: |
| Early matching | +1.10 ms | −1.44 ms | +0.34 ms |
| Owner prefix | −6.86 ms | +0.14 ms | −0.47 ms |
| Both | −7.06 ms | +0.23 ms | −5.75 ms |

The helper finishes 1.98 ms before demand at the early-matching
arm median. It spends 0.73 ms preparing three matches and cuts the
matching work at demand by 0.45 ms at the paired median. The prefix
saves 7.22 ms in the open index stage, with a resampled interval of
6.88 to 7.31 ms saved. The combined pure-check interval against the
four-worker control is −9.73 to +3.28 ms.
[Phase rounds](planned-phase.json) · [Phase trace](planned-phase.log.gz).

The local savings did not yield a cold compile speedup. In a separate
13-round rotation using the same binary and workload, all 65 builds
reproduce the serial output and warnings. All 52 worker builds install
all four results.

| Arm | Cold median | Paired wall change vs. ordered | Paired wall change vs. worker control |
| --- | ---: | ---: | ---: |
| Ordered | 1,511.92 ms | | |
| Worker control | 1,539.66 ms | +28.54 ms | |
| Early matching | 1,542.18 ms | +36.38 ms | −7.09 ms |
| Owner prefix | 1,536.11 ms | +35.99 ms | −24.42 ms |
| Both | 1,554.76 ms | +46.45 ms | +13.54 ms |

The paired interval against the worker control is −33.51 to +25.73 ms
for the prefix and −11.97 to +12.00 ms for early matching. The prefix
is a small, guarded reduction in join work. Early matching moves a
smaller amount at the cost of one helper thread per cold invocation
and competes with the coordinator for some of the same memory.
The early path runs in 12 of 13 plan-only rounds and all 13 combined
rounds. One plan-only round misses the lower receipt as well, takes the
ordered sort fallback, and remains in the sample.
[Cold rounds](planned-cold.json) · [Cold trace](planned-cold.log.gz).

## Compare the memory layout at the end of checking

The same program state can have different physical page layouts
after a worker install. In both matched mapping rounds, the
102,857,152-byte node buffer has 96 MiB of anonymous huge pages after
the ordered check and 28 MiB after the fourth install with the
existing seam-only recovery. Effect and return-root heads each fall
from 28 to 10 MiB. Full recovery covers 84–85 two-MiB windows and
brings the node buffer back to 96 MiB. It takes 13.68–14.67 ms
in these diagnostic rounds, compared with 1.34–1.48 ms for six seam
windows. These rounds read Linux `smaps` to verify placement and
are separate from timing.
[Mapping rounds](recovery-pages.json) · [Mapping trace](recovery-pages.log.gz).

Full recovery adds 12.69 ms of pure check time against seam-only
recovery in the seven phase rounds. Later lifetime analysis gains
9.75 ms and backend emission gains 2.03 ms at the paired medians.
The lifetime interval spans −41.96 to +15.48 ms and the backend
interval spans −3.82 to +0.26 ms.
[Recovery phase rounds](recovery-phase.json) · [Recovery phase trace](recovery-phase.log.gz).

| Arm | Cold median | Paired wall change vs. ordered | Paired wall change vs. seam recovery |
| --- | ---: | ---: | ---: |
| Ordered | 1,508.35 ms | | |
| Owner prefix and seam recovery | 1,537.29 ms | +13.56 ms | |
| Owner prefix and full recovery | 1,530.04 ms | +26.00 ms | +1.58 ms |

All 60 phase and cold outputs and warnings match, and all 40 worker
builds install all four packets. Full recovery also passes the six
output checks at 1, 4 and 8 jobs. Its cold interval against seam
recovery spans −24.34 to +13.23 ms. A smaller follow-up is to apply
the owner prefix alone and retain seam recovery. A larger follow-up
is to preserve large pages through worker publication by separating
the shared read-only checker input from private writable ranges.
Matching the serial page layout without paying the collapse cost
could recover some downstream time. The potential gain there remains
an estimate.
[Recovery cold rounds](recovery-cold.json) · [Recovery cold trace](recovery-cold.log.gz) · [Verification summary](summary.json).

## Trace the loss back to the first worker

The launch diagnostic samples the coordinator before it stages the
`compile` worker, after its fork, as the ordered predecessor returns,
and on either side of the first install. All four parallel compilations
match Wasm and warnings and have the same coverage at these points.

| Coordinator point | Node buffer bytes | Node buffer on huge pages |
| --- | ---: | ---: |
| Enter the `compile` launch | 68,321,984 | 64 MiB |
| Stage the worker's sparse image | 68,321,984 | 62 MiB |
| Return from the fork to the coordinator | 68,321,984 | 62 MiB |
| Return from checking the ordered predecessor | 79,793,664 | 36 MiB |
| Before installing `compile` | 83,588,928 | 30 MiB |
| After installing `compile` | 85,832,064 | 18 MiB |

Most of the loss occurs while the coordinator checks and installs
results after the first fork. A separate two-round diagnostic
isolates the `compile` worker. With the later three workers
disabled, the node buffer has 72 MiB on huge pages at the ordered
predecessor return and 94 MiB after the last ordered body. Those
measurements fall to 36 and 28 MiB in the same binary with all
four workers. Both modes reproduce the same Wasm and warnings.
[Launch rounds](launch-pages-first.json) · [Launch trace](launch-pages-first.log.gz) · [Isolation trace](launch-pages-compile-only.log.gz).

## Separate the later workers' writable pages

The earlier two-worker launch plan preserves more of the coordinator's
huge pages. It also guards against a missing node page in `prepare`
and falls back to ordered checking for that body. Wasm and warnings
remain exact. A new plan unions page reads from all three later workers
and selects their launch windows using the coordinator's write trace.
Two further guard faults identify omissions in the access inventory.
Adding their four-page tracking granules lets all four results install.
The first successful mapping probe leaves 94 MiB of the node buffer
on huge pages after the final join with only seam recovery enabled.
[Old plan rejection](launch-pages-pair-plan.log.gz) · [Read inventory](dispatch-pages-inventory.log.gz) · [Four-install mapping trace](dispatch-expanded-2.log.gz).

The first seven timing rounds expose another missing granule when a
different sibling result becomes ready. The expanded plan passes
all six exact output checks at 1, 4 and 8 jobs. Under repeated cold
launches its guard still rejects the fourth worker in four of 13
rounds. Every rejected build checks `prepare` in order and matches
Wasm and warnings. Keeping those rounds in the sample, the sparse
snapshot saves 13.33 ms against the shared-page worker control at the
paired median, with an interval of −67.67 to +0.82 ms. It remains
13.59 ms slower than ordered checking, with an interval of −2.23 to
+37.83 ms. In the separate phase runs it saves 5.58 ms of pure
checking against ordered checking at the paired median.
[First repeat with a missing granule](private-pages-guard-reject.log.gz) · [Sparse phase rounds](private-pages-phase.json) · [Sparse cold rounds](private-pages-cold.json).

The node-only plan copies every node page in a selected window and
leaves the other tables on the original fork path. It copies 18,407
four-KiB pages in the mapping check and restores 94 MiB of node
coverage with seam recovery. This checks whether preserving the
largest buffer is enough while avoiding read coverage guesses for
nodes, symbols, and tokens.
[Node-only mapping trace](private-nodes-map.log.gz).

Across seven phase rounds, the node-only path saves 7.06 ms of
pure checking against the ordered build, with a paired interval
of 4.29 to 10.57 ms saved. It also recovers 9.14 ms of backend time
against the worker control, leaving the backend 1.62 ms slower than
ordered. The 13 cold rounds keep all four installs and change wall
time by **−20.75 ms** against the worker control and **+16.75 ms**
against ordered checking, with paired intervals of −33.95 to
+10.37 ms and −8.98 to +50.21 ms, respectively. All 60 output
and warning pairs match. The node-only snapshot takes 9.18 ms
at the cold median. The six output checks at 1, 4 and 8 jobs match
checked IR, Wasm, and warnings. The ordered shadow again matches all
1,607,143 node rows, 113,751 symbols, and 3,327 specializations,
with the same two scratch and index-tail differences.
[Node-only phase rounds](private-nodes-phase.json) · [Node-only cold rounds](private-nodes-cold.json) · [Node-only shadow](private-nodes-shadow.log.gz).

The node-only build still leaves 10 MiB of each lifetime head array
on huge pages, compared with 28 MiB in ordinary checking. Applying
full recovery after the node-only build adds 4.68 ms to the median
collapse pass in the seven phase rounds. It adds 9.44 ms of pure
checking at the paired median, and the lifetime difference is
+12.16 ms with an interval of −19.80 to +43.42 ms. In the 13 cold
rounds full recovery is 27.15 ms slower than seam recovery at
the paired median. The seam arm is 0.78 ms slower than ordered
checking, with an interval of −11.95 to +25.75 ms. Both recovery
arms install all four packets in every repeat and preserve exact
Wasm and warnings.
[Node-only recovery phase](private-nodes-restore-phase.json) · [Node-only recovery cold](private-nodes-restore-cold.json).

The node-only plan is the smaller candidate for another experiment.
It preserves the exact output without relying on the observed read
set. Removing the entire 9.18 ms median snapshot cost would still
leave part of the 16.75 ms paired cold gap in this series. The
larger option is an immutable parsed-node arena with worker-local
checked and appended rows, followed by ordered specialization
publication. It would replace the snapshot copy and move writes
out of the coordinator's inherited allocation. It changes row
allocation and checked-node consumers, and the gain remains
unmeasured. To beat the ordered build reliably, a new layout needs
to remove enough join work or cover enough additional bodies to
close the observed cold gap as well.
[Prepared node mirror follow-up](../prepared-node-mirror/README.md).

## Reproduce

Generate the [inferred predecessor-receipt variant](../predecessor-receipts/README.md#reproduce).
Using its C source and runner, set `probe` to this report and
`tmp` to scratch.

```sh
python3 "$probe/plan.py" "$tmp/inferred.c" "$probe/plan.c" "$tmp/planned.c"
python3 "$probe/runner.py" "$tmp/measure-explain.py" "$tmp/measure-planned.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/planned.c" -lm -ldl -o "$tmp/goosew-dispatch-planned"
python3 "$probe/pages.py" "$tmp/measure-planned.py" "$tmp/measure-recovery.py"
```

The C digest begins with `df73dd7f535a` and the executable digest
with `47a88e3d6294`.

Use the same frozen inputs, inherited and keyed cohorts, and launch
wrapper as the inferred variant. Select the planned executable and
the new runner.

- For the phase and cold comparisons use `--compare-prepare-reuse
  --compare-predecessor --compare-explain --compare-join-ahead
  --no-proof`. For `planned-phase` add `--phase-stats --serial-spans
  --profile-parts --rounds 7`. For `planned-cold` use `--rounds 13`.
- For `planned-proof-JOBS-KIND` enable both predecessor receipts,
  effects, and returns. Set `GOOSE_DISPATCH_EARLY_CHOICES=1` and
  `GOOSE_DISPATCH_OWNER_PREFIX=1`. Run `--only install --pack-split
  --only-jobs JOBS --output-kind KIND` for jobs 1, 4, and 8 and
  both `ir` and `wasm`.
- For `planned-shadow` use the same features with the eight-job
  Wasm scenario and `--three-audit-prepare`.
- Use the recovery runner and add `--compare-recovery` to the comparison
  arguments for the three recovery arms. Run the same phase and cold
  switches for seven and 13 rounds, respectively. For `recovery-pages`
  use `--data-pages --serial-spans --rounds 2` so the ordered sample
  reads the buffers at the fourth boundary.
- For `recovery-proof-JOBS-KIND` keep the prefix and both predecessor
  receipts from the output checks. Omit the early matching flag and
  add `--restore-prepare-pages full` at each worker count and output kind.
- Apply [launch-pages.py](launch-pages.py) to the planned C and build
  another executable with the same Clang command. For
  `launch-pages-first`, repeat the mapping diagnostic with
  `GOOSE_FIRST_NATIVE_DATA_PAGES=1` to enable tracing around the
  first fork. The diagnostic C digest begins with `9415ab207069`.
- For `launch-pages-compile-only`, use the launch diagnostic
  executable with `GOOSE_FIRST_NATIVE_DATA_PAGES=1`, enable the prefix
  and both predecessor receipts, and run `--isolate-compile-pages
  --data-pages --serial-spans --rounds 2 --no-proof`.
- Pass [the dispatch inventory](dispatch-pages-inventory.log.gz)
  to the [plan generator](../../../2026-12-01/parallel-typechecking/independent-early-complete/plan.py)
  with the [replica planner](../../../2026-12-01/parallel-typechecking/compile-predecessor/replica-plan.py)
  and `--streamed-trace` pointing to [the missing reads](guard-reads.log.gz).
  The resulting [plan](dispatch-pages.txt) begins with digest
  `4ec3469427a0`.
- For the snapshot comparisons add `--compare-private-pages` and
  `--stream-plan PLAN` to the four required comparison switches.
  Keep the corresponding phase and cold round settings. The
  six sparse output checks use `--stream-snapshot file
  --stream-plan PLAN` with the prefix and receipt flags.
- For the node-only experiment, retain only the table-4 header and
  write intervals from that plan. Use a single read interval from
  zero to the page count. Use [the resulting file](dispatch-nodes.txt)
  as `PLAN` for `private-nodes-map` and the node timings.
- To compare recovery policies with that plan, add
  `--compare-private-recovery` to the snapshot comparisons. The
  node-only proof uses the same flags as the sparse proof and the
  node-only plan. Its ordered comparison adds `--three-audit-prepare`
  to the eight-job Wasm proof.
- Run `summary.py` with the raw results directory and the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
