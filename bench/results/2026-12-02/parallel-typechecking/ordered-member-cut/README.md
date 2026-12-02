# Start the Blot2 member worker from completed ordered prerequisites

Both tested cuts still make the worker repeat checking. Starting
after `effectHeaders` gives the worker a complete copy of the
coordinator's state at that return. Even so, asking it to check
`lambdaExpression` first triggers 322 specializations instead of
the 13 that ordered checking adds there. Starting after the ordered
`lambdaExpression` call gives the remaining two worker results
more lead, but both have different specialization keys. No new
result enters the ordinary checker.
[Frame and key comparisons](frames.json) · [Measured summary](summary.json).

The body names follow the [compiler's function map](../member-ordered-install/names.json).
The `infer` selector and trace filenames retain their historical
spellings for the later `lambdaExpression` cut.

## Use the real ordered state

The [first-worker experiment](../shared-first-worker/README.md) lost
the lead for two of the three bodies when it added missing pages to
the sparse launch image. This test moves the observer to the actual
return of two prerequisite bodies. A dense fork supplies all live
checker tables and the active call stack at the cut. This avoids
estimating which subset of effects a receipt would have to contain.
The child checks the requested bodies in sequence and emits a trace.
The coordinator retains all four existing worker installations and
performs the ordinary checks for these three additional bodies.
[Probe generator](build.py) · [Runner](runner.py).

The three archived serial traces put `lambdaExpression`,
`providerBlock`, and `inferScheduledGlobal` at 9.4–11.2, 18.6–21.6, and
25.5–27.7 ms after `effectHeaders` returns. Ordered checking creates
another 136 specializations before the first of those calls, 231
before the second, and 304 before the third. The later cut still
precedes 82 and 155 specializations before the two remaining calls.
The number of intervening specializations bounds the missing state by
allocation volume. Some are unrelated to the candidate checks.
[Original traces](../../../2026-12-01/parallel-typechecking/relocation-directory/README.md#locate-serial-work-worth-moving).

## Identify the first divergence

Each key trace compares the ordered sequence of appended
specialization keys and compares checker entry frames by declaration
token and parent relative to the sampled body.

| Worker launch cut | Body | Ordered / worker frames | Ordered / worker specializations | First different entry, ordered / worker |
| --- | --- | ---: | ---: | --- |
| `effectHeaders` return | `lambdaExpression` | 38 / 837 | 13 / 322 | `contextualLambda` / `canonicalLoop` |
| `effectHeaders` return | `providerBlock` | 67 / 71 | 9 / 9 | `templateValue` / `unifyRequirement` |
| `effectHeaders` return | `inferScheduledGlobal` | 43 / 43 | 24 / 24 | All 43 match |
| `lambdaExpression` return | `providerBlock` | 67 / 138 | 9 / 33 | `templateValue` / `pendingHasComptimeFieldVar` |
| `lambdaExpression` return | `inferScheduledGlobal` | 43 / 150 | 24 / 86 | `inferDeclarationNode` / `finishPreparedGlobalOwner` |

After `effectHeaders`, the worker's first requested check creates as
many frames and specializations as the coordinator adds across the
whole `validateMemberRequirements` call. Its later two bodies have
matching specialization keys and run only after that work. The
later cut avoids repeating the full subtree. The two remaining
bodies diverge after 11 and 22 matching frames respectively, before
either reaches a result that could be installed.
[Headers key trace](ordered-member-cut-headers.log.gz) ·
[Infer key trace](ordered-member-cut-infer.log.gz).

## Compare the cuts on cold Blot2

Seven rotating rounds use the same Clang 23.1.5 `-O2` executable
on CPUs 0–7 of the Ryzen 7 7800X3D. A fresh process compiles frozen
Blot2 and stdlib to direct Wasm64 `-O0 --jobs 8` with no compiler
cache or Wasm runtime. All 21 runs match the Wasm and warning hashes
and install the original four worker packets.

| Worker cut | Fork median | Observer median | Paired pure check change | Paired wall change |
| --- | ---: | ---: | ---: | ---: |
| No observer | | | | |
| `effectHeaders` return | 1.69 ms | 45.79 ms | +1.08 ms | −19.95 ms |
| `lambdaExpression` return | 2.06 ms | 24.04 ms | +4.09 ms | +13.79 ms |

The headers observer misses all 21 body deadlines. The later
observer finishes `providerBlock` 1.95 ms early at the median,
in all seven rounds, and `inferScheduledGlobal` 3.56 ms early in six of
seven rounds. The key trace rejects both for installation. Wall
differences span −113.92 to +48.67 ms and −97.26 to +105.21 ms for
the two cuts. The ordinary checking work remains present across
the three arms, and the wall timings establish no cold gain from
moving checking.
[Raw timings](ordered-member-cut-timing.json) · [Trace](ordered-member-cut-timing.log.gz).

The 12 separate output comparisons cover both cuts, checked IR and
Wasm, and one, four, and eight jobs. All match the reference output
and warnings. Both observers complete successfully in each
configuration and each coordinator installs the four original
packets. [Output matrix](proof.json).

The near-term option is to keep the four existing installations
and look for the next chunk whose prerequisites are ready
before launch. A further round of copying these three bodies'
complete prerequisites would have to fit in the measured 2–4 ms
lead left by the later launch, including validation and adoption.
The larger option is to give workers dependency-ready statement or
call regions with local IDs. The coordinator would publish each
proven callee signature and specialization identity as it becomes
available, then install checked results in ordinary order. The
first frame differences provide test cases for the dependency
contract. It must handle recursive effects and already resolved
body state, which the two return cuts leave entangled. No speedup
is measured for that redesign.

## Reproduce

Apply the current [first-worker generator](../shared-first-worker/README.md#reproduce)
to produce `shared-member-census.c` and `measure-shared-member.py`.

```sh
python3 "$probe/build.py" "$tmp/shared-member-census.c" "$tmp/ordered-member-cut.c"
python3 "$probe/runner.py" "$tmp/measure-shared-member.py" "$tmp/measure-member-cut.py"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
    "$tmp/ordered-member-cut.c" -lm -ldl -o "$tmp/goosew-dispatch-ordered-member-cut"
```

The generated C hash begins `3e1a25e5e7d6` and the executable hash
begins `71d446ca3ed5`. Use the same frozen inputs, launcher and
node-only plan. For the timing, use the dense comparison command
from the first-worker probe with `--compare-member-cuts --rounds 7`
in place of `--compare-member-observers --rounds 5`.

For either key trace, use the dense single-arm command and set
`GOOSE_FIRST_MEMBER_RETURN=headers` or `infer` and
`GOOSE_FIRST_MEMBER_KEYS=1`. Run the adjacent first-worker
`summarize.py` on the JSON reports with their trace files. Run
`frames.py --stats WASM_STATS --ordinary ORDINARY_TRACE ... -- KEY_TRACE ...`
with the frozen workload's function-name statistics and the three
archived serial traces.

For the output matrix, repeat the dense single-arm command for
`--only-jobs` 1, 4 and 8 and `--output-kind` ir and wasm with both
cuts. Omit the key flag. Name each report
`ordered-member-cut-proof-JOBS-KIND-CUT.json` and pass their parent
directory to `proof.py`.
