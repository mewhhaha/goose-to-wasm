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
- Run `summary.py` with the raw results directory and the
  [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
