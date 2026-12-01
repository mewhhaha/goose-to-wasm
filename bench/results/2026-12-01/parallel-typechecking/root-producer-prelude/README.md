# Check Blot2's root producers before their consumers

The existing early checker can generate all three root lists
used by the `complete` and `prepare` workers. It checks the
actual producer bodies, including 39 generic specializations,
from the common launch state. The consumers verify the lists
against the live workers before publishing their checkpoints.
The [previous experiment](../early-root-inputs/README.md)
covered the initial four-row list.

## Find the producers

The original copy probe called `linkCheckingNames` in isolation
and produced a short list. In the live `complete` check,
`project.init` first adds root 789 and a `readEntryPacket`
specialization adds 4765. `linkCheckingNames` then adds 3116.
The binding of `readEntryPacket` points to a type already available
at launch. Checking those three bodies in order supplies the
three-row list. The checker uses its ordinary specialization
entry point to check `readEntryPacket`.
[Initial probe](smoke.log.gz) · [Binding trace](bindings.log.gz) ·
[Certified copy](copy-certified.log.gz)

The 38 additions to the larger prefix come from 38
`allocate` overload bodies in `project_packet_owners.goose`.
All use the same stable `PacketOwner` type at this launch.
The plan records the declaration, source token, parameter, and
type of each specialization in the observed order. The early
checker computes the root values by checking the bodies and
extracting the new rows from its private state. It preserves
the original prefix head and declines a result if the new
rows cannot be represented using stable symbol IDs.
[Copy specialization](copy-producer.txt) ·
[Prefix specializations](prefix-producers.txt)

The prelude uses one private checker process. It publishes only
the roots. `prepare` takes each list when it is available and
uses the original live channel otherwise. If it accepts an early
list, it still requires the live list's exact length, order and
contents before publication. This prototype pins the bindings and
producer order to the frozen workload and common launch.

## Verify the installed results

The positive proof installed all three checkpoints and produced
the reference checked IR and warning hashes. Swapping the last
two offered prefix rows caused the certification to reject the
third packet. The coordinator installed the two earlier results,
checked `prepare` in order, and produced the same IR and warning
hashes. The terminal ordered audit matches 1,607,143 node rows
and 113,751 symbol rows, including specialization order. It
matches 34 of 37 audited tables byte for byte and reproduces
the known scratch and empty-index differences.
[Successful install](prefix-certified.log.gz) ·
[Wrong prefix fallback](prefix-miss.log.gz) ·
[Wrong copy fallback](copy-miss.log.gz) · [Ordered audit](prefix-audit.log.gz)

The 24 output proof runs match checked IR, Wasm, and warnings at
1, 4 and 8 jobs. Each experimental arm installs all three
checkpoints. Ordinary mode matches all 10,061 corpus output and
diagnostic comparisons against the previous compiler.
[Proof matrix](prefix-plain-summary.json) ·
[Ordinary-mode equivalence](ordinary-equivalence.json)

## Cold direct Wasm64

The four arms rotate over 23 rounds using one Clang 23.1.5
executable, CPUs 0–7, frozen Blot2 and stdlib, and uncached
direct Wasm64 `-O0 --jobs 8`. All parallel runs installed all
three checkpoints. Every run that enabled a new producer also
used and certified its output.

| Enabled early inputs | Wall median | Paired change vs ordinary | Wins of 23 | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 1,491.0 ms | | | |
| Four-row list | 1,502.8 ms | −19.2 ms | 13 | −50.3 to +39.9 ms |
| Four-row list and copy | 1,526.2 ms | −13.2 ms | 12 | −35.5 to +44.5 ms |
| All three lists | 1,502.3 ms | −12.2 ms | 13 | −43.4 to +36.4 ms |

The full prelude is 12.2 ms faster at the paired median than
the early-copy arm, with a resampled interval of −25.4 to
−5.0 ms in this series. The comparisons with ordinary checking
all span a gain and a regression.
[Cold summary and proof](prefix-plain-summary.json) ·
[Raw timings](prefix-plain.json.gz) · [Raw trace](prefix-plain.log.gz)

| Median over the same plain runs | Four-row list | Add the copy | All three lists |
| --- | ---: | ---: | ---: |
| Copy wait | 8.20 ms | 0 ms | 0 ms |
| Prefix wait | 15.22 ms | 21.78 ms | 0 ms |
| `complete` packet relative to demand | 4.93 ms late | 4.57 ms late | 4.39 ms late |
| `prepare` packet relative to demand | 1.73 ms early | 1.73 ms early | 4.68 ms early |
| `put` results applied | 23 | 23 | 8 |
| `get` results applied | 23 | 23 | 0 |

The three-row copy producers take 3.15 ms and the 38 prefix
checks take 2.08 ms at the full-arm medians. Certification
adds less than 0.001 ms of waiting at the median for either
list. Every `prepare` packet is ready at demand in the plain
series, even with live copy and prefix waits. `complete` still
misses its deadline in 21 of 23 full-prelude runs.

In the seven phase rounds, using the early prefix made
`prepare` ready about 14 ms ahead of demand but raised pure
checking by 13.6 ms at the paired median against the early-copy
arm. It reused only two `put` results and no `get` results.
That is consistent with the earlier consumer repeating codec checks.
[Phase report](prefix-phases-summary.json) ·
[Raw phases](prefix-phases.json.gz)

A focused scheduling experiment could give the imminent codec
results a short wait budget when the consumer has spare time.
In the plain full-prelude arm the missed `put` result arrives
1.23 ms after demand at the median, and `get` arrives 6.12 ms
after demand. Waiting risks moving the next request earlier
and extending the critical path. Any benefit remains unmeasured.

The larger opening is to reuse checked specialization state in
`complete`, which still lies on the ordered path. The stable
bindings let the prelude check all 38 allocator bodies before
either consumer needs their root lists. Turning those checks
into reusable body results requires a checked read set and a
way to publish typed rows in ordinary specialization order.
The 2.08 ms is the isolated cost of checking the producers.
It does not measure the potential savings of reusing them or
removing the intervening work.

## Reproduce

Generate `early-inputs.c` and `early-measure.py` from the exact
[early-input reproduction](../early-root-inputs/README.md#reproduce).
Use `experiment` for this directory and `tmp` for scratch.

```sh
python3 "$experiment/copy-prelude.py" "$tmp/early-inputs.c" "$tmp/copy-prelude.c"
python3 "$experiment/copy-specialization.py" "$tmp/copy-prelude.c" "$tmp/copy-specialization.c"
python3 "$experiment/prefix-prelude.py" "$tmp/copy-specialization.c" "$tmp/prefix-prelude.c"
patch -s -o "$tmp/measure.py" "$tmp/early-measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/prefix-prelude.c" -lm -ldl -pthread -o "$tmp/goosew-prefix"
```

The source SHA-256 starts with `6b009457d4b2` and the binary with
`d0d340776866`. Start at the frozen `live-native` directory and
use the previous experiment's shared flags for the cold series.
Replace its comparison selector with the following options.

```sh
--compare-early-copy --sibling-peers 565106,565615 --rounds 23 \
--early-copy-specialization "$(cat "$experiment/copy-producer.txt")" \
--early-prefix-plan "$experiment/prefix-producers.txt"
```

For phase statistics omit `--plain-output` and use
`--rounds 7 --no-proof`. Run `analyze.py RUNS OUTPUT` to
summarize the matched deltas and verified outputs.

- Use `--only install --output-kind ir --early-prefix-input`
  with both producer plans for a positive smoke run. Add
  `--early-prefix-miss` for the forced fallback. For the ordered
  audit use `--three-audit-prepare` in place of `--output-kind ir`.
- Use `--early-copy-input` in place of `--early-prefix-input`
  to test the copy alone. Omit the copy specialization plan to
  reproduce the short-list result.
- To capture the bindings, compile `copy-specialization.c`
  and use `--only install --output-kind ir --prepare-root-trace`
  with the sibling tokens. Omit the guarded page plan and the
  early input flags. Pass the resulting trace to
  `plans.py TRACE COPY PREFIX` to reproduce the plans.
