# Verification and reproduction

## Correctness

The [baseline](base.txt), [proof extension](proof.txt) and [combined prototype](holders.txt) produced identical logical and structural fingerprint lines, including activation counts, ordered effects, frame parents, exits and exported provenance. They agreed at each discovery boundary, at the 2,000-frame sample and after validation. The diagnostic builds [recheck every positive cache hit](check.py). The timed builds omit the probes.

The [fixture report](contracts.json.gz) covers 135 repository fixtures selected by the [source filter](contracts.py) plus [six focused cases](cases/). All three diagnostic builds agreed on status, diagnostics, recorded state and emitted Wasm. There were 75 successful compilations, 66 rejections and 88 inputs with state traces. Only nine inputs recorded a nonempty plain shrink in a completed validation. Two exercised the broader shortcut and two exercised the holder cache. The diagnostic builds bypassed the size threshold for separate shrink propagation so small cases could reach that path.

Plain upstream Goose v2026.6 agreed with all six focused outcomes. Repeated shrinks of globals, a choice between two possible owners and nested calls passed. Introducing a reference used after a later shrink failed in each case. The [large-input test](large.py) adds 5,000 simple functions to each source to exercise the normal size threshold with the three optimized compilers. [All six comparisons](large.json) matched across the three optimized binaries, including the three expected rejections.

These are targeted comparisons. See the later [release checks](../../../../selfhost/results/2026-12-17/snapshot-98/README.md) for full qualification, including the incremental cache and parallel validation tests.

## Measurements

The [baseline trace probe](probe.py) records nonempty mapped plain shrink effects. The [analysis](analyze.py) groups them by guard outcome and stage. Path 0 is an immediate return, 1 has no future use, 2 returns from the later proof cache, 3 proves local disjointness and 4 enters the ordered holder scan. Only 7,406 repeated keys missed the initial slot match. This count includes other causes such as a prior check that never installed a proof. It cannot be attributed entirely to hash collisions.

The offline holder simulation uses activation, frame, local growth, global liveness, stored version, byte-view state and type. It predicts 17,175 positive hits with 64 slots versus 17,332 with 1,024. The actual implementation uses conservative counters that also change when entering and leaving an island. Its 17,035 verified hits are the relevant result. The sequence analysis uses the first nonempty effect's state and groups by activation, callee and call signature. It measures potential coverage only.

The [shared measurement harness](../recursive-rechecks/measure.py) names the first candidate `version` and the combined one `work`. Both [the first build](version-build.txt) and [the second](work-build.txt) used the [same training recipe](../recursive-rechecks/build.sh) with separate Clang atomic profiles. Each regenerated its own C byte for byte. The baseline is the [Snapshot 97 source build](../snapshot-97/base-boot.json).

Each experiment rotates all six orders of the three compilers twice. All use fresh processes, the daemon disabled, automatic jobs, `-O2`, Direct Wasm64 and the [frozen self-build](https://github.com/mewhhaha/goose-to-wasm/tree/aeb051c4d6aace8fea3663910425b069433c6cba). Every measured build matched Wasm SHA-256 `5534513cc8b02257af00ce04fea790386134e0eef6b55ca1ddfeecc2dee1e43f`. The [lifetime hook](../lifetime-profile/control.c) checks its timing boundaries against the compiler's statistics and counts main-thread user instructions. Uninstrumented whole-process counts include workers. The tests use separate runs. Differences in code generation and scheduling can affect both.

## Reproduce

From [the original experiment checkout](https://github.com/mewhhaha/goose-to-wasm/tree/38e5f3ec5600ca7f1a4e258f909ff3e8467a8495), use the [compile lab prerequisites](../../../COMPILE_LAB.md), Clang 23.1.5, matching llvm-profdata, and plain Goose v2026.6. Use a fresh work directory outside the checkout. The compiler source matches [the original revision](https://github.com/mewhhaha/goose-to-wasm/tree/52b8408662edc873366c4ba25468f43c7a2221d9).

```sh
python3 scripts/bootstrap.py --verify --cc clang-23
profile=bench/results/2026-12-17/shrink-replay
"$profile/replay.sh" /tmp/goose-shrink-study "$PWD/build/bin/goosew" \
  "$PWD/build/upstream-v2026.6/goose-v2026.6-linux-x64/goose"
```

[The driver](replay.sh) prepares private source copies, rebuilds the two candidates, collects traces, checks contracts and runs the comparisons. The quiet test waits up to 120 seconds to start six rotations. Check `complete` before using its results. Save the reports and remove the disposable directory after verification.
