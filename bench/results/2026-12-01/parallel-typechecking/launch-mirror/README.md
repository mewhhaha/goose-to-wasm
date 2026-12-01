# Share a read-only launch image between Blot2 workers

The two workers still replace 2,043 ordered checking frames in
`initOpen` and `complete`. A read-only view of the launch bytes
removes most software write tracking from each worker. The two
joins reproduce ordered state and match checked IR, Wasm, and
diagnostics at one, four, and eight jobs. The tested configurations
leave the cold speedup unproven.

## Keep the original bytes available

The [previous two-checkpoint design](../../../2026-11-30/parallel-typechecking/merge-cost/ordered-handoff/body-publication/README.md)
copies the hot launch windows before both workers fork. Each
worker then saves copies of those same pages when its checker
first writes to them.

The new design backs the copied windows with a temporary memory
file. Each worker maps the bytes privately at the expected
checker addresses and retains a read-only view of the launch
bytes. Linux copies written pages as needed. The encoder reads the
original rows from the read-only view. Uncovered pages keep the
existing first-write tracker. Both packet layouts and their
consumers retain the same ordered row encoding.

| Nine matched rounds with full root transfer | First packet, existing | First packet, mirror | Second packet, existing | Second packet, mirror |
|---|---:|---:|---:|---:|
| Software write faults | 1,146 | 227 | 1,209 | 404 |
| Saved pages | 4,525 | 849 | 4,771 | 1,551 |
| Worker check | 45.8 ms | 41.0 ms | 69.9 ms | 64.6 ms |
| Encode | 5.7 ms | 7.0 ms | 6.8 ms | 8.1 ms |
| Packet late at demand | 7.1 ms | 2.7 ms | 8.3 ms | 6.6 ms |

Pure type checking improves by 7.2 ms at the paired median versus
the previous worker path. The file-backed launch copy and the final
byte scan consume some of the savings. Relative to ordinary
checking, the mirrored path adds 5.1 ms of pure checking and 20.0 ms
cold at the paired medians. [Matched rows](full-compare-9854.json.gz).

## Avoid visiting unchanged pages and install guards once

A separate option reads the worker's own Linux page flags before
encoding. When a private file page still points at the launch file,
the encoder can skip the page. A file page that the worker has
never faulted in can also be skipped in the later variant. Swapped
and anonymous pages still take the byte comparison path. The
validation mode rereads the skipped pages and verifies all their
bytes. [Linux pagemap documentation](https://docs.kernel.org/admin-guide/mm/pagemap.html).

In a nine-round comparison, the file-page check reduces median
encode time from 7.0 to 6.7 ms for the first packet and 8.1 to
7.5 ms for the second. Its pure-checking delta against ordinary
is +4.6 ms. The two worker variants have opposite signed cold
deltas and both cold bootstrap intervals cross zero.
[Page comparison](page-compare.json.gz) · [Proof](page-proof.log.gz).

The guard variant prepares a private alias of each worker window
and installs its omitted-page guards before forking. Both workers
inherit that guarded view. The coordinator spends about 0.6 ms
installing 718 guards once. Median worker setup falls from about
3.0 ms to 1.5 ms per worker in the seven-round comparison.
If guard preparation is unavailable, the worker can still protect
the omitted ranges after starting. Deleting the first required
range exercises rejection and reproduces the ordinary Wasm and
warnings. [Guard comparison](guarded-timing.json.gz) ·
[Missing-page proof](guarded-missing-page.log.gz).

## Verify both ordered joins

The first configuration omitted the worker's root-transfer
arguments. Its installed Wasm and warnings matched, but a separate
audit comparing the second join to ordinary checking found seven
differences in root, effect, and return-root tables. The same
failure occurs with the previous write tracker. The matched
comparisons and proofs below include root transfer and the
ordered root audit. The earlier output-only repeat in the
[sparse join report](../sparse-join/README.md#compare-the-two-checkpoint-design)
used the incomplete configuration.
[Previous tracker control](no-root-control.log.gz) ·
[Mirror without root transfer](audit-second-9854.log.gz).

With root transfer, the shadow comparison verifies 39 tables at
the first join and 37 at the second, including specialization
order. It compares 292,159 ordered root bindings across 173,153
lists. The 1/4/8-job matrix installs both packets and reproduces
each pinned checked IR, direct Wasm64, and the same four warnings.
The two packet sizes are 7,543,760 and 9,162,370 bytes in both
the previous and mirrored paths. With the experiment disabled,
the two compiler binaries agree on all 10,061 usual equivalence
comparisons. [Mirror audit](full-proof-9854.log.gz) ·
[Guarded matrix](guarded-proof.json.gz) ·
[Guarded audit](guarded-proof.log.gz) ·
[Ordinary equivalence](ordinary-equivalence.json).

## Measure cold compilation

Every timing series uses the frozen Blot2 and stdlib from its
predecessor, direct Wasm64 `-O0 --jobs 8`, no compiler cache, and
CPUs 0–7 of an AMD Ryzen 7 7800X3D. The host is Linux 7.3.5.
Arms within each series run the same Clang 23.1.5 `-O2`
executable. The controls and candidates rotate each round.
Other builds were active on the host. A duplicate diagnostic
timing ran briefly during the plain guard repeat and was stopped.

| Series | Compared with ordinary | Paired cold change | Paired pure checking change | Cold wins |
|---|---|---:|---:|---:|
| 9 rounds, phase | Previous worker tracker | +30.8 ms | +12.3 ms | 1/9 |
| 9 rounds, phase | Mirrored worker windows | +20.0 ms | +5.1 ms | 2/9 |
| 9 rounds, page comparison | Mirror and page flags | +25.5 ms | +4.6 ms | 2/9 |
| 7 rounds, guard comparison | Mirror, page flags, inherited guards | −0.4 ms | +6.6 ms | 4/7 |
| 24 rounds, plain CLI | Mirror, page flags, inherited guards | +7.2 ms | | 10/24 |

The plain CLI repeat's 95% bootstrap interval for the paired
median spans −14.8 to +15.4 ms. Its ordinary and worker medians
are 1,701.3 and 1,699.0 ms. Both packets still reach demand late
by 2.1 and 4.4 ms at their medians.
[Plain repeat](guarded-repeat.json.gz) · [Timing summary](summary.json).

## Restore the coordinator's large-page layout

A background helper starts after the second worker finishes and
restores the coordinator's existing 2 MiB windows during
publication. The final join restores the newly appended tail.
At the second join the node table has 90 MiB on large pages
with the guarded worker and 92 MiB with restoration, matching
ordinary checking. The median background and tail work are
0.57 ms and 0.26 ms.

In nine paired rounds with mapping telemetry, restoration adds
2.9 ms cold and 14.6 ms of lifetime analysis at the paired medians
against the guarded worker. The cold interval spans −40.6 to
+48.1 ms. The output matrix still passes. The large-page change
leaves the remaining cold difference unexplained.
[Mapping trace](dense-timing.log.gz) · [Paired data](dense-timing.json.gz) ·
[Output proof](dense-proof.json.gz).

## Check the earlier launch

The alternate cut at 548343 matches both ordered state audits.
The first and second packets arrive 7.5 and 1.5 ms early at
their medians. Cold compilation is still 44.8 ms slower in
nine plain pairs, with one cold win. Earlier readiness alone
leaves the launch and relocation work on the critical path.
[Earlier audit](earlier-audit.log.gz) · [Earlier timing](earlier-repeat.json.gz).

The remaining incremental opportunity is preparing the two
packet outputs before demand. The 24-round repeat leaves about
2.1 and 4.4 ms of median wait at the joins. Moving all of it
off the critical path would only cover a few milliseconds.
More window tuning would leave the 34.6 MB launch copy and
ordered ID relocation in place.

A larger experiment is to create worker-owned append and scratch
arenas at checker entry. Workers can publish completed scopes
and specializations to an ordered coordinator and resume when
their dependency is available. That can remove the launch copy
and most global-table relocation while providing a route to more
parallel coverage. It requires changing allocation and call
continuations. Ordinary checks for these two groups take roughly
65 ms on the sampled workload, which bounds the serial checking
the current boundary can remove before coordination costs.


The [arena backing follow-up](../arena-backing/README.md) allocates
those launch windows in the checker itself and shares the original
bytes across both worker forks.

## Reproduce

Generate the C and runner from the
[two-checkpoint experiment](../../../2026-11-30/parallel-typechecking/merge-cost/ordered-handoff/body-publication/README.md#reproduce),
including the `ancestor-log.py` step for the compiler. The input
C SHA-256 is
`43b3611d3adbdb6336b80d19d1aaedceb74a6c87615bcfe016f0f52ac0fc429c`.
Apply `mirror.py`, `kernel-pages.py`, `guards.py`, and optionally
`dense-after.py` to successive C files. Compile with the
same Clang invocation. Apply `run.py`, `pages-run.py`, and
`guards-run.py` to successive runner files.

Invoke [check.sh](check.sh) with bash from the earlier benchmark directory
with the compiler, runner, and output JSON. It supplies both
root arguments, the ordered audit, and the two-checkpoint flags.
Add `--launch 9854 --dual-hybrid-plan PLAN_DIR/hybrid.txt`.
Generate that plan using the prior instructions and the
`--dirty-minimum 512` option.

- Use `--launch-mirror --rounds 0 --plain-output` for the
  mirrored proof. Add or substitute `--mirror-pages
  --validate-mirror-pages` and `--mirror-guards` to prove
  the later options.
- Use `--compare-mirror --rounds 9 --no-proof` for the mirror
  comparison. Add `--compare-mirror-pages` for the page
  classification comparison.
- Use `--mirror-pages --compare-mirror-guards --rounds 7
  --no-proof` for the guard comparison, then `--mirror-guards
  --mirror-pages --rounds 24 --plain-output --no-proof` for
  the two-arm repeat.
- Add `--compare-async-collapse --data-pages --rounds 9 --no-proof`
  with both guard and page options for the layout comparison.
- For rejection, remove the first `R 0 4` line from
  `hybrid.txt` and keep that table's write ranges. Run with
  `--mirror-guards --mirror-pages --expect-sparse-reject
  --only install --plain-output`.
