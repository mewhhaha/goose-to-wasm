# Specialize ID translation at the ordered Blot2 joins

The two joins append 100,206 and 91,122 program nodes. In the
previous native compiler, disassembly of the append loop shows
calls to the generic ID translator for as many as thirteen fields
in each row. That translator also handles reverse replay, which
has separate lookups and diagnostics. The two append passes take
about 4 ms together in the previous profile.
[Previous adoption profile](../early-adoption/followup-phases.json).

## Separate ordinary ID translation from reverse replay

The ordinary installer uses maps with a known contiguous range of
worker IDs. For each value, the compiler inlines the range test and
the map lookup. A value outside that range keeps its original value.
The reverse replay path still runs the existing external-reference
handling and diagnostics in a separate function.

A second version also installs runs of consecutive source rows and
destination IDs in blocks of at most 128 rows. It copies each block
and patches its translated fields while the destination is hot.
Rows paired with preexisting allocations still retain the coordinator's
copies. The same code handles saved syntax rows. Reverse replay uses
the original per-row relocation.
[Inline audit](inline-smoke.json) · [Block audit](blocks-smoke.json).

## Measure the affected phases

Nine rotating rounds compare two ordinary executables and the three
installers. All 45 runs emit the pinned Wasm and warnings. Both
checkpoints install on every parallel run. The profile uses Clang
23.1.5 `-O2`, the frozen Blot2 and stdlib inputs, CPUs 0–7 of the Ryzen
7 7800X3D, and direct Wasm64 `-O0 --jobs 8` without a compiler cache.

| Installer | First append median | Second append median | Paired total append change vs previous |
| --- | ---: | ---: | ---: |
| Previous prepared installer | 2.238 ms | 2.017 ms | |
| Inline ID translation | 1.508 ms | 1.395 ms | −1.690 ms |
| Inline translation and block installation | 1.362 ms | 1.299 ms | −1.884 ms |

The paired interval for inlining is −2.09 to −1.28 ms. Block copying
saves 0.18 ms at the paired median over inlining, with an interval of
−0.40 to +0.03 ms. Inlining also saves 0.19 ms in the two inherited-row
passes and 5.51 ms in total pure checking at the paired medians against
the previous installer. The corresponding resampled pure-check
interval is −7.35 to −0.35 ms. The total-check interval for blocks
spans both directions. The branch retains both as measured variants.
[Phase runs](phases.json) · [Paired phase summary](phases-summary.json).

## Verify live installation

Both unprofiled builds audit 39 tables at the first return and 37 at
the second. The mixed audit installs the first packet and compares
the second with ordinary checking. All six installs per build
reproduce checked IR, Wasm, and warnings at 1, 4 and 8 jobs.
[Inline proof](inline-proof.json) · [Block proof](blocks-proof.json).

In the block build, a missing page at the first join rejects both
packets. At the second join the same guard rejects only the remaining
packet. The fallback produces exact Wasm and warnings. An expansion
limit of 12,617 accepts only the first packet and produces the
ordinary error bytes. With experimental flags disabled, all 10,061
corpus output and diagnostic comparisons match.
[First rejection](first-fallback.log.gz) · [Second rejection](second-fallback.log.gz) ·
[Expansion guard](budget-check.json) · [Ordinary equivalence](ordinary-equivalence.json).

## Measure cold direct Wasm64

The unprofiled inline build replaces the block build in a separate
15-round plain screen. All 60 outputs match. The paired change is
−21.25 ms against the previous prepared installer, with a resampled
interval of −37.67 to +91.70 ms. Against the previous ordinary
executable the change is −1.05 ms, with a −19.86 to +42.22 ms interval.
Against ordinary checking in the same inline binary it is +16.41 ms.
This series does not establish a cold gain for inlining.
[Inline cold runs](inline-cold.json) · [Paired summary](inline-cold-summary.json).

The PGO screen profiles the block and previous builds on the same
release training workloads. Frozen Blot2 remains a held-out input.
All 84 plain cold runs match, and all 42 worker runs install both
packets. The two append passes in the PGO runs take 5.30 ms together
in the previous installer and 2.76 ms in the block installer at the
per-arm medians.

| Arm | Wall median | Paired change of the block path against this control | Block wins of 21 | Resampled interval |
| --- | ---: | ---: | ---: | ---: |
| Previous profiled ordinary | 1,528.12 ms | −24.09 ms | 15 | −44.59 to −1.57 ms |
| Profiled ordinary in the block binary | 1,515.21 ms | −25.00 ms | 14 | −61.82 to +4.16 ms |
| Previous profiled installer | 1,534.31 ms | −15.21 ms | 11 | −68.94 to +8.56 ms |
| Profiled block installer | 1,491.65 ms | | | |

This first PGO comparison selects the block installer for an
independent repeat with the two ordinary controls.
[PGO smoke audit](pgo-smoke.json) · [PGO cold runs](pgo-cold.json) ·
[Paired PGO summary](pgo-cold-summary.json).

## Repeat with the two ordinary controls

The fixed block binary wins 18 of 27 fresh comparisons against
ordinary checking in the same binary. The paired median is
**13.21 ms faster**, with a resampled interval of −25.40 to
+0.49 ms. It is **8.90 ms slower** than the previous profiled
ordinary executable at the paired median, with an interval of
−8.06 to +28.97 ms. All 81 outputs match and all 27 parallel runs
install both packets.

Across the 48 pairs in the two runs, the pooled median is **21.13 ms
faster** against ordinary checking in the same binary. It wins 32
pairs and the pooled interval is −26.95 to −3.28 ms. Against the
previous profiled ordinary executable the pooled median is
4.28 ms faster, with an interval of −24.79 to +19.41 ms. The two
series agree on the direction of the same-binary median. The
previous-binary comparison changes direction.
[PGO repeat](pgo-repeat.json) · [Paired repeat summary](pgo-repeat-summary.json) ·
[Pooled timings](pgo-pooled.json).

The profiled block binary also passes both ordered audits, including
the mixed audit, and installs both results with exact checked IR,
Wasm, and warnings at 1, 4 and 8 jobs. The two profiled executables
match all 10,061 corpus output and diagnostic comparisons with
experimental flags disabled.
[PGO proof](pgo-proof.json) · [PGO ordinary equivalence](pgo-equivalence.json).

## Control for the training profile

The separately trained files had different counters for 729 common
functions that ran during training. A third build uses the previous
compiler's exact profile. Clang reports that it ignores three
mismatched entries out of 4,028 functions. The block source, compiler
flags, frozen Blot2 and affinity stay the same.

In 31 rotating cold rounds, the block path is **13.37 ms slower**
than ordinary checking in the same binary at the paired median.
The interval is +5.69 to +27.84 ms, with 9 wins. Against the previous
ordinary executable the paired median is **11.60 ms faster**, with
an interval of −23.89 to +2.36 ms and 19 wins. All 93 outputs match
and every block run installs both checkpoints. The sign of the
same-binary result depends on the profile build. The experiment
leaves a repeatable overall cold gain unproven.
[Shared-profile cold runs](common-cold.json) · [Paired summary](common-cold-summary.json) ·
[Compiler log](build-common-pgo.log).

The shared-profile build passes the same ordered audit and all six
checked-IR and Wasm installs. Its ordinary path matches all 10,061
corpus comparisons against the previous profiled binary.
[Shared-profile proof](common-proof.json) · [Ordinary equivalence](common-equivalence.json).

Inlining is the smaller change. It saves 1.69 ms in the two measured
append passes and leaves the worker packet format intact. The block
loop adds a small local saving, so the timings give little reason
to make it the default. The profiled append passes together cost
about 2.8 ms after these changes. A substantially larger gain
would require overlapping additional ordered bodies or reducing
more of the allocation reconciliation. That needs explicit
dependency and specialization guards across a larger slice.

## Reproduce

Use the [previous adoption experiment](../early-adoption/README.md)
to generate `adoption.c`, `goosew-adoption`, and `measure-adoption.py`.
With `tmp` set to the build directory and `experiment` set to this
directory, run these commands to build the two variants.

```sh
python3 "$experiment/ordered-ids.py" "$tmp/adoption.c" "$tmp/inline.c"
python3 "$experiment/append.py" "$tmp/inline.c" "$tmp/blocks.c"
python3 "$experiment/runner.py" "$tmp/measure-adoption.py" "$tmp/measure-relocation.py"

for source in inline blocks; do
  clang -D_GNU_SOURCE -std=gnu11 -O2 "$tmp/$source.c" -lm -ldl -pthread \
    -o "$tmp/goosew-$source"
done
```

Use the same frozen inputs, independent page plan, launch options,
affinity and two ordered joins as the previous experiment. The
five-arm phase comparison selects `goosew-blocks` and uses
`--previous-installer "$tmp/goosew-adoption" --inline-installer
"$tmp/goosew-inline" --baseline-compiler "$tmp/goosew-release"
--compare-adoption combined --profile-parts --serial-spans
--prefix-trace --phase-stats --rounds 9 --no-proof`.

For the profiled binaries, set `repo` to the experiment worktree.
Use the same trainer and workloads for both sources.

```sh
python3 "$experiment/profile.py" "$repo" "$tmp/adoption.c" "$tmp/pgo-previous"
python3 "$experiment/profile.py" "$repo" "$tmp/blocks.c" "$tmp/pgo-blocks"
```

The driver runs the repository's `scripts/train_bootstrap_profile.py`
against a scratch seed with the exact source digest. It supplies the
original selfhost, test fixtures, stdlib and native header directories.
The trainer covers selfhost native, Wasm, bundled-host Wasm and check
modes, plus the four weighted conformance fixtures. Blot2 is held out.
The native build uses Clang 23.1.5 and uses its own profile.
[Previous profile identity](previous-profile.json) · [Block profile identity](block-profile.json) ·
[Previous profile data](previous.profdata.gz) · [Block profile data](block.profdata.gz).

The PGO cold screen selects `"$tmp/pgo-blocks/goosew"`, uses
`"$tmp/pgo-previous/goosew"` for both `--previous-installer` and
`--baseline-compiler`, and adds `--compare-adoption combined
--rounds 21 --plain-output --no-proof`.

The proof uses `--adoption both --two-join-plan --rounds 0
--plain-output`. The two missing-page plans and expansion boundary
reproduce with the [previous rejection instructions](../early-adoption/README.md#reproduce).

For the repeat, use the same profiled executables, remove
`--previous-installer`, and pass `--confirm-adoption --rounds 27`.
For the shared-profile control, compile the block source under the
same basename with the previous build's profile.

```sh
mkdir -p "$tmp/pgo-common"
cp "$tmp/blocks.c" "$tmp/pgo-common/seed.c"
(
  cd "$tmp/pgo-common"
  clang -D_GNU_SOURCE -std=gnu11 -O2     -fprofile-instr-use="$tmp/pgo-previous/bootstrap/profile.profdata"     seed.c -lm -ldl -pthread -o goosew
)
```

Use that executable in the same confirmation harness and run 31
rounds. [Shared profile identity](shared-profile.json).
