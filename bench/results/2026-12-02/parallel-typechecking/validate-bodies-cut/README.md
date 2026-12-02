# Move the Blot2 checker workers to `validateModuleBodies`

The earlier launch can install the `initOpen` result with exact ordered
state. The `complete` worker declines and the coordinator checks it
serially. The launch crosses two active bodies that the later worker
needs to see as completed declarations.

The [follow-up](../late-declarations/README.md) forwards the two late
declarations and installs both results from the earlier launch.

## Find the first divergence

The previous [schedule replay](../prepared-pair/README.md#size-a-combined-launch)
puts call 635492 (`validateModuleBodies`) about 12 ms before call 9721
(`lower`). The earlier cut lets both workers start while several
Blot2 checker bodies are still open. In a traced Wasm64 run,
`initOpen` matched all 39 ordered tables and its packet was ready
21.58 ms before demand. At the later cut both workers matched,
against 39 and 37 tables respectively.

In the earlier run, the first worker spent 15.12 ms waiting on its
payload root. The second spent 14.05 ms waiting on its root input.
At the later cut those waits were 1.05 ms and 16 µs in the same
instrumented comparison. The root dependencies consume much of the
extra lead. These figures come from individual dense-snapshot
trials with origin tracing.
[Earlier trial](earlier-dense.log.gz) · [Later control](later-dense.log.gz).

The second worker's reuse branch enters `validateModuleSource` and
`checkInternalExecution`. Both appear in the 12 checker frames it
inherited. The worker reports two recursive-cycle diagnostics and
rejects its packet. Removing the coordinator's nine private frames
eliminates those backedges. It also lets the worker reopen partially
typed bodies, which generates 68 other checker diagnostics. The
coordinator's emitted diagnostics remain exact.
[Backedges](cycles.log.gz) · [Isolated stack](isolate.log.gz).

## Hand off a completed declaration

The two bodies already have explicit result types at launch. Over
about 18–21 ms, the coordinator adds the checked flag, 620 effects
to the first body and 622 to the second, and a return-root list to
each. All 1,242 effects refer to symbols present at launch, and the
two environment lists are empty. The completed return lists contain
200 and 233 rows.

The probe publishes at the return from the actual checker body.
Both frames entered before launch and had already captured the
ordinary owner logger's disabled flag, so a hook in that logger
never saw their return. The handoff validates the signature and the
local lists before copying the newly recorded rows. At the join it
would compare the copied rows to the ordered lists and alias them
to the coordinator's IDs. A missing, incomplete, or unresolved
summary keeps the existing worker rejection path.
[Return hook](frontier.py) · [Handoff](receipt.c) ·
[Unobserved return](unobserved-return.log.gz) · [First completion trace](receipt-return.log.gz).

The return roots include two symbols the coordinator created after
the snapshot's 72,945-symbol boundary. Both lists refer to ordered
symbol 76087. The first list also refers to 76145. The default guard
declines both summaries before copying anything. The worker allocates
its own symbols in those slots. This is the first failing dependency
after the completed signature and effects.
[First unresolved root](receipt-root-reject.log.gz) ·
[Full return-root inventory](receipt-root-inventory.log.gz).

The second probe searches the worker's new symbols for one unique
match on inherited name token, type, declaration node, and owner,
plus slot and flags. The completed summaries reach the worker,
which finds no match for 76087 at either call. The resolver
declines safely. The next handoff needs to supply the declaration
itself or suspend until its semantic identity becomes available.
[Worker lookup](receipt-resolve.log.gz).

## Verify fallback

For each of one, four, and eight jobs, the earlier worker installs
`initOpen` and then rejects `complete` with packet guard code 83.
The installed build emits the same Wasm, checked IR, and four
warnings as the ordinary checker. The experiment's forked diagnostic
traces write one bounded record at a time so they cannot interleave
with each other and distort the benchmark's warning digest.
[Output matrix](fallback-proof.json) · [Trace fix](logging.py).

The cold comparison rotates three configurations of the same
executable for 13 rounds at eight jobs. All 39 runs reproduce the
Wasm and warnings. Each worker arm proves the expected number of
installs. These are dense forks with no prepared image.

| Arm | Wall median | Paired median change vs ordinary | Resampled interval |
| --- | ---: | ---: | ---: |
| Ordinary | 1,516.49 ms | | |
| Early launch, `complete` falls back | 1,587.37 ms | +77.39 ms | +47.63 to +112.60 ms |
| Later launch, both install | 1,568.66 ms | +38.40 ms | +28.48 to +56.40 ms |

The early cut loses to ordinary checking in every round and to the
later cut in 11 of 13 rounds. The existing [prepared-image run](../prepared-pair/README.md#warm-both-result-packets)
remains the strongest measured cold comparison for the later pair.
[Cold runs](fallback-compare-verified.json) · [Paired analysis](fallback-compare-summary.json).

## Continue at the dependency boundary

A narrow next experiment can publish the two late declarations with
the return roots and verify their types, scopes, and ordered aliases.
This adds cross-snapshot validation work. Its performance ceiling
is the earlier cut's roughly 12 ms of scheduling lead, before
accounting for the existing root waits. The bodies finish about
20 ms after the early launch.

The larger path is to schedule checker work with private recursion
stacks and stable identities for its published semantic results.
A worker should suspend the dependent call while unrelated work
continues, then resume after the signature, effects and roots are
sealed. This reaches more of the checking window and requires
changes to state ownership and ordered installation. The case here
provides a concrete test of the boundary. Its effect on cold time
still needs measurement.

## Reproduce

Start with `warmed-stripes.c` (SHA-256 prefix `95900dae25a3`) and
`measure.py` from the [prepared pair](../prepared-pair/README.md#reproduce).
Use its Clang build settings, frozen Blot2 and stdlib inputs, and
CPU affinity. The probes run cold direct Wasm64 emission at
`-O0` without a compiler cache or Wasm runtime. Set `probe` to
this report and `tmp` to scratch storage.

```sh
python3 "$probe/cut.py" "$tmp/warmed-stripes.c" "$tmp/cut.c"
python3 "$probe/cycles.py" "$tmp/cut.c" "$tmp/cycles.c"
python3 "$probe/isolate.py" "$tmp/cycles.c" "$tmp/isolate.c"
python3 "$probe/frontier.py" "$tmp/cycles.c" "$tmp/frontier.c"
python3 "$probe/receipt.py" "$tmp/frontier.c" "$tmp/receipt.c"
python3 "$probe/logging.py" "$tmp/receipt.c" "$tmp/receipt-roots.c"
python3 "$probe/runner.py" "$tmp/measure.py" "$tmp/measure-cut.py"
```

The final listed C source and Clang 23.1.5 binary have SHA-256
prefixes `0b859e07e377` and `bc94dcd5a67a`. The alternating
cold comparison and early diagnostic traces saved their own
compiler hashes.

Use the prepared pair's base arguments with `--launch 635492`,
`--first-join writers`, `--stream-pack both`, and the same root-input
and root-scope parameters. Use the dense fork by omitting the
stream snapshot plan, prepared file and packet warmer.

- Use `--only trial --early-origin` with the cut binary. Use `--launch
  9721` for the later control.
- Set `GOOSE_EARLY_CYCLE_PROBE=1` with the cycles binary. Use the
  isolate binary with this setting and `GOOSE_EARLY_ISOLATE_STACK=1`
  for the private-stack probe.
- Set `GOOSE_EARLY_FRONTIER_IMPORT=1` with the receipt-roots
  binary to test completed summaries. Set
  `GOOSE_EARLY_FRONTIER_RESOLVE=1` to also search the worker's local
  declarations. Use `--only trial --expect-early-second-reject
  --plain-output`.
- Use `--only install --expect-early-second-reject --plain-output`
  for each combination of `--only-jobs` (1, 4, 8) and
  `--output-kind` (ir, wasm), with the receipt turned off.
- Use `--compare-launch 9721 --expect-early-second-reject
  --rounds 13 --no-proof --plain-output` for the dense cold
  comparison. Pass its JSON to `summarize.py`.
