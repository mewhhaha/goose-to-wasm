# Forward the Blot2 CLI worker's dependencies from initOpen

The worker's speculative CLI check drops from 52.43 to 19.16 ms
at the mode medians. It finishes before the ordered call in eight
of nine rounds, with a median lead of 3.96 ms. The coordinator
still checks the CLI body and cold wall time shows no gain.
[Matched runs](initopen-timing.json) · [Verification](summary.json).

## Reuse work the earlier worker already did

The [compile receipt](../late-cli-checkpoints/README.md#forward-the-first-workers-completed-dependency)
removed the largest repeat and left the CLI result 23 ms late.
Three disjoint repeated subtrees accounted for about 31 ms of
remaining worker checking. All three are under `initOpen` in the
[ordered trace](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md).
The `initOpen` worker now publishes their completed facts before
sealing its original packet. The `prepare` worker uses any matching
receipt as it checks the CLI in its private continuation.

| Receipt | `initOpen` function ID | CLI function ID | Effects | Return roots |
| --- | ---: | ---: | ---: | ---: |
| `load` | 1,234,267 | 1,381,167 | 149 | 58 |
| `validate` | 999,478 | 999,478 | 10 | 0 |
| `schema` | 1,235,947 | 1,381,042 | 0 | 0 |

The generic receipts match the original declaration, bound arguments
and structural signature, then map formal roots to the receiver's
own symbols. An unready or incompatible receipt leaves the function
to the ordinary checker. The experiment keeps the original
`compileWithStaged` receipt enabled and uses the existing worker
processes. All four receipts apply in all nine catalog rounds.
[Generator](catalog.py) · [Catalog](catalog.c) · [Trace](initopen-timing.log.gz).

## Measure cold compilation and verify output

Nine rotating rounds use one Clang 23.1.5 `-O2` executable, frozen
Blot2 and stdlib, and CPUs 0–7 of the Ryzen 7 7800X3D. A fresh
process compiles direct Wasm64 at `-O0 --jobs 8` with no compiler
cache or Wasm runtime. All 27 builds install the original four
packets and match the pinned Wasm and warning hashes.

| CLI worker arm | Worker check | Frames | Lead before demand | Cold wall median | Paired cold change vs four packets |
| --- | ---: | ---: | ---: | ---: | ---: |
| None | | | | 1,536.35 ms | |
| Compile receipt | 52.43 ms | 970 | −25.41 ms | 1,528.59 ms | −3.88 ms |
| Compile and initOpen receipts | 19.16 ms | 340 | +3.96 ms | 1,536.91 ms | +3.51 ms |

The catalog saves **31.80 ms of worker checking** at the paired
median against the compile receipt alone. Lead improves by 29.36 ms
at the paired median. The catalog trial that misses demand is
1.11 ms late. Its pure checker phase is 3.10 ms slower than the
four-packet control at the paired median.

The separate proof compares full checked IR, Wasm, and warnings at
one, four, and eight jobs. The four receipts apply in every run.
All 83 ordered CLI specialization keys appear in the same order
among the worker's 90 keys. The seven extras include the instantiated
`load` and `schema` signatures, whose bodies the receipts skip.
The other five are four `alloc` instances and one `deinit`
instance in `dependency_payload.goose`.
The coordinator's CLI check still determines the final output.
[Output matrix and extra keys](summary.json).

## Bound the ordered installation

A separate census copies the pre-call row arrays for each process,
then counts actual row changes and appends. This run reproduces
the Wasm and warnings. Its instrumentation changes the schedule,
so its elapsed times are excluded from the matched results.

| Table | Ordered growth | Worker growth | Ordered existing rows changed | Worker existing rows changed |
| --- | ---: | ---: | ---: | ---: |
| Nodes | 29,085 | 30,221 | 22,050 | 22,784 |
| Types | 336 | 364 | 23 | 25 |
| Symbols | 2,356 | 2,404 | 0 | 0 |
| Specializations | 83 | 90 | 32 | 31 |
| Effects | 14,329 | 14,698 | 0 | 0 |
| Return roots | 802 | 938 | 0 | 0 |

At entry the coordinator already has 264,219 more node rows and
29,213 more symbols than the worker. A single ID offset cannot
reconcile the existing rows, and removing the seven excess keys
alone leaves their effects and references to account for. The census
counts raw changes within each process and does not pair row identities.
[Census](initopen-state.log.gz) · [Census in the summary](summary.json).

The incremental path is an ordered shadow install for this one
slice. Pair the seven surplus specializations with earlier ordered
results, translate references to inherited rows by identity, and
compare the relocated rows with the existing ordered check before
attempting live adoption. The ordered check costs about 11.85 ms,
so even free adoption would remove less than 1% of the measured
cold wall time for this one body. The observed 3.96 ms lead leaves
a narrow window for packet preparation, and the installer must
keep the ordinary path when the result is late.

A larger path is to give specialization results stable identities
and write checked bodies into private arenas with explicit imports.
Workers could share completed dependencies in that representation
throughout type checking. An ordered coordinator would assign
final IDs and replay durable effects and diagnostics. This requires
a change to checker storage and publication. The 31.80 ms of worker
time recovered here measures the value of reusing these dependencies.
The serial speedup of an ordered installer still needs measurement.

## Reproduce

Generate `late-cli-owner-root.c` and `measure-late-checkpoints.py`
from the [compile receipt experiment](../late-cli-checkpoints/README.md#reproduce).
Keep the same frozen inputs, launcher and node-only plan.

```sh
python3 "$probe/catalog.py" "$tmp/late-cli-owner-root.c" "$probe/catalog.c" "$tmp/late-cli-initopen.c"
python3 "$probe/runner.py" "$tmp/measure-late-checkpoints.py" "$tmp/measure-late-initopen.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/late-cli-initopen.c" -lm -ldl -o "$tmp/goosew-dispatch-late-cli-initopen"
```

The generated C hash begins `561083b99a16` and the executable
hash begins `5560695ddf5e`. Set
`GOOSE_FIRST_CLI_BINDING=18606:898614:253:8:422059`.

- For timing, use `--compare-late-cli-initopen` in place of
  `--compare-late-cli-receipt` with `--phase-stats --rounds 9`.
- For the six single-arm proof runs, use the prior receipt flags,
  add `GOOSE_FIRST_CLI_INITOPEN_RECEIPT=all` and
  `GOOSE_FIRST_CLI_KEYS=1`, and name the reports
  `initopen-proof-JOBS-KIND.json`.
- Run `proof.py DIRECTORY --timings DIRECTORY/initopen-timing.json`
  with the timing report and traces beside the proof runs.

For the separate census, generate and build another executable.

```sh
python3 "$probe/state.py" "$tmp/late-cli-initopen.c" "$probe/state.c" "$tmp/late-cli-state.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/late-cli-state.c" -lm -ldl -o "$tmp/goosew-dispatch-late-cli-state"
```

The generated census C and executable hashes begin `8a2ce1776ead`
and `cc08ee82cf15`. Run the eight-job Wasm proof with this executable
and `GOOSE_FIRST_CLI_CENSUS=1`. Name the output `initopen-state.json`
and pass it to the verifier with `--census`.
