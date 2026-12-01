# Preserve recursive effect order in parallel Blot2 checks

Checking `annotation` first in the worker eliminated the sampled
shared-storage effect mismatches in three real Blot2 bodies. The
worker and ordered `providerBlock` and `lambdaExpression` added the
same normalized effect rows. The worker's remaining allocation and
ID differences still prevent installation. Every output in this
experiment came from the ordinary coordinator.
[Effect comparisons](seeded-annotation-differences.json) ·
[Mutation comparisons](seeded-footprints.json) · [Run summary](summary.json).

## Follow the recursive call

The worker starts its check of `validateMemberRequirements` from
`mainEntry`. It enters the recursive `normalizeAssociated` region
before `annotation`. The ordinary checker enters through
`collectModuleHeaders`, `effectHeaders` and `annotation`.
At call node `216051` (`resolveImplementationValueBody`, token `384504`),
the worker reads `normalizeAssociated` while it is active and sees zero
effect rows. The ordered checker reads a finished function with 89
rows. Later `annotation` has 89 ordered rows and 77 worker rows, and
callers propagate the difference. One omitted storage root is
`associated_map_slots`.

The [baseline trace](trace.log.gz) records effect-list reads and actual
writes for eight inherited storage roots. It pairs unique call sites by
function identity, callee identity and the inherited source token.
`providerBlock` has 18 differing masks with 762 keys per lane,
`inferScheduledGlobal` has 19 with 584, and `lambdaExpression` has 3
with 352. Both tested prelude entries eliminate these differences
with the same key counts. The mask only covers effect kinds 0 and 2
on those roots.
[Baseline differences](differences.json) ·
[`effectHeaders` prelude](seeded-headers-differences.json).

## Supply a finished effect list at its point of use

The coordinator can publish a bounded immutable list once an inherited
callee returns. The worker projects the selected storage effects into
its ordinary call-effect reader when the other rows match in order.
This changes the list the worker actually reads and leaves its own
callee summaries in place.

With receipts recorded from the same frozen input, all three calls to
`pattern` within `providerBlock` take the projection, replacing 109
rows with the ordered 105. The five `annotation` reads and one
`beginGlobal` read fail the non-projected row guard. In the live run,
three `pattern` and two `annotation` reads reach the relevant effect
application before the ordered receipt is published. The four other
live reads fail the guard. The worker falls back to its own list for
both cases. [Frozen replay](frozen.log.gz) · [Live replay](live.log.gz).

## Check the write footprint and deadlines

The ordinary checker and the `annotation`-first worker produce these
body-level effects. The mutation comparison normalizes inherited IDs
and IDs allocated within a body, and retains relative prefix offsets
for inspection.

| Body | Effect rows added, ordered / worker | Integer scratch rows added, ordered / worker |
| --- | ---: | ---: |
| `providerBlock` | 3,003 / 3,003 | 6,320 / 6,232 |
| `inferScheduledGlobal` | 1,692 / 1,692 | 3,389 / 3,352 |
| `lambdaExpression` | 697 / 697 | 2,622 / 2,574 |

`inferScheduledGlobal` still has 29 unpaired effect rows on each side
when compared by relative prefix offsets. All involve IDs allocated by
earlier checks. Each of the three bodies has five ordered-only and four
worker-only variable writes. Every unmatched write touches only the
`seen` or `seen_at` flow tags. The two versions of `providerBlock`
initially see an empty slot 15 in `builtin_symbols` and set it to the
same body-relative symbol at offset 435.
[Raw captures](footprints.tar.gz) · [Remaining writes](remaining-writes.json) ·
[Capture output hashes](capture-proof.json).

The first two body-trace rounds put the `annotation` prelude at 32.27
and 35.43 ms. The full worker still finishes 13.08 and 12.66 ms after
ordered demand. The readiness model leaves 14.48 and 13.77 ms of
potential checking time to replace in smaller groups, assuming 0.1 ms
to adopt a matching group. The third round has substantially higher
CPU pressure and gives 16.34 ms by the same model. Starting at the
ordered return of `annotation` or `effectHeaders` avoids repeating the
prelude but leaves 1.11–5.04 ms in the two measured rounds. These are
body-shape estimates. They do not include verification or establish a
cold compile speedup.
[Prelude timing](seeded-timing.json) · [Return cuts](return-timing.json) ·
[Readiness estimates](readiness.json).

Checked IR, Wasm64 and the four ordinary warnings match in all 12
output-matrix runs across jobs 1, 4 and 8. The six worker cases finish
without worker diagnostics or warnings. The respective
[IR](proof-ir-8.json) and [Wasm](proof-wasm-8.json) reports at eight jobs
show the commands and hashes.

The small implementation to test next is a guarded `providerBlock`
publication at body return. Its footprint narrows remaining work to
protecting or rebuilding flow tags, remapping the builtin cache slot,
and identifying which checker lists must survive the handoff. Compare
the whole typed state before skipping any ordered work. The modeled
13.77–14.48 ms is an aggregate over several bodies, so one publication
can recover only part of it. A larger design would make the ordered
entry into each recursive group explicit and give workers finalized
summaries with stable symbol identities. That could remove duplicate
checking and raw scratch remapping across many bodies. It requires a
representation change and would need to prove specialization order,
diagnostics and checked IR against the same frozen inputs.

## Reproduce

Use the [previous report](../check-engine-lookahead/README.md#reproduce)
to generate `lane.c` with hash beginning `adc1f4c8c4d5`. Let `$probe`
point to this directory and `$tmp` to disposable storage. Keep the
frozen Blot2 and stdlib inputs and the same CPU set. These measurements
use Clang 23.1.5 `-O2`, direct Wasm64 `-O0 --jobs 8` and no compiler
cache or Wasm runtime.

```sh
python3 "$probe/build.py" "$tmp/lane.c" "$tmp/trace.c"
python3 "$probe/overlay.py" "$tmp/trace.c" "$tmp/overlay.c"
python3 "$probe/prelude.py" "$tmp/overlay.c" "$tmp/prelude.c"
for stage in trace overlay prelude; do
  clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/$stage.c" -lm -ldl -o "$tmp/goosew-$stage"
done
```

Pass the executable, frozen entry, frozen stdlib and JSON output to
`measure.py` under `taskset -c 0-7`. Run the following variants.

- Use `goosew-trace --cut 177 --trace-effects` for the recursive trace.
  Run `analyze.py` with the compressed trace and the same source's
  ordered `--wasm-stats` JSON.
- Use `goosew-overlay --cut 177 --effects-mode record --effects-path
  "$tmp/receipts.bin"` to capture the three receipts. Reuse that path
  with `--effects-mode frozen --effect-report --trace-effects`. For
  live publication use `--effects-mode live --effect-report
  --trace-effects`.
- Use `goosew-prelude --cut 177 --effect-prelude 229338 --trace-effects`
  and repeat with prelude 265628 for the mask comparisons. Use
  `--trace --rounds 3` in place of `--trace-effects` with 265628 for
  deadline estimates. For later inherited state use `--cut 177
  --cut r265628 --cut r229338 --trace --rounds 2` without a prelude.
  Pass both trace logs to the previous report's `readiness.py`.
- For the output matrix use `--cut 177 --effect-prelude 265628`,
  varying `--jobs 1`, `--jobs 4`, `--jobs 8` and `--kind ir` or `wasm`.

Use the preceding report's capture recipe with `prelude.c` and add
`GOOSE_ENGINE_EFFECT_PRELUDE=265628` to the environment. The capture
binary records both lanes for each body ID 244625, 286275 and 294074.
Apply the preceding report's `footprints.py`, then this directory's
`inspect-writes.py`, to the resulting row-file prefixes with the
same reader. To check hashes, remove `LIVE_` instrumentation lines
from the capture logs before hashing diagnostics.
