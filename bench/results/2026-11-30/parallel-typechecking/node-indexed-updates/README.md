# Pack private checker updates by node ID

The coordinator can keep its node writes in a dense array of private
rows. A logical node index maps to the original row or its private
copy. A second array records the modified IDs in write order so the
coordinator can return precisely those rows to their original
addresses after the worker exits. The two lookup variants store a
32-bit private slot or a byte displacement from the original address.

## Verify and time packed rows on Blot2

Both variants pass the original page-tracker audit, the protected
coordinator-view audit, all 39 compared checker tables, and all
1,341,126 checked node rows. The installed result replaces 909 serial
body checks. Checked IR, direct Wasm64, warnings and specialization
order match at 1, 4 and 8 jobs.

| Private view after globals | Bytes of node rows copied | Coordinator flush | Paired pure checking vs ordinary | Paired cold wall vs ordinary |
|---|---:|---:|---:|---:|
| Page-address directory | 21,630,976 | 2.60 ms | +23.63 ms | +37.79 ms |
| Packed slot index | 15,635,200 | 1.63 ms | +28.30 ms | +51.38 ms |
| Packed byte displacement | 15,635,200 | 1.66 ms | +24.38 ms | +14.83 ms |

The coordinator reserves an index for the tracked prefix. The table
above counts bytes copied from existing node rows. Index storage is
separate. The packed variants each touch 244,300 rows. The slot
variant increases launch-to-demand time by 5.26 ms in paired
rounds against the page directory. The displacement variant
changes that span by +1.58 ms and pure checking by +0.96 ms.
The cold wall values vary with the background load.
[Matched rows and proof](compare.json.gz), [selected trace](compare.log.gz).

The indexed-read probe specializes 4,530 generated reads where
a typed node-array reference is produced, used once and immediately
read. It leaves general node references in their original form.
The audited and actual installs pass at 1, 4 and 8 jobs. Within
nine matched rounds it reduces pure checking by 4.07 ms against the
packed displacement variant. Pure checking still rises by 30.08 ms
against the ordinary compiler. Cold wall time appears 15.65 ms
faster in that series, then runs 18.41 ms slower in the 11-round
two-arm repeat, which wins two of 11 pairs.
[Indexed results](indexed.json.gz), [two-arm repeat](indexed-repeat.json.gz).

## Correct relocation at the larger ordered call

The first collision in the larger \`run\` worker comes from
\`break\` and \`continue\`. The checker stores their target node
in the field named \`symbol\`. The packet now tags that field
as a node ID. All four trials pass the original conflict after
that repair.
[Raw collision](binding-trial.json.gz), [corrected target tags](jump-trial.json.gz).

The next declaration was generated from the same original variable
in both branches. Its name, type, lexical owner, slot, and flags agree.
The worker's scope has a different allocated ID. The optional
declaration matcher checks those fields and walks both scope parent
chains, including frame roots and owner nodes, before pairing a scope
or symbol. A second optional pass finds scope chains anchored to a
common prefix node whose kind and token agree.

The adaptive run pairs 1,615 declarations and 2,881 scope records in
the declaration pass. The syntax-anchor pass adds 2,622 scope records.
It reaches a conflict in the left-child field at node 58,320. Both
branches supply fresh child IDs at that position and the installer
still requires an exact ordered match. The other windows
reach the corresponding child conflict. These runs stop at the
merge check.
[Declaration matching](declaration-trial.json.gz),
[Scope matching and table sizes](scopes-trial.json.gz).

The next conflicts occur where both traversals create a checked child
for the same original parent. Matching the parent, all of the child's
typed fields, and its scope ancestry allows 3,338 additional one-to-one
row matches in the adaptive run. All four cases advance to a lowered
member call. Its two child rows agree byte for byte before relocation.
The parser stores a namespace token in the member's scope field, and
`check_call` copies that field onto the generated callee name. A lexical
scope lookup cannot establish the identity of that token.
The same trial checks all 39 state tables and produces the expected
Wasm64 in the smaller 909-body closure.
[Child fields](rewrite-trial.json.gz),
[Checked-child matching](rewrite-alias-trial.json.gz),
[Small-closure proof](rewrite-small.log.gz).

Relocating that token through the token table raises the adaptive run
to 4,695 matched child rows. It next stops at node 58,343, where both
branches create a call that contains another newly allocated callee.
The two later windows stop on the symbol of a destructuring binding
at node 103,567. The smaller closure again matches all 39 state tables
and the expected Wasm64.
[Namespace-token relocation trials](member-scope-trial.json.gz),
[Small-closure proof with relocation](member-scope-small.log.gz).

## Publish new rows directly from shared storage

The larger adaptive packet has about 159 MB of appended rows. The
worker can allocate seven of its largest append ranges in a shared
file-backed mapping. Its original prefix stays private. Publication
copies only the new bytes on the incomplete first page of each
range. The coordinator reads populated pages from the file mapping
after receiving the packet. The ordinary packet still carries
mutations to existing rows and appends outside the selected ranges.

The 909-body proof passes at 1, 4 and 8 jobs in both the two-table
and seven-table configurations. The seven-table variant puts
5.43 MB directly in shared storage, with 15,456 bytes copied from
partial pages. Logical packet size stays at 20.47 MB. Packing
takes 1.86 ms less in the paired median. The paired cold compile
still takes 57.54 ms longer than the ordinary compiler under the
load of that series.
[Small-closure benchmarks and proof](shared-small.json.gz).

Five alternating diagnostic pairs on the larger adaptive worker put
103.53 MB of its 182.47 MB packet directly in shared pages. The shared
and copied modes report the same 577,717 changed rows and stop on the
same child ID conflict. Shared storage cuts packing by **39.40 ms**
and adds **29.12 ms** to the worker check at the paired medians.
The packet arrives **2.44 ms later** relative to demand. The medians
of the individual phases do not add up to the median of this
difference. These are worker packet timings up to the merge check.
[Large packet comparison](shared-large.json.gz).

The smallest next check is to pair nested rewrites from the leaves
up and extend the declaration check to the identified binding.
That addresses two observed merge failures and establishes how much
of the larger closure is eligible. The turnaround budget also calls
for a larger change. Giving checked
subtrees stable allocation identities and publishing them as they
finish could let the ordered checker reuse early results before the
whole worker finishes. Direct append storage removes a measured
packing cost, while the worker's own checking time and publication
deadline still dominate the larger closure.

## Reproduction

Generate the [direct node writes directory C](../direct-node-writes/README.md#reproduction).
Apply [build.py](build.py), then optionally [indexed.py](indexed.py).
Build the generated C with Clang 23.1.5
\`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread\`.
Generate the [preceding measurement runner](../direct-node-writes/README.md#reproduction)
and apply [measure-rows.py](measure-rows.py) to it. Run on CPUs 0–7
with the same frozen input, stdlib and output validators.
The run labels specify the selected mode. Use \`--phase-stats --join-profile\`
for the row, indexed and repeat comparisons.

For the larger merge diagnostics, generate the
[ordered dependency profile C](../cycle-dependency/README.md#reproduction).
Apply [large-binding.py](large-binding.py), [jump-tags.py](jump-tags.py),
[decl-aliases.py](decl-aliases.py), [scope-aliases.py](scope-aliases.py),
and [packet-detail.py](packet-detail.py) in sequence to separate
scratch outputs. Compile the desired output at \`-O0\`. Apply
[measure-declarations.py](measure-declarations.py) to the existing
[larger installation runner](../cycle-dependency/try-install.py) and
use its two recorded plans with \`--declarations --scopes --details\`
for the final diagnosis. Use the matching subset of options for the
earlier stages.

To inspect the child fields after scope matching, apply
[rewrite-conflict.py](rewrite-conflict.py) to the output of
[packet-detail.py](packet-detail.py). Apply
[rewrite-aliases.py](rewrite-aliases.py) and pass `--rewrites` to the
larger runner to enable checked-child pairing in that diagnostic.
Apply [member-scope.py](member-scope.py) after it to relocate the
namespace token on the lowered callee.

Apply [shared-appends.py](shared-appends.py) to the final diagnostic C
and compile at \`-O2\`. Apply [measure-appends.py](measure-appends.py)
to the [state installation runner](../native-state-installation/measure-state.py)
and use \`--rounds 7\` for the smaller benchmark and proof. Run
[compare-large-appends.py](compare-large-appends.py) with the
generated larger runner, compiler, frozen entry, stdlib,
[measurement utilities](../native-live-ownership/measure.py), the
decompressed [adaptive plan](../cycle-dependency/adaptive.json.gz),
and an output JSON. Use \`--rounds 5\`.
