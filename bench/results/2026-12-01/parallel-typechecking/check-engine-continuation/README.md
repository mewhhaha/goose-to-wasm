# Resume the native checker across real Blot2 calls

A worker now checks `checkEngine` on its own native stack and
resumes after eight ordered calls handled by the coordinator.
The largest call creates 883 specializations. At 1, 4, and 8 jobs
all 18 comparisons match the reference checked IR, Wasm64, and
four warnings. The specialization and binding rows are also
byte-identical at the return from `checkEngine`.
[Output and state matrix](proof.json) · [Proof trace](proof.log.gz).

## Retain the checked state across the call

The experiment uses the full checker on both sides, starting with
the existing native region loan. The worker keeps its native
activation, checked prefix, and lexical state on its stack. At a
selected call it passes the ordinary checker's arguments and
region registry to the coordinator. The coordinator makes the
ordinary call, including overload selection, specialization,
callee body checking and effects, then returns its type to the
waiting continuation. The worker proceeds from the same
activation. One native thread at a time owns the mutable region
state in this witness.

The first version proved the handoff with four light calls. A
trace of the ordinary checker inside `checkEngine` recorded 232
call visits, six of which grew the specialization table. The
call to `checkEngineBody` at node 634403 grew the table from 661 to 1,544 rows and took
68.73 ms in that sample. The final matrix crosses that call as
well as the smaller calls on either side. The coordinator returns
the same type and creates all 883 rows in each run, followed by
one more specialization from the next call. The state proof
captures every specialization and binding row and the declaration
heads at function return.
[Ordinary call profile](site-profile.log.gz) · [Witness source](resume.c).

| Median in the six exact-output combinations | Time |
| --- | ---: |
| Whole function on worker, including nested checking | 67.44 ms |
| Resumed regions on worker | 1.12 ms |
| Eight calls on coordinator, including nested checking | 66.44 ms |
| Eight exchanges, excluding coordinator checking | 0.091 ms |

The worker retains real compiler state and resumes across an
ordered call with substantial allocation. The witness only
moves a small share of this code onto the worker when the
coordinator handles the major nested call. It establishes the
cost of retaining the state. The body and its call take turns,
so this protocol alone offers little prospective cold speedup.

## Matched cold compilation

All 27 runs use one Clang 23.1.5 `-O2` binary, frozen Blot2 and
stdlib, direct Wasm64 `-O0 --jobs 8`, CPUs 0–7 of the Ryzen 7
7800X3D, and a fresh compiler process with no cache or Wasm
runtime. Every run matches Wasm64 and warning hashes.

| Arm | Wall median | Paired change vs ordinary | 95% resampled median interval | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| Ordinary checker | 1,816.38 ms | | | |
| Whole function on worker | 1,762.70 ms | −2.62 ms | −55.81 to +50.17 ms | 5/9 |
| Worker resumes across eight calls | 1,848.64 ms | +4.87 ms | −17.62 to +102.34 ms | 3/9 |

The retained stack and region loan leave the cold speedup
unproven. The incremental mechanism costs about 0.09 ms across
eight exchanges, with roughly 1 ms of worker checking in this
configuration. The 66 ms nested call is the place to look for
larger regions with work that can proceed independently.
[Raw timings](cold.json) · [Paired analysis](summary.json).

## Find work inside the large call

A separate checker tree trace measures what Goose does when it
type-checks `checkEngineBody` and the functions it reaches. Each
of three runs records 2,697 check entries and matches Wasm64 and
warnings. These are inclusive medians from the instrumented build.

| Checked function | Time | Specializations added during the check |
| --- | ---: | ---: |
| `checkEngineBody` | 75.27 ms | 883 |
| ↳ `collectModuleHeaders` | 66.17 ms | 736 |
| ↳ ↳ `validateMemberRequirements` | 33.21 ms | 322 |
| ↳ ↳ `effectHeaders` | 12.86 ms | 144 |
| ↳ ↳ `importCatalog` | 12.73 ms | 177 |
| ↳ `validateModuleBodies` | 7.58 ms | 139 |

The checked call graph rules out these calls as an inexpensive
pair for a speculative launch. Of the distinct bodies checked
under `effectHeaders`, 387 are reachable from
`validateMemberRequirements` in the final checked IR. They account
for 12.45 ms of the earlier check at the median. Starting the later
check after the earlier result instead leaves 0.63–2.60 ms before
ordinary demand, bounding the gap by the parent's unattributed
time. The earlier `importCatalog` also supplies 296 reachable
bodies, two directly called by `validateMemberRequirements`.
A static checked call graph does not capture all mutable checker
reads. These figures measure the existing call dependency and
show how little clean launch time these boundaries leave.
[Dependency counts and gap bounds](dependencies.json).

A larger change would leave shared parsed declarations immutable,
give workers separate checked nodes and local state, and reserve
ordered coordinator work for publishing specializations and effects.
The continuation proves one way to retain local state across that
boundary. Separate mutable state and a read contract are needed for
multiple workers to overlap. The tree shows why dispatching only
the ~1 ms around the call cannot displace much of this workload.
[Tree timings](tree-summary.json) · [Raw trace](tree.log.gz).

## Reproduce

Use the [previous experiment](../prepare-at-demand/README.md#reproduce)
to generate `prefault.c`. Build the probe using the same Clang
23.1.5 invocation, with `tmp` and `experiment` set to the
temporary and report directories.

```sh
python3 "$experiment/build.py" "$tmp/prefault.c" "$tmp/resume.c"
clang-23 -D_GNU_SOURCE -std=gnu11 -O2 -Wno-parentheses-equality -pthread \
  "$tmp/resume.c" -lm -ldl -o "$tmp/goosew-resume"
```

The generated C SHA-256 begins `a7ec835bcbac`. Pass the frozen
Blot2 entry and stdlib from the previous experiment to the runner.

```sh
taskset -c 0-7 python3 "$experiment/measure.py" "$tmp/goosew-resume" \
  "$entry" "$stdlib" "$tmp/proof.json" \
  --call 632209 --call 1077398 --call 633017 --call 633052 \
  --call 633966 --call 1080482 --call 634403 --call 634406
```

Add `--rounds 9` for the cold series. The call profile uses
`--mode ordinary --profile-calls --jobs 8 --kind wasm` in place
of the call selection. The summary script accepts the proof
JSON followed by the cold JSON.

For the separate tree trace, apply `tree.py` to the generated
resume C to produce a profiling executable. Its C SHA-256 begins
`f6bb42e85d42`. Set `GOOSE_PROFILE_ENGINE_TREE=1` and use
`--rounds 3 --mode ordinary`. Run the usual compiler once on
the same frozen inputs with `--wasm-stats` to obtain function
names. Pass the uncompressed tree log and those statistics to
`tree-summary.py`.

To check those dependencies, dump checked IR with `--dump-ir` on
the same frozen inputs and pass that dump and the uncompressed
tree log to `dependencies.py`.
