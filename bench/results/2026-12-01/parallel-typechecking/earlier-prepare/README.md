# Check the earlier Blot2 prepare packet before installation

Launch 9721 makes the two existing packets available sooner. Starting
`prepare` at that same cut misses its copy-root check and then exposes
a specialization difference. The coordinator now rejects the third
packet before installing it and checks `prepare` in order. All six
fallback runs match checked IR, Wasm64 and the four warnings at 1, 4
and 8 jobs. The exact three-checkpoint path at launch 9854 passes
the same matrix. Neither of the two cold series establishes a
repeatable improvement.
[Fallback proof](fallback-proof.json) · [Three-checkpoint proof](guarded-proof.json).

## Find the first divergence

The copy hook was keyed to the instance's allocated function node.
The two calls read the same source symbol and come from syntax
token 632530 at both launches. The allocated node moves from
1319713 to 1270668. Matching the source declaration lets the worker
take both copies from the verified three-row receipt. The coordinator
uses the same root list at the join. A missing receipt now rejects
the packet before any checker rows are installed.
[Later trace](trace-9854.log.gz) · [Earlier trace](trace-9721.log.gz) ·
[Missing-copy fallback](fallback-9721.json).

Once the copies match, the earlier packet can project all three
groups. Its checked IR differs. The ordered audit finds 1,177 extra
nodes, 208 extra symbols and 28 extra specialization rows. At the
third return, six of the audited tables match and 33 differ. The
existing structural type mode and the additional function and
auxiliary aliases leave the wrong IR hash.
[Ungated diagnostic](token-9721.json) · [Ordered audit](token-audit-9721.log.gz) ·
[Alias variants](rejected-options.json).

Both launches have 3,013 specializations before `prepare`. The
ordered return has 3,327. The earlier packet projects 3,355. The
worker's body at local ID 1350560 accounts for a cluster of 28
unmatched specialization rows. Fourteen of those rows have a
unique prior match by relocated template and ordered binding
triples. The other fourteen still need an origin or binding match.
The count guard uses the ordered result for this frozen workload
and runs before the first projected row is written. The explicit
ordered-audit mode can still inspect a rejected projection.
[Specialization probe](guarded-9721.log.gz) · [Analysis](summary.json).

## Cold direct Wasm64

These runs compare two modes of the same Clang 23.1.5 `-O2`
executable with the frozen Blot2 and stdlib inputs, CPUs 0–7 of
the Ryzen 7 7800X3D, and `-O0 --jobs 8`. Each pair alternates
ordinary and three-checkpoint mode. They use no compilation cache
or Wasm runtime. The three-checkpoint arm uses guarded inheritance,
parallel index encoding, and targeted page restoration.

| Series | Ordinary median | Three-checkpoint median | Paired change | Three-checkpoint wins | Resampled paired interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nine pairs | 1,808.11 ms | 1,762.70 ms | −23.60 ms | 5/9 | −210.82 to +63.61 ms |
| Thirteen-pair repeat | 1,633.07 ms | 1,659.84 ms | +9.98 ms | 6/13 | −20.28 to +36.27 ms |

Every timed worker run installs three checkpoints and emits the
reference Wasm and warnings. The third packet arrives about
16.5 ms after demand in both series. With experimental flags
disabled, the guarded compiler also matches all 10,061 corpus
output and diagnostic comparisons against the input compiler.
[First series](guarded-cold.json) · [Repeat](guarded-repeat.json) ·
[Ordinary equivalence](equivalence.json).

The earlier inherited-image probe makes the `complete` packet
22.7 ms early, against 8.2 ms late in the corresponding later
trace. The `prepare` packet grows from 8.56 MB to 13.46 MB and
arrives 32.8 ms late, up from 12.7 ms in that pair of diagnostics.
The 28 specialization rows identify where to start fixing
correctness. Removing just those rows has a smaller latency
ceiling than avoiding the worker's repeated checking and encoding
of the enclosing subtree.
[Earlier probe](guarded-9721.json) · [Later probe](guarded-9854.json).

The smaller next change is to resolve that enclosing body against
its ordered instance and compose its child allocation spans.
The fixed input gives a direct check on each remaining binding,
the specialization order and the full emitted IR. A broader
scheduler could publish checked bodies by canonical specialization
and resume a consumer when its roots arrive. That would move
forward the checking that can run independently without making
the earlier worker reconstruct bodies the coordinator has already
checked. It needs a new handoff that can validate the binding and
root versions for each body.

## Reproduce

Generate `inline.c` and the relocation runner with the
[previous experiment](../ordered-node-relocation/README.md#reproduce).
The input C SHA-256 is
`0dd3d4cec75aa0970fd2479d58a72e67b80433f391eac66d1ad0b4e318348a8b`.

```sh
python3 "$experiment/instrument.py" "$tmp/inline.c" "$tmp/token.c" --by-token
python3 "$experiment/order.py" "$tmp/token.c" "$tmp/guarded.c"
patch -s -o "$tmp/measure-prepare.py" "$tmp/measure-relocation.py" "$experiment/runner.patch"
clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/guarded.c" -lm -ldl -pthread \
  -o "$tmp/goosew-guarded"
```

From the frozen workload's `live-native` directory, use the existing
`launch-mirror/check.sh` wrapper with the patched runner. Set
`results` to the absolute path of this bench series' parent
directory. After the compiler, runner, and output arguments, pass
these flags.

```sh
--index-bounds --early-ownership --stream-call 1035240 --stream-callee 1028544 \
--extra-alias --structural-keys --pooled-operation-keys --capture-owner-spans \
--mapped-declarations --prepare-root-mode early --prepare-root-prefix \
--prepare-body-roots "$results/body-root-versions/bodies.txt" --prepare-copy-root \
--prepare-install --compose-capture-spans --three-checkpoints \
--predict-prepare-prefix --deferred-prepare-prefix --plain-output --join-plan all
```

- For fallback add `--launch 9721 --payload-first-root --omit-empty-events
  --early-mapped-declarations --early-type-declarations --instance-aliases
  --expect-prepare-spec-reject --only install`. Use `--only-jobs`
  and `--output-kind` for the six combinations. Set
  `GOOSE_PREPARE_SPEC_TRACE=1` for the binding diagnostic.
- For the missing-copy control, omit `--by-token` and `order.py`.
  Enable `GOOSE_PREPARE_COPY_TRACE=1` for the source trace. At
  launch 9721 use `--expect-prepare-copy-reject` in place of
  `--expect-prepare-spec-reject`.
- For the ordered projection audit, use the token build and early flags,
  without the expected-rejection flag, and add `--three-audit-prepare`.
  This diagnostic stops after comparing the projected and ordered state.
- For the exact later path use `--launch 9854 --dual-hybrid-plan
  "$results/keyed-sibling-bodies/guarded.txt" --mirror-guards --mirror-pages
  --shard-mirror-copy --restore-prepare-pages seam --index-encode`.
  Use `--rounds 0` for the proof, or `--rounds 9 --no-proof` and
  `--rounds 13 --no-proof` for the timing series.
