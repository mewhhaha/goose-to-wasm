# Reduce waiting at the Blot2 `prepare` join

The earlier CLI install trials spent 33–38 ms waiting for the fourth
worker to publish `prepare`. The whole join took about 50 ms. Enabling
the existing `lowerWithOrigins` and `uniqueness.explain` receipts removes
most of that wait. In the first diagnostic pair, the join falls from
41.40 ms to 16.91 ms and the packet goes from 28.11 ms late to 1.00 ms
early. The copies and ordered table updates still happen at the join.
[Original trace](cli-join-baseline.log.gz) · [Receipt trace](cli-join-both.log.gz).

## Carry the CLI result across faster worker layouts

At 1, 4, and 8 jobs the worker's CLI result replaced the serial call
with identical checked IR or Wasm64 and warning bytes. The paired
timings also included successful installs from both fast layouts. The
three successful timed installs took a median 2.34 ms. The ordinary
CLI body took a median 12.30 ms in the same arm's fallback samples.

The receipt path leaves the coordinator's entry state unchanged and
can produce different worker prefixes. Which of the other sibling
receipts are ready determines allocations before the CLI specialization.
For example, one capture reuses function `450156`, and the separately
mirrored capture reuses `326216`. The worker enters the CLI with
1,314,949 nodes in the first case and 1,330,838 in the second. The
coordinator enters with 1,620,360 in both.
[Dense capture](cli-fast-capture.log.gz) · [Mirrored capture](cli-fast-mirror-capture.log.gz).

The compiler can select among three verified frozen layouts. It
compares the worker's entry extents before publishing the chosen
layout. The coordinator uses the indicated staging and install
procedures. These retain the existing source digest, indexed rows,
relocation, and caller binding guards. A layout that misses the
entry check leaves the ordinary CLI body in control. The worker's
check still produces all the data used on install.
[Layout selector](layouts.c) · [Generator](layouts.py) · [Receipt-layout shadow](fast-shadow.json).

## Decline a late terminal packet

The ready-only arm tests both publication signals before the fourth
join touches the ordered rows. When a signal is missing, it cancels
the worker and invokes the ordinary `prepare` check. The first three
installs are retained. The final variant reaps the canceled worker
at native shutdown. The normal process-exit callback also uses the
same idempotent cleanup.
[Generator](ready.py) · [Proof and timing analysis](summary.json).

All six fallback proofs preserved checked IR and Wasm64 at 1, 4, and
8 jobs. Each retained the first three installs, canceled the fourth
in 0.65–1.08 ms, and reaped it at native shutdown. The earlier async
screen used an exit callback alone. Goose's native exit bypassed it,
so that screen measured the handoff but did not verify reaping.

## Cold Blot2 timings

Nine rounds alternated six arms with the same compiler binary at
eight jobs. Each run compiled frozen Blot2 cold to direct Wasm64 at
`-O0`. All 54 runs matched the ordinary output and warning hashes.
Differences are medians of within-round differences in milliseconds.
Pure checking excludes lifetime analysis.

| Arm | Cold wall median | Paired wall vs ordinary | Paired pure checking vs ordinary | `prepare` joins | CLI installs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 1,719 | — | — | — | — |
| Dense four-packet install | 1,764 | +50.0 | +43.0 | 9/9 | — |
| Dense, accept ready packets | 1,850 | +96.4 | +22.7 | 0/9 | — |
| Mirrored first packet and fast receipts | 1,739 | +5.1 | −0.4 | 9/9 | — |
| Mirrored, fast receipts, CLI install | 1,756 | +41.3 | +3.5 | 9/9 | 3/9 |
| Mirrored, fast receipts, CLI install, accept ready packets | 1,747 | +20.9 | +14.6 | 0/9 | 0/9 |

Mirroring and the fast receipts cut the median `prepare` join from
50.43 ms to 14.40 ms. The join improved in all nine pairs against
the dense four-packet install. Packet publication moved from 36.23 ms
late to 4.53 ms early at the median. The best median wall difference
against ordinary was still +5.1 ms, with 2/9 faster rounds. An earlier
screen showed a gain for that arm, and neither repeat confirmed it.
[Final timings](cli-final-timing.json) · [Earlier screen](cli-fast-timing.json)
· [Async screen](cli-async-timing.json) · [Paired analysis](summary.json).

The next focused experiment can target the remaining fixed cost of
the 14 ms join by publishing and validating read-only rows during the
coordinator's independent work. The observed join bounds the saving
at this boundary. A deeper change would give workers private typed
bodies and stable references into immutable declaration tables, so the
coordinator can commit specializations in order without rewriting a
layout-specific image. That requires an explicit representation for
cross-body effects and remapping and is still unmeasured.

## Reproduce

Keep the frozen inputs, launch wrapper, binding seed and CPU affinity
from the [CLI installation experiment](../late-cli-core/README.md#reproduce).
Set `probe` to this report and `tmp` to its scratch storage. Use the
`late-cli-context.c` generator output from the prior experiment.

For the new capture, run the installed CLI proof at eight jobs and
set `GOOSE_FIRST_CLI_EXPORT` to `"$tmp/cli-fast-j8"`. Enable
`GOOSE_DISPATCH_PREDECESSOR_RECEIPT`, `GOOSE_DISPATCH_EXPLAIN_RECEIPT`,
`GOOSE_DISPATCH_EFFECT_RECEIPT`, and `GOOSE_DISPATCH_RETURN_RECEIPT`
with value `1`. The selected capture uses 1,314,949 worker nodes and
81,483 worker symbols at CLI entry. The second capture uses the
1,305,668-node case from the [alternate layout](../late-cli-transfer/README.md#reproduce).
The ordinary layout uses the original `cli-context-j8` capture.

```sh
bash "$probe/rebase.sh" "$tmp/late-cli-context.c" "$tmp/cli-fast-j8" "$tmp/fast"
bash "$probe/rebase.sh" "$tmp/late-cli-context.c" "$tmp/cli-scalar-paired" "$tmp/paired"
bash "$probe/rebase.sh" "$tmp/late-cli-context.c" "$tmp/cli-context-j8" "$tmp/slow"
python3 "$probe/layouts.py" "$tmp/multi.c" "$tmp/fast/install.c" "$tmp/paired/install.c" "$tmp/slow/install.c"
python3 "$probe/ready.py" "$tmp/multi.c" "$tmp/final.c"
python3 "$probe/runner.py" "$tmp/measure-late-cli-core.py" "$tmp/measure-ready.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/final.c" -lm -ldl -o "$tmp/goosew-dispatch-cli-predecessors-final"
```

The measured final C source was `47913f7a6135524fb9f3e4b11d26a672c46b24720651ace96584ffd93a4d1d47`.
The executable was `408a9b341fd65929e23655598622e645861b98d93e8e683085bd18c98fb1cfc8`.

The timing command uses the stable-layout flags from the preceding
report, with `--cli-predecessors`. Use the single fast executable for
the first screen. For the readiness comparison select the final
executable and add `--cli-ready-only-study`. Both commands retain
`--member-dense` and `--phase-stats`. The runner varies whether
it keeps the first worker's prepared image for each arm.

For adoption proofs, enable the four receipt options and the prior
CLI install options with `--only install`. The trace records the
selected layout and the actual commit. For cancellation proofs,
set only `GOOSE_NATIVE_PREPARE_READY_ONLY=1` among the new options
and use the ordinary four-checkpoint configuration. Check both the
ready-only fallback and native reaping markers. Run `measure.py`
on the resulting JSON reports and adjacent compressed traces.
