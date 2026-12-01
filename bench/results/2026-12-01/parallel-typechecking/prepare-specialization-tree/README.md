# Reuse an ordered specialization tree in the early Blot2 join

The coordinator now installs all three checkpoints from launch
9721 on frozen Blot2. The third join reuses the already checked
`std::sort` specialization tree. Its 610 serial body-check entries
are displaced, as measured by running the same call in order.
The new launch passes the output matrix. It takes 48.6 ms longer
than ordinary checking at the paired cold median.
[Output proof](cohort-proof.json) · [Cold summary](summary.json).

## Recover the existing generic instances

The [earlier audit](../earlier-prepare/README.md) traced 28 extra
specialization rows to an enclosing body. The timing trace identifies
that body as `std::sort` in the frozen stdlib. The worker spends
1.36 ms there in this diagnostic. The first experiment resolves
individual instances by the original declaration, relocated bindings,
and ordered function and symbol identities. It composes 21 child
instances, including seven that become resolvable after earlier
pairs. The ordered audit still has 478 extra nodes, 76 extra
symbols, and seven extra specializations.
[Body timing](profile-9721.log.gz) · [Individual-instance audit](compose-audit.log.gz).

The worker and coordinator allocation trees have the same 110-event
shape under the relevant enclosing instance. The enclosing specialization
and function already resolve to the coordinator. Comparing relocated
bindings, function identities, event order and domain-relative spans
lets the join reuse the subtree's contiguous ranges. Fourteen allocation
domains match, including 1,527 nodes, 74 types, 258 symbols, 229 scopes
and 32 specialization rows in the tree. Four of those specialization
rows already had aliases in the earlier projection. An initial selector
matched an inner instance; that selects a 13-node span and leaves the
same seven extra specialization rows. Using the audited enclosing pair
closes the gap.
[Inner-instance control](subtree-audit.log.gz) ·
[Structural-type control](subtree-structural-audit.log.gz) ·
[Enclosing-instance audit](cohort-audit.log.gz).

After the full projection, all 1,607,143 node rows, 113,751
symbols and 3,327 specialization rows match in order. The audit
verifies 35 tables byte for byte. It reproduces one differing
scratch row and two unused index tails. The six successful early
installs at 1, 4 and 8 jobs match checked IR, Wasm64 and the four
warnings. With experiment flags disabled, all 10,061 corpus output
and diagnostic checks match the previous compiler.
[Ordered audit](cohort-audit.log.gz) · [Output proof](cohort-proof.json) ·
[Ordinary equivalence](equivalence.json).

The projection selects a known enclosing specialization pair on frozen
Blot2. It tests that the event and row correspondence can preserve
the exact coordinator result. The worker still performs the repeated
check and encodes its output.

## Measure the earlier launch

The same Clang 23.1.5 binary runs all three arms on CPUs 0–7 of
the Ryzen 7 7800X3D. Each round rotates ordinary checking, the
earlier launch and the later launch. Both worker arms inherit
the launch image, use parallel index encoding and restore the
same mapping windows. All 39 compiled modules and diagnostics
match the reference. Every worker arm installs all three results.
This is uncached, direct Wasm64 `-O0 --jobs 8`, with no Wasm runtime.

| Variant | Wall median | Paired change vs ordinary | Wins of 13 | `prepare` check | `prepare` packet after demand |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,766.72 ms | | | | |
| Earlier cut 9721 | 1,827.35 ms | +48.55 ms | 4 | 144.82 ms | 34.49 ms |
| Later cut 9854 | 1,779.73 ms | +10.00 ms | 5 | 105.48 ms | 15.92 ms |

The resampled paired interval is −1.07 to +71.22 ms for the
earlier cut and −55.77 to +96.75 ms for the later cut. The
first two packets at the earlier cut arrive 23.46 and 20.15 ms
ahead of demand at the medians. Seven separate phase rounds put
the earlier arm 40.98 ms slower in pure checking and 62.43 ms slower
in lifetime analysis at the paired medians. The same phase study puts
the later arm 7.99 ms slower in pure checking.
[Cold rounds](cohort-cold.json) · [Phase rounds](cohort-phases.json) ·
[Paired analysis](summary.json).

## Locate work that can be reused before the join

Matching inherited function IDs and the recorded event shape against
the coordinator tape finds 408 repeated bodies. Accounting for nesting
leaves 79 disjoint bodies with 32.02 ms of gross worker time in this
trace. The largest are `check` (13.19 ms), `taggedExpression`
(8.46 ms), and `allBindings` (3.67 ms). The count and duration measure
the opportunity before testing receipt readiness, dependencies, and
the import cost.
[Opportunity scan](duplicate-windows.json).

Three additional attribution runs record both producer and worker
event times. In each, 72 of the 79 disjoint bodies are already
checked by the coordinator when the worker enters them. They
account for 27.47, 30.88 and 29.06 ms of gross worker time. The
two largest bodies are ready at least 46 ms before their
recorded receiver calls. A zero-cost model that advances subsequent
receiver demands by the time already saved keeps the same ready
work in all three traces.
[Readiness analysis](duplicate-windows.json).

The three largest pairs also have matching allocation trees across
all 22 domains. That includes 7,543 nodes and 46 specializations
for `uniqueness.check`, and 7,416 nodes and 21 specializations
for `taggedExpression`. This checks allocation order and relative
positions. A live bypass still needs the actual row and dependency
checks.
[Full footprint trace](footprint-rows.log.gz).

A focused replay of `uniqueness.check` is the next tractable
increment. Its 11.3–12.6 ms gross worker time provides room to
test whether exporting and validating a body result pays off.
A broader change would publish checked body results by canonical
identity and resume each consumer when its dependencies arrive.
That could cover the roughly 27–31 ms of ready repeated checking
observed here. It requires a verified transfer of checked rows,
specializations and root or effect state. The earlier packet still
misses demand by 34.49 ms, so the measured ready-work ceiling
leaves room for reducing encoding or join costs as well.

## Reproduce

Generate `guarded.c` and the patched runner from the
[earlier prepare experiment](../earlier-prepare/README.md#reproduce).
The input C SHA-256 is
`a220105ac8d967d401d45e24d9c018314bb11f09592b1a89075a2b595e43f5ab`.
Set `experiment` to this directory and `tmp` to scratch.

```sh
python3 "$experiment/compose.py" "$tmp/guarded.c" "$tmp/compose.c"
python3 "$experiment/subtree.py" "$tmp/compose.c" "$tmp/cohort.c"
patch -s -o "$tmp/measure-cohort.py" "$tmp/measure-prepare.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/cohort.c" -lm -ldl -pthread \
  -o "$tmp/goosew-cohort"
```

Use the earlier experiment's common flags, frozen inputs and
launch 9721 options. Drop the expected-rejection flag and set
`GOOSE_COMPOSE_PREPARE_INSTANCES=1` and `GOOSE_COMPOSE_SORT_TREE=1`.

- For the ordered audit use `--only install --three-audit-prepare
  --type-audit`. This intentionally exits after the comparison.
  Use `compose.c` without the subtree transform for the individual
  pairing audit.
- For successful installs set `GOOSE_COMPOSE_PREPARE_INSTALL=1`.
  Use `--rounds 0` for the output matrix.
- For cold timings add `--compare-launch 9854 --index-encode
  --restore-prepare-pages seam --rounds 13 --no-proof`. For phase
  timings use seven rounds and add `--phase-stats --profile-parts
  --serial-spans`. Run `summary.py` with the two results saved
  alongside it as `cohort-cold.json` and `cohort-phases.json`.
- For readiness, apply `timing.py` to `cohort.c` and rebuild.
  Use `--only install --profile-overlap` at 9721 three times with
  the install environment. Save the compressed logs as
  `timing-1.log.gz` through `timing-3.log.gz`. Run
  `duplicates.py` with the results directory as its argument.
  The original `profile-9721` trace uses the guarded predecessor
  with `--expect-prepare-spec-reject --profile-overlap`.

- For the full allocation footprints, apply `footprints.py` to
  `cohort.c` and rebuild. Use the same install flags at 9721 with
  `GOOSE_PREPARE_REUSE_FOOTPRINTS=1` and `--only install`.
