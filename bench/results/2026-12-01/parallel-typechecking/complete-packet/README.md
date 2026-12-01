# Encode the Blot2 complete packet in parallel

The `complete` worker splits encoding across independent table
ranges and computes node tags while those ranges are being written.
Median encoding fell from 7.24 to 5.44 ms in the confirmation
profile. The prototype is built on the
[root-producer prelude](../root-producer-prelude/README.md).

## Attribute the packet delay

In three matched-output diagnostic runs, the original `complete`
encoder spent about 5.3 ms walking the non-node tables, with about
4 ms of node work proceeding in parallel. Node tags added about
0.9 ms afterward. The work includes about 53,000 changed node rows.
Type and symbol tables, roots, effect indexes, and binding scratch
account for much of the remaining serial table loop.
[Pack trace 1](encode-1.log.gz) · [Pack trace 2](encode-2.log.gz) ·
[Pack trace 3](encode-3.log.gz)

## Partition the encoding work

The four-range experiment gives each encoder its own table offsets
and output cursor. One range contains the program nodes. Two ranges
cover the larger root, effect, symbol, and binding tables. The last
range contains the remaining tables and the contiguous tag arrays.
Every record keeps the same layout. The packet still signals
readiness only after all encoders have joined. The ranges use the
packet's existing virtual reservation and populate only the written
pages.

At eight jobs, tag generation and index-tail encoding can also run
in helpers. At four jobs the table workers encode their index tails
in place. A one-job compile uses the original serial writer.

A separate option computes the changed-field mask with SSE2. An
exhaustive probe matched the scalar expectation for all 65,536
changed-word masks. The vector option left overall encode time about
unchanged in the seven-round screen. Combining it with four ranges
was slower than four ranges alone.
[Mask probe](mask-check.c) · [Screen measurements](screen-packs.json) ·
[Screen raw timings](screen.json.gz)

The second range experiment partitions the node mutation scan
across three sets of pages balanced by the number of pages that
may contain changes. It joins them in ascending page order to
preserve the ordered row stream. Copying those three outputs
into the contiguous node range and coordinating the extra threads
raised median encode time by about 0.3 ms compared with table
sharding alone in the second phase comparison.

| Phase confirmation, seven rounds | Prior encoder | Table ranges | Table and node ranges |
| --- | ---: | ---: | ---: |
| `complete` encode | 7.24 ms | 5.44 ms | 5.74 ms |
| `complete` relative to demand | 4.07 ms late | 2.88 ms late | 1.75 ms late |
| Tag time after tables | 0.90 ms | 0.07 ms | 0.07 ms |
| Paired pure-check change vs ordinary | −4.79 ms | −11.31 ms | −11.72 ms |

These are profiled builds. The pure-check change excludes
lifetime analysis. The difference in packet arrival also includes
worker scheduling and checking time.
[Phase encoding](finalists-phase-packs.json) ·
[Phase comparison](finalists-phase-summary.json)

## Verify the installed state

The checked-IR smoke run installs all three checkpoints with the
combined vector and table encoders. The node-range audit matches
1,607,143 node rows, 113,751 symbol rows, and specialization order.
It matches 34 of 37 audited tables byte for byte and reproduces
the existing scratch and empty-index differences.
[Combined smoke](combined-proof.log.gz) ·
[Node-range smoke](range-proof.log.gz) · [Ordered audit](range-audit.log.gz)

All 24 proof rows match checked IR, Wasm, and warnings at
1, 4 and 8 jobs. Each experimental arm installs all three
checkpoints. Ordinary mode matches all 10,061 corpus output
and diagnostic comparisons against the previous compiler.
[Proof matrix](finalists-plain-summary.json) ·
[Encoder markers](finalists-plain-packs.json) ·
[Ordinary-mode equivalence](ordinary-equivalence.json)

## Cold direct Wasm64

The 23 rotating rounds use one Clang 23.1.5 executable,
frozen Blot2 and stdlib, CPUs 0–7, and direct Wasm64
`-O0 --jobs 8` without a build cache or phase statistics.
Each pipeline sends 7,958,294 packet bytes and 76,759
changed rows for `complete` in every timed run.

| Arm | Wall median | Paired change vs ordinary | Wins of 23 | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 1,537.8 ms | | | |
| Prior encoder | 1,557.4 ms | +20.4 ms | 8 | −0.05 to +40.0 ms |
| Table ranges | 1,554.5 ms | +14.6 ms | 10 | −14.4 to +45.6 ms |
| Table and node ranges | 1,580.7 ms | +38.6 ms | 4 | +25.0 to +50.4 ms |

Table ranges cut median encode time from 7.24 to 5.43 ms
and packet lateness from 4.44 to 2.00 ms. They save 9.7 ms
against the prior pipeline at the paired cold median,
with a resampled interval of −33.8 to +29.8 ms.
Table and node ranges encode in 5.58 ms and have a
38.6 ms paired cold regression against ordinary checking.
The cold comparison leaves a repeatable overall gain unproven.
[Cold timing](finalists-plain-summary.json) ·
[Raw timings](finalists-plain.json.gz) · [Raw trace](finalists-plain.log.gz)

## Locate the remaining body work

One separate trace times 1,604 body entries in `complete`.
The 38 allocator checks total 0.89 ms inside their body
frames. The captured `run` in `project_check_parallel.goose`
accounts for 32.21 ms including its callees, with just
0.66 ms in the enclosing frame itself. Most of that time
is therefore in the bodies reached by the closure.

With the early root inputs, matching body entries against
the `prepare` worker finds 462 checks that it has finished
before `complete` enters them. These account for 11.49 ms
of exclusive elapsed time in `complete` in this trace.
That is a ceiling before accounting for any publication or
validation cost. `checkModuleBody` is the largest ready
entry and covers 3.75 ms including its callees.
[Body attribution](body-latency-summary.json) ·
[Body trace](body-latency.log.gz)

The table-range encoder is the smaller measured change.
It preserves the record format and removes about 1.8 ms from
packing at eight jobs. The remaining packet wait is about
2 ms at the plain median, which bounds what encoder work
alone can recover at that join.

The larger experiment would let `complete` reuse typed
results that `prepare` finishes first. Start with a ready
subtree such as `checkModuleBody`. Earlier summary receipts
reuse effects for a shared function whose typed rows are
already published by the preceding checkpoint. In this direction
the worker with the typed rows publishes later. The earlier
ordered join would need a way to adopt the typed result,
including its specialization rows and reads of root-list versions.
This takes more work than a compact effect receipt, and the
11.49 ms is a measured opportunity in one trace.

## Reproduce

Generate `prefix-prelude.c` and `measure.py` from the exact
[producer prelude build](../root-producer-prelude/README.md#reproduce).
Use `experiment` for this directory and `tmp` for scratch.

```sh
python3 "$experiment/pack-profile.py" "$tmp/prefix-prelude.c" "$tmp/profile.c"
python3 "$experiment/pack-shards.py" "$tmp/profile.c" "$tmp/shards.c"
python3 "$experiment/node-ranges.py" "$tmp/shards.c" "$tmp/ranges.c"
patch -s -o "$tmp/screen-measure.py" "$tmp/measure.py" "$experiment/screen-runner.patch"
patch -s -o "$tmp/range-measure.py" "$tmp/screen-measure.py" "$experiment/range-runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/ranges.c" -lm -ldl -pthread -o "$tmp/goosew-ranges"
```

The generated source SHA-256 starts with `0e42c5b0b667` and the
executable with `a7d66ba75bc5`. Use the same frozen inputs and common
flags as the producer prelude, including both producer plans and
sibling tokens. Replace its comparison selector with
`--compare-complete-pack finalists --rounds 23`. For phase
attribution omit `--plain-output` and use
`--profile-complete-pack --rounds 7 --no-proof`.
`pack-metrics.py RUNS OUTPUT` verifies and summarizes the encoder
markers. The producer-prelude analyzer summarizes the paired cold
and pure-checking changes.

- Compile `shards.c` and use `screen-measure.py` with
  `--compare-complete-pack screen --profile-complete-pack
  --rounds 7 --no-proof` for the first screen.
- Compile `mask-check.c` with `clang -O2` and run the resulting
  executable to check the vector mask independently.
- Compile `profile.c` and use `screen-measure.py` with
  `--only install --early-prefix-input --profile-complete-pack`
  for the three diagnostic runs.
- The smoke runs use `--only install --output-kind ir
  --early-prefix-input --complete-pack both` on `shards.c`, or
  `--complete-pack ranges` on `ranges.c`. For the terminal audit,
  use `--three-audit-prepare` in place of `--output-kind ir`.
- For body attribution use `--only install --early-prefix-input
  --complete-pack shards --profile-overlap`, without
  `--profile-complete-pack`. Run
  `body-metrics.py TRACE PREFIX_PRODUCERS OUTPUT` on the trace and
  the prefix plan from the previous report.
