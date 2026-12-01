# Transfer the inherited syntax writes from canonicalModule

The `prepare` worker can send the 5,162 existing syntax rows
changed by `canonicalModule` together with its new typed rows.
In three live runs the `complete` worker validated and
relocated all 5,162 inherited rows in about 0.23 ms at the
median. The result matched the ordinary check byte for byte.
This builds on the [appended-row transfer](../reverse-body/README.md).

## Capture changes at body entry

The launch-level tracker has already made some checker pages
writable by the time the body starts. The diagnostic probe
arms a second tracker for those pages and saves the bytes at
the body's first write. The ordinary tracker still handles
writes to previously protected pages. At body exit, the
two workers each record their changed rows, array growth,
and scalar state.

In all three traces, `prepare` updated 7,750 existing rows
and `complete` updated 7,753. Both modified the same 5,162
existing syntax nodes. Every one belongs to the common
launch prefix and has identical entry bytes in both workers.
Only 675 result rows match before relocation. Relative
relocation matches all 5,162 results.
[Write counts](changes-summary.json) · [Syntax comparison](patch-summary.json)

## Guard the live transfer

The live probe reads the candidate row IDs from the frozen
write trace. It captures the actual entry and exit bytes
in `prepare` and publishes them with the live append packet.
`complete` checks the entry bytes before predicting its own
rows. The scope file contains IDs only. The prediction uses
the peer's same-run bytes and the receiver's current cursors.

The initial guard rejected 271 names and type names. The
parser stores a namespace token in their `scope` field
and leaves that field unchanged while checking the row.
The guard had treated those tokens as scope IDs. The fixed
probe preserves the receiver's guarded entry field for
this case. All inherited rows then passed the entry and
reference guards and matched the completed check.

The packet arrived 3.94–5.16 ms ahead of demand in the
three eight-job trials. Capturing the entry and exit rows
added roughly 0.11 ms and 0.07 ms respectively at the
sender medians. That excludes the earlier append packet
encoding. The receiver still checks the body to provide
the comparison, so these runs measure transfer cost.
[Rejected guard trace](patch-trace.log.gz) · [Live measurements](patch-live.json)

## Prepare the rest of the install

The same relative relocation matches all 65 changed scope
rows, 759 new scopes, 320 variables, 53 node extras,
1,277 changed root-node rows, 78 changed effect-list
rows, and 78 changed return-root-list rows. The first
of the 97 new call-path frames must use the receiver's
active caller. With that change all frames and their
122 edges match. The unmatched dense-index rows were
empty defaults in both workers. The remaining differences
include receiver-specific type and effect hash updates
and scratch lists. Of 4,310 integer scratch rows, 172
carry values that need a domain beyond the list-link
relocation. The source uses the same integer list
representation for several different ID domains.
[Checker table comparison](checker-relocation.json)

A deferred-parser side experiment found zero eligible
calls in this region. The tracked `reparse_body_tok` writes
record which already-parsed functions might be reparsed
for later specialization. The trace shows no new
scratch reparse nodes in this subtree.
[Deferred-parser trace](parse-shadow.log.gz)

The immediate path is to replay the remaining index
changes in receiver order and verify that receiver-live
scratch is preserved. The prior 1.98–2.22 ms body time is
the upper bound before transfer and commit costs. A
broader redesign could store stable references and
explicit index updates in each body result. That would
handle bodies whose nested check order differs and remove
the need for a prior footprint trace. Neither change
has a measured cold compile gain yet.

## Verify the probe

All 12 output checks match the frozen checked IR,
direct Wasm64 and warning hashes at 1, 4 and 8 jobs.
All six pipeline checks accept the live patch guards and
reproduce the syntax rows and ordered checkpoints.
The terminal audit intentionally exits with SIGABRT after
checking the installed state, including 34 matching tables
and the three previously recorded scratch and index differences.
With instrumentation disabled, all 10,061 corpus output and
diagnostic comparisons match the preceding compiler.
[Output proof](proof.json) · [Patch comparisons](patch-proof.json) ·
[Terminal audit](audit.log.gz) · [Ordinary equivalence](ordinary-equivalence.json)

## Reproduce

Generate `typed.c` and `measure.py` from the exact
[previous build](../reverse-body/README.md#reproduce).
Keep its frozen Blot2 and stdlib and its common flags,
including table sharding. Set `experiment` to this
directory and `tmp` to scratch.

```sh
python3 "$experiment/write-trace.py" "$tmp/typed.c" "$tmp/write.c"
python3 "$experiment/node-patch-transfer.py" "$tmp/typed.c" "$tmp/patch.c"
patch -s -o "$tmp/write-measure.py" "$tmp/measure.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/write.c" -lm -ldl -pthread -o "$tmp/goosew-write"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/patch.c" -lm -ldl -pthread -o "$tmp/goosew-patch"
```

The generated source hashes start with `8ba3cfc096d7` and
`89148b234bc0`. The Clang 23.1.5 binary hashes start with
`f8007acb3a99` and `d2f460062a0d`.

- With `goosew-write`, use `--only install
  --reverse-write-trace PREFIX` for each trial. The two
  binary dumps have the extensions `.prepare` and
  `.complete`. The committed dumps use gzip.
- Run `write-metrics.py WRITE_C OUTPUT PREFIX...`,
  `patch-surface.py SCOPE OUTPUT PREFIX...`, and
  `checker-relocation.py OUTPUT PREFIX...` on the
  decompressed pairs. Use the resulting scope file for
  the live transfer.
- With `goosew-patch`, add `--reverse-node-scope SCOPE`
  and use `--only install` for the live trials, or
  `--rounds 0` for the proof matrix.
  Run `patch-metrics.py OUTPUT REPORT...` on either set.
  For the terminal audit add `--only install
  --three-audit-prepare`.
- Reverse `keep-namespace.patch` on a scratch copy of
  `node-patch-transfer.py`, regenerate and rebuild the
  compiler, then add `--reverse-node-trace` to reproduce
  the rejected guard.
- For the deferred-parser probe, generate a compiler from
  `parse-transfer.py TYPED_C OUTPUT_C` and run the same
  workload with `--only install --reverse-parse shadow`.
