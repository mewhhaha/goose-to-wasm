# Private checker storage for match expressions

The native workers ran the ordinary checker on copies of six Blot2 matches.
The coordinator checked the scrutinee normally and published the completed
arms in source order. A separate witness relocated five local symbols and
two newly allocated syntax nodes after an effectful generic call. It retained
the ordinary specialization order, checked IR, diagnostics and emitted
output at one, two and eight jobs.

The [prototype](experiment.patch) used worker-local node, type, token and
checker arrays. A candidate recorded the original arm identities, scratch
scopes and nodes, and the roots and proofs needed during publication. The
coordinator allocated scopes, symbols and added nodes at their original
positions in the checker traversal. The source, expected type and input
syntax had to agree at publication. This includes a match reached through an
implicit return with a new expression node ID. Workers discarded diagnostics
and unsupported cases so the ordinary checker handled errors in order.

## Correctness and cost

[Frozen Blot2 checks](blot.json) compared full checked IR, direct Wasm64 and all
four warnings. The [witness checks](witness.json) also compared native C and
diagnostics. The witnesses exercised nested scopes, local declarations, a
synthetic numeric cast, generic specialization, an effectful call before the
match, a shadowed scrutinee, enum arms and duplicate-pattern rejection.
The native executable included the worker-pool dispatch generated for
`gp_match_dispatch`.

On Blot2, six of 28 candidates were published. They used private scopes and
returned typed arms, with no additional symbols or syntax nodes. The
[audit](audit.json) measured 0.399 ms of ordinary checking on that work.
Preparation and publication took 1.621 ms and 0.107 ms respectively.
Those figures are medians of six measured rounds.

The [paired result](paired.json) used one Clang 23.1.5 `-O2` binary and
seven timed rounds with counters disabled. All arms used eight jobs and
direct Wasm64 `-O0`, pinned to CPUs 0–7.

| Mode | Median cold (ms) | Paired cold change (ms) | Paired type checking change (ms) |
|---|---:|---:|---:|
| Control | 1,430.98 | 0.00 | 0.00 |
| Duplicate control | 1,431.13 | −5.12 | +1.94 |
| Private match storage | 1,430.58 | +1.39 | +0.66 |

Type-checking time excludes lifetime analysis. There was no repeatable cold
speedup. The prototype was archived after the performance screen, which
did not run full qualification.

## The next allocation boundary

The [window analysis](windows.json) groups body and argument work by owner
using the [allocation trace](../state-cost/README.md). It estimates the cost
of treating every call's selection and conversion as coordinator work.
Both groupings contain 98.60 ms of body and argument work in the recorded
round.

| Grouping | Windows | Work in windows ≥10 µs | Work in windows ≥50 µs |
|---|---:|---:|---:|
| End a window at every selection and conversion interval | 93,539 | 16.24 ms | 11.22 ms |
| End a window only at tracked type, effect or specialization growth | 26,213 | 48.53 ms | 24.67 ms |

Net table growth misses writes to existing entries and does not establish
independence. The second grouping is an optimistic bound on coalescing.
The difference favors keeping read-only call work with the body worker.
A focused continuation can start with argument checking and a call to an
already prepared function, then send a request only when coordinator
state is required. The longer-term architecture needs worker-local bodies,
ordered publication of effect and specialization changes, and explicit
validation of the state read across each yield.

## Reproduction

Apply `experiment.patch` at `e205c36`. Emit the patched compiler as native
C with the verified baseline at `-O2 --jobs 1` and compile it with Clang
23.1.5 at `-O2`. Use that compiler to emit and build the candidate again,
so its new native dispatch hook is lowered. Run [blot.py](blot.py),
[witness.py](witness.py) and [audit.py](audit.py) with the candidate and the
[parent experiment's pinned inputs](../README.md). For the timing harness,
run with `GOOSE_CHECK_WIDE_BODIES=1` in every arm and
`GOOSE_CHECK_MATCH_ARENAS=1` in the candidate arm. Unset the other checker
toggles and stats controls.

To regenerate the window analysis, run
[group-windows.py](group-windows.py) on the saved
[trace](../state-cost/final-round.tsv.gz).
