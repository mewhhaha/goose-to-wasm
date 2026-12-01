# Install the Blot2 prepare result with body-specific root versions

The experimental worker replaces 610 ordered body checks at
`prepare`. The two-worker configuration installs `initOpen` and
`prepare`, with `complete` still checked by the coordinator. It
matches the ordered compiler's checked IR, direct Wasm64 and four
warnings at 1, 4 and 8 jobs. Cold Blot2 still takes longer with both
workers enabled.
[Output proof](install-proof.json.gz) · [Measurements](analysis.json)

## Give each body the version it reads

The [previous prefix trial](../prepare-roots/README.md) supplied the
38 additions made by `complete` to symbol 3312. It fixed 78 later
expression roots and the symbol's final root list. It also exposed
those roots to 174 earlier expressions in 29 bodies that need the
original list. In this experiment a generated plan supplies the
original 19-entry list to those 29 bodies and restores the extended
list at each exit. The guard checks that the body has left the older
head untouched. All 174 regressions disappear.
[Body plan](bodies.txt) · [Scoped audit](scoped.log.gz)

The six remaining differences came from two earlier copies of symbol
4817's root list in one cloned body. Both copies now use an immutable
three-entry snapshot. The join verifies its values and order against
the coordinator's authoritative list. Keeping the three snapshot
rows separate avoids incorrectly aliasing a worker row whose tail
has a different local identity. The first probe required six direct
copies, and the next attempted to coalesce the snapshot with the
existing rows. Both rejected before applying the second result.
[Copy-count trial](copy.log.gz) · [Canonical-alias trial](copy-proof.log.gz) ·
[Verified read trace](verified.log.gz)

The ordered audit finds all 163,689 expression-root lists, 22,839
symbol-root lists, 5,364 effect lists and 1,232 return-root lists
identical. All 1,607,143 node rows, 113,751 symbol rows, and the
specialization rows match byte for byte. Of the 37 ordinary tables
compared, 34 match byte for byte. The environment and syntax
indexes have identical populated entries and differ only in the
lengths of the trailing empty spans. One variable row still differs
in its temporary `seen` tag.
[Dependency comparison](verified-dependency-lists.json.gz) · [Table audit](verified.log.gz)

The root versions come from the frozen workload's diagnostic traces.
The join verifies the predicted lists against the ordered producer
before using them. The 1-, 4- and 8-job proof then exercises actual
installation and checks output digests and both installation events.
These probes cover the pinned workload and the selected launch.
[Install trace](install-proof.log.gz)

## Measure cold compilation

These runs rotate both arms on the same Clang 23.1.5 `-O2`
executable and frozen inputs. The host is a Ryzen 7 7800X3D,
with the process pinned to CPUs 0–7. The workload is an uncached
direct Wasm64 `-O0 --jobs 8` compile. The plain runs omit the phase
statistics and projection traces.

| Cold series | Ordinary median | Worker median | Paired median change | Wins |
| --- | ---: | ---: | ---: | ---: |
| First, 16 pairs | 1,500.9 ms | 1,545.5 ms | +68.9 ms | 1/16 |
| Repeat, 16 pairs | 1,509.1 ms | 1,560.3 ms | +71.7 ms | 2/16 |
| Combined | 1,505.8 ms | 1,556.7 ms | +71.7 ms | 3/32 |

The combined 95% resampling interval for the paired median is
+46.6 to +80.7 ms. The separate five-pair profile finds +23.0 ms
of pure checking and +50.1 ms of lifetime work. The median
ownership phase of the `prepare` join is 7.0 ms. Node preparation
adds 3.0 ms. The remainder includes publishing rows and closing
the packet.
[First series](timing-first.json.gz) · [Repeat](timing-repeat.json.gz) ·
[Phase runs](timing-phases.json.gz) · [Analysis](analysis.json)

## Trace the lifetime regression

After `prepare`, the worker path has a median of 26 MiB of
large pages covering the node array. The ordered path has 96 MiB,
with identical node bytes. In a separate seven-round comparison
on one executable, explicitly restoring the large pages takes
9.17 ms and returns the node array to 96 MiB. It reduces
lifetime analysis by 34.0 ms and cold wall time by 28.9 ms at
the paired medians against the unmodified installer. The restored
path still takes 53.6 ms longer than its ordinary control at
the paired median. All runs check the two installs, Wasm and
warnings.
[Page traces](pages.log.gz) · [Restoration runs](pages-restore.json.gz) ·
[Page summary](page-summary.json) ·
[Guarded launch follow-up](../prepare-launch/README.md)

The next incremental experiment is to keep the coordinator's
large pages resident through both worker launches. The restoration
comparison measures how much the current layout costs. Preserving
the pages would also avoid the roughly 9 ms restoration pass, but
would still leave the independent launch and ordered join costs.
The larger change is to publish worker-local typed rows with stable
body and specialization IDs and use recorded root versions to
validate them at demand. That would let `complete` and `prepare`
coexist in the pipeline and reduce the work spent matching and
rebuilding global tables. The current two-worker path gives both
correctness and timing controls for that change.

## Reproduce

Generate the root-prefix C and runner from the
[previous experiment](../prepare-roots/README.md#reproduce). The prefix C
SHA-256 is `5dab4c47453896ac60658bc5e6472dc70e77979c37e7478f58c1eff53e8f8a16`.
Apply `body-scope.py` with that C and `prefix-alias.log.gz`, and apply
`body-scope-run.py` to the runner. Build with Clang 23.1.5 using
`-D_GNU_SOURCE -std=gnu11 -O2 -lm -ldl -pthread`.
Use the frozen inputs and [check script](../launch-mirror/check.sh).

The options below apply to all runs.

```text
--launch 9854 --index-bounds --early-ownership --stream-call 1035240
--stream-callee 1028544 --extra-alias --structural-keys --pooled-operation-keys
--capture-owner-spans --mapped-declarations --plain-output
--prepare-root-mode early --prepare-root-prefix
```

- For the audit, add `--only audit-second --prepare-origins
  --prepare-differences --prepare-root-trace --dump-dependencies DIR`.
  Run `build-plan.py LOG PLAN` on the prefix-control trace. Add
  `--prepare-body-roots PLAN` and repeat to check the earlier scopes.
  These audits intentionally stop before further checking.
- Apply `copy-root.py` and `copy-root-run.py` to the scoped compiler
  and runner. Add `--prepare-copy-root` to the scoped audit.
- Apply `install-run.py` to that runner. Retain the common options
  and the body plan and copy switch, add `--prepare-install`, and
  remove the audit options. Use `--rounds 0` for the six-install proof.
  Use `--rounds 16 --no-proof` for each plain series. For the phase
  series use `--rounds 5 --no-proof --merge-profile --phase-stats`.
- For the page telemetry, add `--data-pages --serial-spans` to the
  phase run. For restoration apply `restore-pages.py` to the final C,
  rebuild, and add `--compare-collapse` to the telemetry run. Use
  `pages.py RUNS OUTPUT` to summarize the page traces.
