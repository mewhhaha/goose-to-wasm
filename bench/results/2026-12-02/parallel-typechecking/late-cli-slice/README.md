# Extend the first Blot2 worker to the late dependency CLI check

The late generic `process<S>` check has its concrete writer type
available before the first worker launches. The first worker can
check it after publishing its original packet. It still repeats most
of Blot2's earlier specialization work, which makes this cut too
expensive to use.
[Binding and ordered check](late-cli-seed.json) · [Key comparison](summary.json).

## Find the unchecked region

In the three [ordered traces](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md#locate-serial-work-worth-moving),
the dependency CLI's `process` is the largest disjoint unchecked
body after the three later packet targets. The body takes 9.38–9.72 ms
and creates 82 nested specializations. The real specialization call
also creates the root `process<S>` instance. At that boundary this
probe observes 83 keys and four warnings.

The ordinary call binds the single generic parameter to the nominal
writer type inherited by the first worker. The worker validates the
type and declaration before making the same specialization call.
Two probes use the existing combined checkpoint path. The earlier
one forks an observer from the compile worker before it binds shared
append views. The later one continues in that same compile worker
after it publishes its packet. It remaps the append views privately
from their existing file backing before it writes and uses no
additional fork. The coordinator still completes the ordinary
dependency CLI check in both probes.
[Generator](build.py) · [Probe](probe.c) · [Runner](runner.py).

## Trace the extra work

| Dense key trace | Specializations | Check frames | Added nodes | New warnings |
| --- | ---: | ---: | ---: | ---: |
| Ordered call | 83 | 321 | 29,085 | 4 |
| Before the compile worker checks its first body | 2,377 | 6,293 | 494,824 | 4 |
| After the compile packet is published | 2,291 | 5,290 | 454,055 | 4 |

Both workers produce all 83 ordered specialization keys as a
subsequence of their output. These keys include the ordered
declaration, binding count, and raw checker binding hash. In the
later trace, 2,144 of the 2,208 extra rows can be paired by
declaration token to something the coordinator specialized earlier
in the archived order. Of those, 964 pair to a specialization
between the coordinator's `compile` and `prepare` returns.
Matching a declaration token can pair different instantiations.
This identifies where the worker reenters work and does not
validate its checked rows for installation.
[Early key trace](late-cli-early.log.gz) · [After-packet key trace](late-cli-after.log.gz) ·
[Declaration-token overlap](tokens.json).

The sparse early observer stops at its guard on node-table page
14040. The ordinary four-packet path still completes and matches
the reference Wasm and warnings.
[Sparse trace](late-cli-sparse.log.gz).

## Separate packet readiness from worker exit

Seven matched rounds per launch use Clang 23.1.5 `-O2`, frozen
Blot2 and stdlib, and CPUs 0–7 of the Ryzen 7 7800X3D. A fresh
process compiles direct Wasm64 at `-O0 --jobs 8` with no compiler
cache or Wasm runtime. All 21 builds of the initial test install the
four existing packets and match the reference Wasm and warnings.

| Observer | Median check | Paired pure check change | Paired wall change |
| --- | ---: | ---: | ---: |
| Early nested fork | 252.49 ms | +119.61 ms | +123.32 ms |
| After publishing the first packet | 243.56 ms | +192.43 ms | +204.52 ms |

The coordinator's first join waits for the worker process to exit
even after it has consumed the packet. That wait delays demand for
the new check. The apparent 65.65 ms of lead for the post-packet
observer includes that delay.
[Initial timings](late-cli-timing.json) · [Trace](late-cli-timing.log.gz).

The follow-up leaves the first worker alive once the coordinator has
validated and installed its sealed packet. The worker's subsequent
writes are private. At compiler shutdown the coordinator reaps the
child, terminating the optional follow-on if it is still running.
The existing ready signals and packet validation run in both arms.
[Deferred reap](reap.py).

| First worker after publication | Paired pure check change vs four packets | Paired wall change vs four packets | Ready before ordinary demand |
| --- | ---: | ---: | ---: |
| No second check | | | |
| Continue and wait at the first join | +191.61 ms | +200.06 ms | +66.63 ms |
| Continue and reap at compiler shutdown | +13.81 ms | +36.13 ms | −123.35 ms |

Compared directly with the blocking continuation, deferred reaping
recovers **182.35 ms** of pure checking and **167.43 ms** of cold wall
time at the paired medians. The child works for another 186.35 ms
after the first join at the median. All seven children exit
successfully and shutdown reaps them in about 19 µs. The independent
key trace still pairs all 83 ordered keys. The new check now misses its
real deadline, and the four-packet control remains faster.
[Matched runs](late-cli-harvest.json) · [Reap trace](late-cli-harvest.log.gz) ·
[Deferred key trace](late-cli-deferred-key.log.gz).

The deferred path matches checked IR, Wasm, and warning hashes at
one, four, and eight jobs and installs the original four packets in
every case. A different writer-type kind makes the worker decline
the second check. The coordinator still installs all four packets and
emits the exact Wasm and warnings.
[Output matrix](proof.json) · [Guard rejection](late-cli-reject.log.gz).

The incremental path is to use the nonblocking handoff with a worker
that already holds more of the ordered dependency state. A later
checkpoint reduces duplication and also shortens the window. At the
first worker's launch, taking over this particular body would require
saving at least 123 ms in the speculative check before paying for
adoption. The 9–12 ms ordered check is the ceiling on serial savings
for this body.

The larger path is to make completed specializations shareable
through their declaration and type identities. Workers could
continue with ready callees and defer the statement when they
need unsettled effects. This would allow more of the 2,144
earlier-declaration rows to be reused without replaying them.
It requires local type and symbol IDs, explicit effect dependencies,
and checked result installation in ordinary order. The token
comparison measures the potential duplication, while the
cost and correctness of a shared representation remain unmeasured.

## Reproduce

Generate `shared-member-census.c` and `measure-shared-member.py` from
the [first-worker experiment](../shared-first-worker/README.md#reproduce).

```sh
python3 "$probe/build.py" "$tmp/shared-member-census.c" "$probe/probe.c" "$tmp/late-cli-slice.c"
python3 "$probe/reap.py" "$tmp/late-cli-slice.c" "$tmp/late-cli-defer.c"
python3 "$probe/runner.py" "$tmp/measure-shared-member.py" "$tmp/measure-late-cli.py"
for source in late-cli-slice late-cli-defer; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-dispatch-$source"
done
```

The generated C hashes begin `5b7af951f952` and `71698ea5fa99`.
The executable hashes begin `caec204bf55f` and `a7264c927f6c`.
Use the first-worker probe's dense launch arguments, the frozen
inputs, and the same node-only plan.

- Set `GOOSE_FIRST_CLI_SLICE=trace` and `GOOSE_FIRST_CLI_KEYS=1` for
  the seed with the dense single-arm arguments. For the worker traces
  also set `GOOSE_FIRST_CLI_BINDING=18606:898614:253:8:422059` and choose
  `GOOSE_FIRST_CLI_SLICE=early` or `after`. Omit `--member-dense` in the
  early sparse guard test.
- Use `--compare-late-cli` in place of
  `--compare-member-observers` with `--rounds 7` for the first timing
  series. Use the deferred executable and
  `--compare-late-cli-harvest` for the second. Both need the writer
  binding and omit the key flag.
- For the deferred key run and output matrix, use the dense single-arm
  arguments with `GOOSE_FIRST_CLI_SLICE=after` and
  `GOOSE_FIRST_CLI_DEFER_REAP=1`. Measure both output kinds at jobs
  1, 4 and 8 without the key flag. Replace the kind field in the
  seed with 0 for the rejection trial.
- Run `summarize.py` on the JSON reports beside their traces and
  `tokens.py --ordinary OLD_TRACE ... -- KEY_TRACE ...` on the three
  archived ordered traces and the worker key traces.
  Run `proof.py` with the directory containing the output matrix
  reports and the guard rejection.
