# Two ordered checkpoints in one Blot2 compile

A single worker checks `run` while the coordinator continues ordered
checking. It publishes `initOpen` and then `complete` from the same
traversal. Actual installation replaces **2,043 serial body entries**.
The two groups add 341 and 710 specialization rows respectively in the
ordered reference. The published specialization tables match the ordered
tables at each join. Checked IR, Wasm64, and all four warnings match at
one, four, and eight jobs.

In the first packing comparison, the cold reference took **1,652.4 ms**
(median). The best packet mode
took **1,757.9 ms** and was slower in all nine pairs. Its median paired
regression was **110.8 ms** cold and **77.0 ms** in pure type checking.
The second packet arrived a median **51.1 ms after demand**.

## Preserve the first group's identities

The [prior replay](../worker-checkpoint/README.md#carry-earlier-canonical-identities-forward)
verified the second checkpoint in a separate process using IDs saved
to a file. The coordinator now passes those IDs through memory. At
the first join each side freezes its ownership tape and continues
into the second checkpoint. The coordinator records the row ranges
installed by the first packet as a completed child of the ordered
caller. The second join can use the canonical IDs from that child.

The [first trial](first.log.gz) overcounted 14 nodes because the
ordered caller claimed newly installed rows as its own. Giving the
child its own range fixed the node count. The [next audit](trial.log.gz)
still recorded 928 duplicated text bytes. Carrying the text IDs and
publishing the binding work table fixed the token offsets and work
state. The final audit checks the entire nodes table at each join
and all reported checker tables, including specialization order.

| Checkpoint | Nodes compared | Checker tables | Serial body entries |
|---|---:|---:|---:|
| `initOpen` | 1,455,202 | 39 | 730 |
| `complete` | 1,546,751 | 40 | 1,313 |

The [two-checkpoint audit](freeze-trial.log.gz) checks both projected
states against ordered execution. The [second-join audit](freeze-audit-second.log.gz)
installs the first packet before comparing the second projection.
Both produce zero audited differences. Separate install runs skip
both groups in the coordinator and verify IR, Wasm, and diagnostics.

## Reduce the first packet copy

One variant gives the first packet a stable view of the append pages
by switching the worker to a private mapping at publication. The next
packet uses 24 override pages for changes to that view. This shares
15,318,440 bytes in the first packet and cuts first-packet packing by
6.2 ms. It leaves the much later second packet on the critical path.

| Packet mode | Median cold wall | Paired cold delta | Paired pure checking delta | First / second readiness relative to demand |
|---|---:|---:|---:|---:|
| Ordered reference | 1,652.4 ms | — | — | — |
| Copy first append | 1,773.6 ms | +128.2 ms | +88.4 ms | +10.0 / +52.1 ms |
| Freeze first append | 1,757.9 ms | +110.8 ms | +77.0 ms | +2.9 / +51.1 ms |

[The paired run](paired.json) rotates all three arms for nine unprimed
compiler-cache rounds using a single executable, followed by both
state audits and the 12 output checks. It ran on CPUs 0–7 of a Ryzen
7 7800X3D under concurrent host load. Pure checking excludes lifetime
analysis. Readiness compares the packet's publication timestamp with
the coordinator's arrival at the ordered call. The packet cost is
part of that interval. The coordinator spends a further 18.3 ms at
the first join and 12.0 ms at the second projecting the other checker
tables and indexes. Node mapping and writes are timed separately.
[Full trace](paired.log.gz).

## Test earlier launches

Four earlier launches were tested with full state comparison. The
earliest, [10092](early-10092.log.gz), made the first packet available
94 ms before demand, but its projection had 62 extra node rows. At
[9721](early-9721.log.gz), the first checkpoint matched all nodes and
differed in the effects and effect-list tables. The two closer launches
[9854](early-9854.log.gz) and [662865](early-662865.log.gz) passed the
first audit and each differed in two node symbol fields at the second
join.

Both differences came from synthetic capture bindings without an
initializer. The worker's symbol ID also happened to be the index of
an unrelated field node. The packet treated it as a node ID. Mapping
each tagged reference in one domain still failed because the tag was
wrong. Requiring a value before classifying a binding as a field
initializer makes both earlier launches exact at both joins. The
original launch also passes with the refined tag.
[Symbol rows](diag-v2-662865.log.gz) · [Single-domain trial](symbol-662865.log.gz) ·
[Exact 662865 audit](binding-662865.log.gz) · [Exact 9854 audit](binding-9854.log.gz).

The ordered reference and its state comparisons delay demand for the
second packet during these trials. The cold install comparison times
the checkpoints while they replace the ordered calls.

Twelve more rounds rotate the three exact launches and their ordered
control using one executable. All three are still slower. The best
launch is 9854 at a paired median of **96.8 ms slower cold** and
**70.0 ms slower in pure type checking**. It wins one cold pair and
zero checking pairs. The run repeats the checked IR and Wasm64
comparisons with matching warnings at all three job settings for
every launch. Both earlier launches also pass the second audit after
installing the first group. This separate series ran under higher
host load than the packing comparison.

| Launch | Median cold wall | Paired cold delta | Paired pure checking delta | First / second readiness relative to demand |
|---|---:|---:|---:|---:|
| Ordered reference | 1,846.4 ms | — | — | — |
| 663100 | 1,919.5 ms | +109.9 ms | +76.7 ms | +2.1 / +57.9 ms |
| 662865 | 1,998.4 ms | +137.8 ms | +85.1 ms | +0.7 / +57.6 ms |
| 9854 | 1,916.5 ms | +96.8 ms | +70.0 ms | +0.5 / +57.0 ms |

[Paired launch results](binding-paired.json) · [Full launch trace](binding-paired.log.gz) ·
[Mixed 662865 audit](binding-mixed-662865.log.gz) ·
[Mixed 9854 audit](binding-mixed-9854.log.gz).

## Remaining performance gap

A small follow-up is to publish only the changed sparse rows and live
events since the first checkpoint. The second packing step alone took
16.9 ms. Even eliminating the entire 51.1 ms readiness gap would leave
roughly 26 ms of the measured checking regression. That estimate
uses paired medians as a guide and needs a new matched run.

A larger option is to put immutable input and worker-owned rows in
separate arenas from the start, and schedule independent checking
before each ordered join. That needs explicit effect dependencies
and a canonical publication order, but targets both the readiness gap
and the coordinator's measured fork penalty. The frozen runs give a
separate `complete` worker about 84 ms from the current launch through
the ordered demand. The earlier discovery trace saw about 43 ms of
work for that call once its prerequisites were ready. These are
measurements from different runs. An independent worker would need
to establish those prerequisites and pack the result within the 84 ms
window. The previous single-join probe also observed about 18 ms of
extra coordinator time before demand after the fork.
[Discovery trace](../ready-groups/README.md#completion-and-demand) ·
[Fork timing](../worker-checkpoint/README.md#measure-the-time-the-coordinator-spends).

## Reproduce

Generate the native C through [the carried-map experiment](../worker-checkpoint/README.md#reproduction),
including its `carry-flow.py` step. Using the resulting C as
`carry-flow.c`, generate and build this variant in scratch space.

```sh
python3 build.py carry-flow.c streamed.c
python3 prefix.py streamed.c with-prefix.c
python3 freeze.py with-prefix.c frozen.c
clang -D_GNU_SOURCE -std=gnu11 -O2 frozen.c -lm -ldl -pthread -o goosew
taskset -c 0-7 python3 run.py ./goosew /path/to/frozen/main.goose \
  /path/to/frozen/stdlib ../native-live-ownership/measure.py rerun.json \
  --rounds 9 --compare-freeze
```

The recorded compiler was built with Clang 23.1.5. The workload and
Wasm64 flags are pinned in [the paired measurement](paired.json) and
[the parent experiment](../README.md#reproduction-and-correctness).
The runner's `--only trial --freeze` and `--only audit-second --freeze`
options reproduce the two frozen state audits individually.

Apply [binding-tag.py](binding-tag.py) after `freeze.py` before
compiling the earlier-launch variant. Use `--only trial --freeze
--launch 9854` to reproduce an earlier state audit. The
three-launch comparison uses `--rounds 12 --freeze --compare-launch
662865 --compare-launch 9854`.
