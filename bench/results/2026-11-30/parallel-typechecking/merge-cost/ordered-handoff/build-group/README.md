# Check the next Blot2 group before demand

The current handoff skips the ordered `complete` call and adopts its
worker state. `build` is the next major group in the same path. The
[earlier trace](../../../ready-groups/README.md) measures about 22 ms
for this group and about 850 body checks in the ordered traversal. This
experiment changes the worker target to `build` and leaves the ordinary
compiler authoritative for every trial.

The first three trials give the worker the same three prerequisite
checks as `complete`, then try adding `complete`, then `initOpen` and
`complete`. All three diagnose `solveObligationsPublic` with
`recursive cycle requires recursive declarations` at
`compiler-goose/src/direct/emit.goose:1202`. The coordinator rejects the
worker before installation and produces the expected Wasm and warnings.
The [earlier dependency trace](../../../cycle-dependency/README.md)
shows that the ordinary checker enters `solveObligations` first and
then checks its public wrapper. The speculative group enters the
wrapper first. [Core prerequisites](build-group-core.log.gz) ·
[Add completion](build-group-complete.log.gz) ·
[Add opening and completion](build-group-open-complete.log.gz).

Checking `solveObligations` first in the worker removes the recursion
diagnostic. The worker now reaches the actual packet merge with and
without an additional `complete` check. Both trials stop at the same
symbol field in source node `74699`. The worker and coordinator symbols
have the same declaration node, token, and owner, and different type
and scope IDs. The current relocation leaves the symbol unpaired. The
installer aborts the audit at this conflict and neither trial publishes
a result. The solver-first packet reaches the merge about 77 ms after
demand in this diagnostic. Adding the solver closure takes about 57 ms
in the worker. [Solver first](build-group-solver-first.log.gz) ·
[Solver plus completion](build-group-solver-and-complete.log.gz).

Publishing the already-checked solver dependency from the coordinator
would avoid repeating that closure. The existing dependency exchange
has a precedent for the public wrapper. Admitting the larger group
still requires proving which type and scope identities refer to the
same declaration and retaining the ordinary effect and specialization
order. The diagnostic results pin both the first ordering failure and
the next merge failure.

## Reproduce

Use the [sparse replica compiler](../sparse-replica/README.md#reproduce)
with the backing and cleanup variations available. Apply
[build-group-run.py](build-group-run.py) to that runner and use its
normal five positional arguments. Use `--freeze --root-audit
--split-apply --launch 9721 --worker-copy --wide-isolation
--stream-call 1038519 --stream-callee 1034809 --only audit-second`.

Pass one of the tested prerequisite lists with `--ordered-prelude`.

- Core uses `362578,1021135,1020802`.
- Completion appends `1037136` to core.
- Opening and completion append `1028193,1037136` to core.
- Solver first prepends `680647` to core.
- Solver and completion prepends `680647` to completion.

These are diagnostic failures. The output rows record rejection or
the conflicted audit and remain outside the cold timing results.

The [handoff follow-up](identity-and-reuse/README.md) traces matching
function symbols and capture metadata, measures dependency reuse,
and tests the next two calls from a single worker continuation.

The [body-local handoff](body-local/README.md) installs `build`
from the exact ordered boundary using file-backed new rows and
measures why the same result is late from the earlier worker.
