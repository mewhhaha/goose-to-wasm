# Publish contiguous checked-node spans at Blot2's ordered joins

The compiler installs three Blot2 checker results at the same ordered
calls as the [previous experiment](../private-node-links/README.md).
This probe measures what can be installed from contiguous row ranges
once the coordinator has assigned canonical IDs. The two
publication changes save 4 ms of node application and show no
repeatable cold speedup.

## Size the publication work

The first worker's result was already available 39 ms ahead of its
ordered call in the previous cold run. Faster packing gives that
worker little critical-path benefit. Node installation still processes
many inherited edits and appended rows at the coordinator's joins.
The earlier instrumentation measured roughly 11 ms of node application
across the three joins. An existing helper overlaps part of this work
with other table installation, so 11 ms is a ceiling before overlap.

The [inventory run](inventory.log.gz) uses the expanded mirror and
matches Wasm and warnings while installing all three checkpoints. It
counts changed masks, adjacent rows, differences from the recorded
old field, and fields that change when assigned their canonical
value. The window count groups 64 consecutive row IDs. The last
window of each call is excluded from the count of eligible windows.

| Ordered join | Inherited rows changed | Adjacent to the preceding edit | 64-row windows touched | Windows with no observed translation or divergent preimage |
| --- | ---: | ---: | ---: | ---: |
| `compile` | 189,782 | 170,381 | 3,569 | 7 |
| `initOpen` | 52,676 | 43,830 | 1,357 | 24 |
| `complete` | 55,149 | 47,421 | 1,286 | 15 |

The last column is an optimistic bound on inherited windows the
coordinator could adopt as complete pages. The trace compares changed
fields, and writes to untouched fields could still block a page
replacement. Eighty-eight percent of edits are to a row immediately after
the preceding edit. The canonical type, symbol, and scope values still
require per-field checks. Across the three joins, 350,541 written
fields change on relocation and 61,682 differ from their worker
preimage. The existing installer accepts a changed preimage only if
the live value already equals the translated value.

The append results expose a different shape. The joins install
226,377 new rows in 254 runs that are contiguous in both the
packet and the destination. An identity shortcut would still
need to filter 153,755 rows whose translated contents differ.
The 72,622 identity rows are scattered over 55,202 runs. This
favors linear traversal with cheap relocation inside each span.

## Specialize the two installation loops

- The prefix decoder specializes the twelve most frequent mutation
  masks, covering 271,571 of the 297,607 inherited edit records in
  the inventory. It reads the same bytes and keeps the existing
  per-field comparison and canonicalization. Other mask shapes use
  the generic loop.
- The append decoder separates contiguous destination spans from
  aliases to previously installed rows. Inside a span it translates
  directly from the ordered maps without the reverse replay dispatch.
  It keeps ordinary appends for reverse replay.
- Both changes share the original one-time ownership validation, ID
  ordering, table formats, and worker preparation. The experiment
  uses the same expanded mirror in all three-install timing arms.

The [generator](publish.py) adds the two paths to both versions of
the native checkpoint decoder. The [runner](runner.py) compares them
separately and together in the same executable. A second ordinary
arm uses the preceding executable to control for generated code
layout changes.

## Measure node installation and cold compilation

The nine-round diagnostic screen rotates six configurations. All 54
outputs and warnings match and all 36 worker builds install the three
results. The paired deltas compare each decoder with the same binary's
existing three installs. Negative values are reductions.

| Publication mode | Inherited edits median | Appended rows median | Paired total node application change | Paired pure checker change |
| --- | ---: | ---: | ---: | ---: |
| Existing installer | 5.16 ms | 6.49 ms | | |
| Fixed-shape inherited edits | 3.42 ms | 6.58 ms | −1.79 ms | −0.35 ms |
| Ordered append spans | 5.29 ms | 4.05 ms | −2.35 ms | −0.41 ms |
| Both | 3.40 ms | 4.21 ms | −4.00 ms | +0.71 ms |

The combined decoder wins all nine node application pairs, with a
resampled interval of −4.42 to −3.64 ms. Its pure checker change
against ordinary is +1.24 ms, with a −10.73 to +14.41 ms interval.
The existing coordinator waits for the node and other table writers
for less than 1 µs at the `compile` and `initOpen` medians. At
`complete` that wait is 0.97 ms and the packet is 2.48 ms late.
Faster node application alone has little room to shorten those joins.
[Phase readings](phase.json) · [Paired phase summary](phase-summary.json).

The plain cold comparison rotates five arms over 25 rounds. All
125 builds reproduce Wasm and warnings. All 75 worker builds install
the three results. The paired deltas use the ordinary checker in
the same binary. A second ordinary arm uses the preceding binary.

| Cold arm | Wall median | Paired change vs ordinary | 95% resampled interval | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,515.46 ms | | | |
| Ordinary checker in the previous binary | 1,509.41 ms | −4.87 ms | −24.04 to +10.85 ms | 15/25 |
| Existing installer | 1,514.24 ms | −1.42 ms | −19.56 to +25.13 ms | 13/25 |
| Both changes | 1,512.80 ms | −7.15 ms | −23.52 to +32.41 ms | 15/25 |
| Ordered append spans | 1,527.40 ms | +8.04 ms | −16.11 to +26.13 ms | 11/25 |

In the plain runs, both changes together still cut node application
by 4.13 ms at the paired median against the existing installer.
The interval is −4.53 to −3.88 ms. The same candidate is 6.29 ms
slower than the previous ordinary binary at the paired median, with
a −18.65 to +23.45 ms interval. The local reduction survives the
second series and the cold comparison remains inconclusive.
[Cold readings](cold.json) · [Paired cold summary](cold-summary.json).

## Verify installed and rejected results

The combined decoder reproduces checked IR, Wasm, and warning bytes
at 1, 4, and 8 jobs. Each of the six output runs installs all three
worker results. Separate audit passes compare the ordered state at
each of the three calls, including the specialization tables, and
match all 40, 39, and 37 audited tables. The fallback removes a needed
node page from the first worker's plan. The coordinator rejects that
packet, checks its body in order, and installs the two remaining
packets with the same Wasm and warnings. With the workers disabled,
the publication binary matches the preceding binary across all
10,061 corpus output and diagnostic comparisons.
[Proof summary](proof.json) · [Ordered audit](audits.log.gz) ·
[Fallback trace](fallback.log.gz) · [Ordinary equivalence](ordinary-equivalence.json).

## Scope of the next layout change

The fixed-shape decoder is a local change. Its headroom is a few
milliseconds of node publication. Keeping the same IDs and packet
makes its correctness contract close to the old loop.

A body-local layout would put checked rows and newly allocated rows
under the same local ID space while sharing immutable syntax. It would
retain a semantic reference to a foreign body or specialization and
link those references in publication order. This changes allocation
and every consumer of checked rows. The trace identifies which
inherited windows still need per-field reconciliation today. It
does not measure how many foreign IDs a body-local layout would
leave at the boundary. The build still spends roughly a quarter second in pure checking.
The earlier `dispatch` survey found 92–95 ms of serial checking in a
large subtree. Its speculative worker needed over 120 ms before
encoding the result. A larger port can start inside that subtree,
where a body can retain local rows while requesting ordered
specializations, and measure how much work resumes without a
second check. The 92–95 ms is observed serial work, and the gain
would depend on how much is independent.
[Earlier subtree survey](../../../2026-12-01/parallel-typechecking/demand-windows/README.md#choose-a-boundary-with-overlap).
The [dispatch follow-up](../dispatch-prepare/README.md) separates
the existing installs from the uncovered `prepare` work and follows
the fourth worker through an ordered-state rejection.

## Reproduce

Use the [private-link experiment](../private-node-links/README.md#reproduce)
to build `links-full.c`, `goosew-links-full`, and the final runner.
Use its frozen Blot2 checkout, stdlib, CPU affinity, payload guard,
and later-worker prepared image. All timing runs compile to direct
Wasm64 at `-O0` with eight jobs and no compiler cache or Wasm runtime.
Use Clang 23.1.5 at `-O2` for the generated C. Set
`GOOSE_FIRST_NATIVE_DUAL_SNAPSHOT_PLAN` to the [expanded mirror
plan](../private-node-links/worker-mirror.txt) after sourcing the first
worker's configuration.

```sh
python3 "$probe/inventory.py" "$tmp/links-full.c" "$tmp/inventory.c"
python3 "$probe/publish.py" "$tmp/links-full.c" "$tmp/publish.c"
python3 "$probe/runner.py" "$tmp/measure-links.py" "$tmp/measure-span.py"
for source in inventory publish; do
    clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
        "$tmp/$source.c" -lm -ldl -o "$tmp/goosew-$source"
done
```

- Enable `GOOSE_BODY_SPAN_INVENTORY=1` on the inventory binary with
  `--only install --plain-output`.
- Screen the publication binary with `--compare-body-spans phase
  --reference-compiler "$tmp/goosew-links-full" --rounds 9 --no-proof
  --profile-parts --serial-spans --prefix-trace`.
- Use `--compare-body-spans cold --reference-compiler
  "$tmp/goosew-links-full" --rounds 25 --no-proof --plain-output`
  for a longer cold comparison of the combined and append-only decoders.
- To enable both changes on a single arm or the proof matrix, set
  `GOOSE_BODY_SPAN_APPLY=both`.
- Summarize a paired series with `analyze.py REPORT PAIRED_HELPER` and
  the [paired helper](../../../2026-12-01/parallel-typechecking/prepare-at-demand/summarize.py).
