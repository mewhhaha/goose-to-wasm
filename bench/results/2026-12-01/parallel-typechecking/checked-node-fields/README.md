# Separate checked fields from inherited Blot2 syntax

The experiment moves flags, type, symbol, and scope into private storage
during the parallel checker callbacks. The original syntax rows stay
read-only. A write to another field creates a full private row. Both
worker results still use the ordered checkpoint protocol and its
specialization and expansion checks.

## Choose fields from the two live checkpoints

An inventory at launch 9721 compares the actual before and after rows
from the coordinator and both workers. The four selected fields account
for 836,497 of the coordinator's 982,399 changed field values and
339,556 of the workers' 408,565. The coordinator changes 186,335 rows
only in these fields. The workers change another 74,218 such rows
between them.

| Role | Changed rows | Rows with changes confined to the four fields | Full private rows actually allocated |
| --- | ---: | ---: | ---: |
| Coordinator | 253,765 | 186,335 | 73,466 |
| Both workers | 104,799 | 74,218 | 36,411 |

Transient syntax writes and full-row consumers explain why the last
column is larger than the count of rows with lasting syntax changes.
Read-only row IDs, generic references and offsets retain the original
layout. Direct field operations use the checked field slots. A whole-row
read combines those slots with the inherited syntax, and the worker
sends the existing checked node update format. Unmodified and appended
rows use the original array layout.
[Field inventory](inventory.log.gz) · [Initial ordered proof](first-proof.json).

## Measure the field split

Seven rotating profile rounds use frozen Blot2 and stdlib, Clang
23.1.5 `-O2`, and direct Wasm64 `-O0 --jobs 8` on CPUs 0–7 of the
Ryzen 7 7800X3D. There is no compiler cache or Wasm runtime. Every worker
run installs both packets and reproduces the module and warnings.
The two earlier binaries supply the ordinary executable and guarded
installs, and packed rows in the workers alone or in all three
processes.

| Layout | Launch image setup median | Coordinator kernel time to first join | Through second return median |
| --- | ---: | ---: | ---: |
| Prior ordinary checker | | 1.15 ms | 122.36 ms |
| Prior guarded installs | 10.14 ms | 5.08 ms | 123.40 ms |
| Field-split binary, ordinary | | 1.73 ms | 135.70 ms |
| Fields in workers | 5.97 ms | 9.85 ms | 139.57 ms |
| Fields in coordinator and workers | 5.47 ms | 3.89 ms | 140.40 ms |
| Packed rows in workers | 5.80 ms | 9.63 ms | 137.92 ms |
| Packed rows in coordinator and workers | 5.64 ms | 4.96 ms | 141.60 ms |

The split replaces most private row copies with small updates. Its
scattered access costs and the coordinator's kernel work still leave
the two checkpoints slower than in the earlier guarded installation.
[Profile runs](phases.json) · [Paired profile summary](phase-summary.json) ·
[Field storage counts](phases-columns-summary.json).

## Isolate the private checker entry

The second build restores 331 ordinary generated functions from the
reference compiler and builds a 400-function alternate call graph.
The alternate graph runs only inside a callback whose checked fields
are in private storage. The coordinator writes back metadata-only
rows by field and writes full rows for syntax changes.

The first version left private storage active when the coordinator
returned to an existing ordinary caller frame. A write through that
frame reached a read-only page and the native runtime classified
the fault as a stack reservation error. Both worker checks completed.
The fix writes the coordinator's fields back when the launched
predecessor returns, before the original caller resumes. The workers
keep their private fields through their own seals.
[Rejected coordinator boundary](scoped-smoke.log.gz) ·
[Alternate worker audit](scoped-workers-smoke.json).

That boundary fix covers only 60,685 of the coordinator's dirty rows.
The resumed caller writes the rest through the ordinary layout. A
third build selects the alternate graph at the enclosing checker entry,
before any caller frame in the checkpoint window is live. It can keep
the split through the first join. It flushes 254,057 dirty coordinator
rows, including writes that leave the original value intact. Only
73,466 use a full private row. Both ordered checkpoint audits match
with this wider coordinator path.
[Boundary fix proof](boundary-proof.json) · [Enclosing entry audit](entry-smoke.json).

The enclosing-entry proof verifies both ordered states and the second
state after installing the first packet. Actual installs reproduce
checked IR, Wasm, and warnings at 1, 4 and 8 jobs. A missing token page
still rejects the second worker after the first packet installs, with
exact Wasm and warnings from the fallback. The binary with worker flags
disabled matches all 10,061 corpus output and diagnostic comparisons.
[Enclosing entry proof](entry-proof.json) · [Guard fallback](entry-fallback.json) ·
[Ordinary equivalence](ordinary-equivalence.json).

| Six profiled rounds with the enclosing entry build | Median through second return | Paired change against prior guarded installs |
| --- | ---: | ---: |
| Prior ordinary checker | 118.54 ms | |
| Prior guarded installs | 111.88 ms | |
| Ordinary checker in the entry build | 123.45 ms | |
| Fields in workers only | 124.19 ms | +12.87 ms |
| Fields in coordinator and workers | 133.95 ms | +23.51 ms |
| Fields with the shorter coordinator callback | 130.59 ms | |

Keeping private fields in the enclosing coordinator reduces its
median kernel time before the first join to 3.82 ms from 10.03 ms
in the worker-only arm. Its return window still grows. Both workers
already finish before their ordered calls at the medians, so their
earlier readiness cannot recover the local access overhead in that
window. The earlier guard plan remains the fastest measured
installation path through these two calls.
[Shorter callback profile](scoped-phases-summary.json) ·
[Enclosing entry profile](entry-phases-summary.json).

## Repeat the cold build

Fifteen further rotating rounds use plain direct Wasm64 emission.
All 75 runs reproduce the Wasm and warning hashes, and all 45
worker runs install both checkpoints.

| Cold arm | Wall median | Paired change against prior ordinary | Wins of 15 | Resampled median interval |
| --- | ---: | ---: | ---: | ---: |
| Prior ordinary checker | 1,668.83 ms | | | |
| Prior guarded installs | 1,710.73 ms | +40.36 ms | 4 | +2.12 to +50.65 ms |
| Enclosing entry binary, ordinary | 1,746.69 ms | +28.45 ms | 7 | −66.27 to +66.59 ms |
| Fields in workers only | 1,676.38 ms | +5.23 ms | 7 | −41.01 to +49.96 ms |
| Fields in coordinator and workers | 1,738.90 ms | +70.13 ms | 5 | −9.42 to +93.16 ms |

The worker-only variant also takes 3.44 ms longer at the paired median
than ordinary checking in the same binary. Its interval of −30.94 to
+83.39 ms spans zero. Neither field layout establishes a cold speedup.
[Cold timings](cold.json) · [Paired cold summary](cold-summary.json).

## Follow the costs across the checker

The lowest effort option is to keep the previous guarded snapshot.
It reuses the already validated installation path and saves about
13 to 24 ms through the current joins relative to the field layouts
in the six paired profiles. That approach still stages the mutable
nodes and its worker window covers two checkpoints.

A larger option is to make syntax and checked attributes canonical
separate arrays in the checker, then hand off checked results by
body. A single representation would give checker field reads direct access
throughout the body. It would also let a worker start from immutable syntax
before the coordinator builds much of the mutable prefix. The
ordered coordinator would still apply specialization allocation and
caller effects. This requires changing the checker representation
and its consumers. Pure checking takes about 269 ms in the prior
ordinary profile, which puts a ceiling on gains from parallelizing
that phase. The measured 13 to 24 ms return gap is the setup and
handoff cost this design has to overcome on the same calls.

## Reproduce the builds and runs

Use the [packed row experiment](../body-row-storage/README.md) to
generate `focused.c` and the row harness. Use its prior baseline
`release.c` and `goosew-release`. With `tmp` set to the generated
source directory, and `experiment` set to this directory, run the
following commands.

```sh
python3 "$experiment/inventory.py" "$tmp/focused.c" "$tmp/inventory.c"
python3 "$experiment/columns.py" "$tmp/focused.c" "$tmp/columns.c"
python3 "$experiment/scoped.py" "$tmp/release.c" "$tmp/columns.c" "$tmp/scoped.c"
python3 "$experiment/scoped.py" "$tmp/release.c" "$tmp/columns.c" \
  "$tmp/coordinator-entry.c" --coordinator-entry
python3 "$experiment/runner.py" "$tmp/measure-rows.py" "$tmp/measure-columns.py"

for source in inventory columns scoped coordinator-entry; do
  clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
    -o "$tmp/goosew-$source"
done
```

All runs use the same frozen inputs, launch 9721, payload-first root,
independent checkpoint arguments and guarded plans as the preceding
experiment. Keep the node-free plan for `--node-plan`.

- With `goosew-inventory`, use `--node-rows both --only trial
  --plain-output`.
- With `goosew-columns`, use `--compare-node-rows --baseline-compiler
  "$tmp/goosew-release" --packed-compiler "$tmp/goosew-focused"
  --profile-parts --serial-spans --prefix-trace --rounds 7 --no-proof`.
- With `goosew-scoped`, replace `--packed-compiler` and its argument
  with `--columns-compiler "$tmp/goosew-columns"` and run six rounds.
  For `goosew-coordinator-entry`, pass `--columns-compiler
  "$tmp/goosew-scoped"` in those six rounds.
- For the cold repeat, use `goosew-coordinator-entry`,
  `--compare-node-rows --columns-cold --baseline-compiler
  "$tmp/goosew-release" --rounds 15 --no-proof --plain-output`.
- For full ordered and installation proof, use `--node-rows both
  --rounds 0 --plain-output`.
- `scoped.py --retain-at-return` reproduces the rejected boundary.
