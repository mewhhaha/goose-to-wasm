# Retain a Blot2 check while waiting for an ordered callee

This experiment starts the private member checker at the ordered
`effectHeaders` or `lambdaExpression` return. A worker about to check
a selected inherited callee can receive the coordinator's live effect
and return-root summary. It waits at the actual call on its existing
stack. It verifies the callee identity and inherited signature and uses
the existing effect receipt checks before applying the packet. Its caller,
checked frame count, and specialization count remain the same across the
wait and import. A late or rejected receipt leaves the private worker to
check the callee itself.

The ordered compiler still checks the member bodies. None of the observed
member results enter the coordinator's state. The original four live
checkpoint installs remain active in all runs.
[Broker](broker.c) · [Integration](build.py).

The body names follow the [compiler's function map](../member-ordered-install/names.json).
The runner's `infer` selector and the recorded readiness keys retain
their historical spellings and refer to the `lambdaExpression` cut.

## Identify repeated work

The four initial routes correspond to the first inherited mismatches in
the [ordered return probes](../ordered-member-cut/README.md#identify-the-first-divergence).
From the `effectHeaders` cut, the worker checking `lambdaExpression`
starts with 837 body frames and 322 specializations. The four summaries
all resume in the 25 ms mode, reducing the frame count to 832. The first
call waits 11.45 ms. With a zero wait in that sample, no summaries are
available and the worker checks all 837 frames itself.
[Trace control](member-broker-headers-trace.log.gz) · [Ready-only run](member-broker-headers-0.log.gz) · [Bounded run](member-broker-headers-25.log.gz).

In that worker tree, `shorthand` encloses 821 of the 832 frames. Adding
its receipt alone mostly moves this work to a later call to `expression`.
Including the latter receipt in the wider plan reduces the worker to
**43 frames and 13 specializations** in the eight-job sample. The 13
specialization keys, in order, match the ordered body's token, declaration
kind, binding count, and raw binding hash. The ordered body checks 38
frames. Worker IR is still private and has additional frames, so matching
keys alone cannot justify publishing it.
[Wider plan sample](member-broker-wide-headers-16-25.log.gz) · [Shorthand only](member-broker-wide-headers-5-25.log.gz).

The wide worker waits 23.57 ms for `expression` and finishes 24.77 ms
after ordered demand in this sample. The checked body takes about 2 ms
on the coordinator. At that call the coordinator is already checking
`expression`. Its nested calls execute as recursive backedges, reading
the effects available at that point. The worker's original snapshot
contains neither the active frame nor those effects. Waiting on the
finished callee reconstructs enough of the check to match specialization
keys, but puts the packet on the wrong side of demand.
[Ordered context example](member-broker-proof-8-wasm.log.gz).

Using the later `lambdaExpression` cut still leaves extra
specializations in `providerBlock` and `inferScheduledGlobal`. The matched
15 ms probe reduces `providerBlock` from 138 to 85 frames and from
33 to 17 specializations. It reduces `inferScheduledGlobal` from 150 to 109
frames and from 86 to 46 specializations. The corresponding ordered
counts are 67 frames and 9 specializations, and 43 frames and 24
specializations. The worker checks these bodies in a different context
and would need additional dependency guards before installation.
[Later control](member-broker-infer-trace.log.gz) · [Wider probe](member-broker-wide-infer-16-15.log.gz).

## Publish the recursive effect prefix

At the ordered backedge from `contextualIf` to `expression`, the broker
now has an option to publish the live effect prefix of the active callee.
It checks that both `lambdaExpression` and `expression` are on the
ordered stack. The receipt contains one effect. The next two backedges
inside the ordered `lambdaExpression` check have the same effect and
return-root prefix. The observer temporarily treats that callee summary
as resolved and exits after checking `lambdaExpression`. It never uses
the unfinished summary for the later member bodies.

| Observer mode, six output checks each | Median time waiting for `expression` | Median `lambdaExpression` readiness relative to demand |
| --- | ---: | ---: |
| Completed callee only | 21.35 ms | 22.69 ms late |
| Effect prefix from the matching recursive call | 1.61 ms | 2.80 ms late |

In both six-run matrices, the worker completes `lambdaExpression`
in 43 frames and 13 specializations. In the prefix matrix all 13 keys
match in order in each run, and the same prefix appears at all three
observed recursive calls. Every build matches checked IR or direct
Wasm64 and warnings at 1, 4, and 8 jobs, with the original four
checkpoint installs. The readiness comparison is across two separately
built diagnostics and measures the observer, with no member adoption.
[Recursive prefix trace](member-broker-active-8-wasm.log.gz) · [Output and readiness summary](summary.json).

## Advance the prefix to the first recursive call

The ordered checker first calls back into active `expression` from
`expressionValue`. In three rotating pairs on one executable, publishing
there supplies the same prefix as the three recursive calls inside
`lambdaExpression`. It reaches the worker before the request in all
three runs. The measured gate time falls from 1.72 ms at the median to
11 µs, which includes validating and applying the receipt. The worker
finishes 1.11 ms after ordered demand, 1.75 ms sooner than the median of
the matching-call arm. It finishes 0.54–0.77 ms before the ordered body
returns. This timing leaves little room for a wait and an install.
[Pair 1](member-broker-prefix-ordered-first-1.json) · [Pair 2](member-broker-prefix-ordered-first-2.json) · [Pair 3](member-broker-prefix-ordered-first-3.json).

The final first-call variant matches the four observed effect prefixes
and all 13 ordered specialization keys in each of the six output checks
at 1, 4 and 8 jobs. Worker completion remains 0.95–1.27 ms after demand.
The zero-wait proof takes the ordinary private-worker path when a
dependency has yet to arrive. The ordered compiler still emits the
pinned Wasm and warnings in that case.
[Final checks](summary.json) · [Zero-wait trace](member-broker-earliest-fallback.log.gz).

The next local test can move the 1.1 ms of post-`expression` work into a
continuation the coordinator can take over at demand. Any benefit from a
fully completed worker result at this boundary is bounded by the roughly
1.7–2.0 ms ordinary body. The larger route is to use the active callee's
versioned effect prefix as a dependency for several bodies together, while
keeping each worker's checked rows and allocations private until ordered
publication. The `validateMemberRequirements` subtree includes about 29 ms
of ordinary checking. Applying the same approach to its later bodies
requires proving the actual prefixes at their call sites and remapping
the checked rows. No repeatable cold speedup is established here.
[Ordered subtree measurements](../ordered-alias-scans/remaining-bodies.json).

## Reproduce

Generate `ordered-member-cut.c` and `measure-member-cut.py` using the
[ordered member experiment](../ordered-member-cut/README.md#reproduce).
Keep its frozen inputs, launcher, node-only plan and dense first worker.
Set `probe` to this directory and `tmp` to scratch.

```sh
python3 "$probe/build.py" "$tmp/ordered-member-cut.c" "$tmp/broker.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/broker.c" -lm -ldl -o "$tmp/goosew-dispatch-member-broker-early"
```

The final C digest is `5b950c953f7c3666df5768cb15f5b2245a8aee05d692ea468eba869857bce3c9`.
The executable digest is `9d91015a2a40c9ac331686b21490342e52760a1aa6199b7e3d681ca900923506`.
Select the new binary and retain the ordered member runner. Set
`GOOSE_FIRST_MEMBER_RETURN=headers` or `infer` with `--only install`.
Set `GOOSE_FIRST_MEMBER_BROKER` to `trace`, `0`, or a millisecond wait
budget. The default route limit is four. Set
`GOOSE_FIRST_MEMBER_BROKER_LIMIT=16` for the wide arm, or `5` for the
shorthand-only arm. Set `GOOSE_FIRST_MEMBER_KEYS=1` to capture keys and
`GOOSE_FIRST_MEMBER_BROKER_CONTEXT=1` to trace active `expression` calls.
For recursive prefixes select `headers`, a 50 ms wait, 16 declarations,
and `GOOSE_FIRST_MEMBER_BROKER_ACTIVE=1`. Add
`GOOSE_FIRST_MEMBER_BROKER_EARLY_ACTIVE=1` for the first recursive call
variant. Set the wait to zero for the fallback proof.
Use the ordinary proof flags with `--only-jobs` and `--output-kind` for
the output matrix. Run `summarize.py` on each JSON and its adjacent gzip
trace. Earlier executable hashes are recorded in the individual reports.
