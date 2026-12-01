# Packed checked-node rows in the Blot2 workers

Packing private checked-node changes trims the launch image by 25.07 MiB.
The coordinator's row-access overhead outweighs that saving. Keeping its
ordinary row layout and moving the overlay to the workers isolates the
sparser writes.

## Share the checked-node inputs

The earlier launch copied 15,548 selected pages into the guarded image at
cut 9721. This experiment leaves the original checked-node table in the
forked view and retains the other guarded tables. Ref identities and array
row indices stay stable. An inherited row gets a private 64-byte slot on
its first write. The original pages stay read-only while the overlay is
active, and the tracker handles the final partial page and appended rows.

The coordinator variant flushes changed slots before the first ordered
join. The worker variant encodes changed slots directly in the existing
node packet in original row order. Both workers still check the real
`initOpen` and `complete` bodies and the existing guards adopt their
results at the two ordered calls.

## Compare the coordinator layout

The coordinator touched 254,057 slots before the first join. It wrote
253,765 changed rows back in about 2.1 ms. The two workers touched
52,347 and 53,509 slots, then packed 51,987 and 52,812 changed rows.
They encode their changed-node prefixes in about 3.8 ms each. The launch
image copied 9,131 pages, down 6,417 from the installed control.

| Seven paired profile rounds | Launch setup median | Through second return median | Paired change through second return vs existing installs |
| --- | ---: | ---: | ---: |
| Ordinary checker | | 121.88 ms | |
| Existing installs | 8.35 ms | 114.55 ms | |
| Coordinator rows | 4.83 ms | 129.14 ms | +15.20 ms |
| Coordinator and worker rows | 4.99 ms | 131.09 ms | +15.53 ms |

A direct row lookup adds work to the hot checking path. The coordinator
uses over four times as many private slots as either worker.
[Paired profiles](phases.json) · [Phase summary](phase-summary.json) ·
[Row traffic](traffic-summary.json).

The 18-round plain repeat includes the previous executable as an
external reference. The row-access hooks remain in generated functions
when the experiment is disabled. That ordinary arm was **29.15 ms**
slower than the previous ordinary checker at the paired median, with a
resampled interval of **+13.20 to +83.14 ms**. Comparing against the
previous compiler avoids crediting the experimental arms for overhead
introduced into their own control.

| Cold arm | Wall median | Paired change vs previous ordinary | Wins of 18 |
| --- | ---: | ---: | ---: |
| Previous ordinary checker | 1,667.15 ms | | |
| Previous installs | 1,660.44 ms | +1.27 ms | 8 |
| Ordinary, packed rows inactive | 1,708.02 ms | +29.15 ms | 3 |
| Existing installs, packed rows inactive | 1,668.42 ms | +3.22 ms | 9 |
| Coordinator rows | 1,732.47 ms | +56.51 ms | 6 |
| Coordinator and worker rows | 1,681.30 ms | +47.22 ms | 6 |

The checker ran on frozen Blot2 and stdlib inputs with Clang 23.1.5
`-O2`, direct Wasm64 `-O0 --jobs 8` on CPUs 0–7 of the Ryzen 7
7800X3D, without a compiler cache or Wasm runtime. All 108 cold
outputs reproduced the expected module and warnings. All rows that
used a worker installed both checkpoints.
[Cold timings](cold.json) · [Paired summary](cold-summary.json).

The full coordinator-and-worker proof compares both ordered checker
states, including an audit of `complete` after installing the first
result. All six installs match the reference Wasm, checked IR, and
warnings at 1, 4, and 8 jobs. With worker flags disabled, the row-access
build also matches all 10,061 corpus output and diagnostic comparisons.
[Blot2 proof](both-proof.json) · [Ordinary equivalence](ordinary-equivalence.json).

## Keep the coordinator on its existing layout

The worker-only variant lets the coordinator write its inherited node
pages normally. A second variant limits node access hooks to 545
generated functions reachable from the ordered checker and runtime
callbacks. This removes hooks from 8,793 direct field accesses, 128
whole-row accesses, and 108 scalar accesses elsewhere in the compiler.

Compared with the same executable's existing installs, the focused
worker-only variant saves 3.63 ms in paired launch setup and adds
7.87 ms of coordinator kernel time before the first join. The median
minor-fault count in that interval rises from 2,358 to 5,864. The
first packet is ready 4.55 ms earlier at the paired median, and both
packets are ready before their ordered calls at the arm medians.
The window through the second return still grows **8.19 ms** at
the paired median, with a resampled interval of **+1.99 to +9.61 ms**.
The broadly instrumented worker-only variant adds **9.37 ms**.
[Worker-only profiles](worker-phases.json) · [Paired profile summary](worker-phase-summary.json).

The 12-round plain repeat establishes no cold advantage for either
worker-only variant. All 72 outputs match, and all 48 worker runs
install both packets.

| Cold arm | Wall median | Paired change vs previous ordinary | Wins of 12 |
| --- | ---: | ---: | ---: |
| Previous ordinary checker | 1,673.97 ms | | |
| Previous installs | 1,706.51 ms | +33.94 ms | 5 |
| Focused ordinary checker | 1,722.35 ms | +20.73 ms | 4 |
| Focused existing installs | 1,773.64 ms | +45.54 ms | 3 |
| Focused worker-only rows | 1,732.56 ms | +36.27 ms | 3 |
| Worker-only rows with broader hooks | 1,744.89 ms | +54.42 ms | 3 |

The focused worker-only interval against the previous ordinary checker
spans −7.25 to +73.64 ms. Its paired change against its own ordinary
arm is +24.85 ms, with a −22.98 to +64.94 ms interval.
[Worker-only cold timings](worker-cold.json) · [Paired summary](worker-cold-summary.json).

The focused worker-only proof passes both ordered audits. The six
installs at 1, 4 and 8 jobs match checked IR, Wasm, and warnings.
With the packet workers disabled, the focused binary also matches
all 10,061 corpus output and diagnostic comparisons.
[Worker-only proof](workers-proof.json) · [Focused ordinary equivalence](focused-equivalence.json).

A plan missing an inherited token page exercises the worker-only
fallback. The first result installs. The second worker rejects before
adoption, and the coordinator still emits the exact Wasm and warnings.
[Fallback result](second-fallback.json) · [Guard trace](second-fallback.log.gz).

## Implications for checker parallelism

The quickest option at this launch is to keep the existing guarded
node image. It already gives both workers time to complete and takes
8.19 ms less through the second return than the focused row variant.
Moving the mutable node table between the image, the coordinator, and
the workers mostly moves the copy and lookup costs between phases.

A larger experiment would separate immutable parsed fields from checked
fields and node additions. Independent bodies could then read shared
syntax and publish their checked fields by body, with specialization
allocation and the caller effects still applied in order. This changes
the representation and the checker, so it needs a small real-body port
to measure which reads cross the boundary. Removing the observed
7.87 ms of extra coordinator kernel work alone would roughly erase
the worker-only regression. A substantial speedup needs a cheaper
handoff across additional bodies from the roughly 280 ms of pure
checker work in these profiles.
[Original chunking screen](../../../2026-11-30/parallel-typechecking/chunking/README.md).

## Reproduce the experiment

Generate `release.c`, `goosew-release`, and `measure-release.py`
using the [previous experiment](../shared-launch-storage/README.md).
Use that experiment's pinned sources, independent root arguments,
compiler flags, and affinity. With `tmp` set to the generated source
directory and `experiment` set to this directory, build the three
layouts with the following commands.

```sh
python3 "$experiment/rows.py" "$tmp/release.c" "$tmp/rows-wide.c" --first-layout
python3 "$experiment/narrow-scalars.py" "$tmp/rows-wide.c" "$tmp/rows.c"
python3 "$experiment/rows.py" "$tmp/release.c" "$tmp/workers-wide.c"
python3 "$experiment/narrow-scalars.py" "$tmp/workers-wide.c" "$tmp/workers.c"
python3 "$experiment/checker-only.py" "$tmp/workers.c" "$tmp/focused.c"
python3 "$experiment/runner.py" "$tmp/measure-release.py" "$tmp/measure-rows.py"

for source in rows workers focused; do
  clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
    -o "$tmp/goosew-$source"
done
awk '/^T / {keep = ($2 != 4)} keep' "$experiment/../independent-early-complete/dual-pages.txt" \
  > "$tmp/without-node-table.txt"
```

Run `measure-rows.py` with the previous experiment's shared arguments,
using the independent plan for `--stream-plan` and the filtered
plan for `--node-plan`. Keep `--stream-snapshot file --first-join
writers --restore-prepare-pages full`.

- With `goosew-rows`, use `--compare-node-rows --rounds 7 --no-proof
  --profile-parts --serial-spans --prefix-trace` for the first profile.
  Use `--baseline-compiler "$tmp/goosew-release" --compare-node-rows
  --rounds 18 --no-proof --plain-output` for the cold repeat.
- With `goosew-focused`, use `--compare-workers --baseline-compiler
  "$tmp/goosew-release" --wide-compiler "$tmp/goosew-workers"
  --rounds 7 --no-proof --profile-parts --serial-spans --prefix-trace`
  for profiling. For the cold repeat use `--rounds 12 --no-proof
  --plain-output` in place of the profiling flags.
- Use `--node-rows both --rounds 0 --plain-output` or `--node-rows
  workers --rounds 0 --plain-output` for the ordered proof and
  installation matrix. The worker-only fallback uses the same
  T4 filter on the [streamed plan](../stream-adoption/stream-pages.txt)
  and runs `--only install --expect-second-guard-reject
  --plain-output` with terminal page repair disabled.
