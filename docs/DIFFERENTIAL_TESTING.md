# Differential testing implementation checklist

**First milestone** — Compare 10,000 distinct generated programs across eight configurations. Reproduce and classify every disagreement, fix confirmed compiler defects and add permanent regression tests before expanding the generator.

The [existing suite](../tests/README.md) runs frozen expectations. The proposed differential runner will also run plain upstream Goose on the same inputs. Its files and commands below are planned deliverables. Check off each item when its evidence is available.

## Phase 1 — Establish a reproducible baseline

- [ ] Add `tests/differential_runner.py` with `baseline` and `replay` commands. Accept paths to both compilers, a case filter, worker count and a fresh output directory. Reuse [conformance](../tests/conformance.py) helpers for native and Wasm execution.
- [ ] Pin upstream v2026.6 and the [spec revision](SPEC_COVERAGE.md) at `052dc6ff`. Record each compiler and its own standard library, the C toolchain, Wasm engine and host, versions, hashes, flags, platform, source and inputs in `run.json`.
- [ ] Run the matrix below in isolated temporary directories with time, memory and output limits. Record one observation per program and configuration in `results.jsonl`. Log skips, crashes, timeouts and tool failures separately.
- [ ] Compare acceptance, rejection phase, warning categories, stdout bytes, exit status and trap category. Preserve original stderr. Compare optimization levels within each compiler as well as against upstream. Test the comparator with deliberate mismatches in `tests/test_differential.py`.
- [ ] Replay all 560 [harvested programs](../tests/fixtures/contracts/upstream-differential/harvest/manifest.json) against the new pin. Compare with the 1,120 [existing rows](../tests/conformance/cases.json) from the older survey. Keep the 77 historical exclusions visible with reasons.

| Compiler and target | Levels | Configurations |
|---|---|---:|
| Plain upstream Goose | `-O0`, `-O2` | 2 |
| goosew native | `-O0`, `-O2` | 2 |
| goosew direct Wasm32 | `-O0`, `-O2` | 2 |
| goosew direct Wasm64 | `-O0`, `-O2` | 2 |

**Exit check** — `summary.json` accounts for 4,480 configuration results across 534 execution fixtures and 26 rejection fixtures. Rejections stop before execution. Document changes from the historical reference, replay an individual result from its saved inputs and measure throughput.

## Phase 2 — Generate the first 10,000 programs

- [ ] Add a `generate` command backed by a seeded generator in `tests/differential/`. Track types, scope, ownership, borrow lifetimes and valid destinations. Bound recursion, loops and allocation. Keep the initial programs deterministic and self-contained.
- [ ] Save each source, input, seed, generator revision, intended outcome, feature tags and relevant [spec groups](SPEC_COVERAGE.md) in a corpus manifest. Deduplicate by source and input. Verify identical seeds reproduce identical bytes.
- [ ] Start with the proposed split below. Give each program one primary family and any number of secondary tags. Include valid programs, deliberate runtime traps and invalid variants that break one rule at a time.

| Primary family | Example interaction | Programs |
|---|---|---:|
| Array construction | Append a conditional result while another argument reads the receiver | 2,500 |
| Control flow | Return multiple values through a closure with a pending `defer` | 2,500 |
| Storage | Pass a root by reference and follow relative links through a reusable pool | 2,500 |
| Serialization | Round-trip variable records, then truncate a prefix or change a boolean byte | 2,500 |

- [ ] Run a small sample from each family first. Inspect generator mistakes, then run all 10,000 programs. Report unexpected rejections separately so invalid output cannot inflate successful execution counts.

**Exit check** — Archive the manifest, feature counts, timing and 80,000 configuration results. Account for all missing executions and give each disagreement a replay command. Keep generated output under `build/` or in CI artifacts.

## Phase 3 — Reduce failures and close the first milestone

- [ ] Add `reduce` to remove declarations, statements and fields, then simplify types, expressions and inputs. Preserve the failing configurations, phase and kind of disagreement. A parse error cannot replace a wrong-output failure.
- [ ] Save the original and smallest reproducing source, raw observations and replay command per failure. Re-run each reproducer in fresh processes. Isolate unstable results and group duplicates by failure signature and verified cause.
- [ ] Classify each case as a compiler defect, upstream defect, ambiguous rule, unsupported backend feature, generator mistake, infrastructure failure or nondeterministic result. Record the spec citation and disposition. Use [the return-copy examples](RETURN_COPY.md) to test handling of upstream disagreements.
- [ ] For each confirmed compiler defect, demonstrate failure before the fix and success afterward. Add the minimized fixture under [upstream-differential](../tests/fixtures/contracts/upstream-differential/), update the contract or focused assertion, and link it from the coverage map. Review expected results against the specification before freezing them.
- [ ] Re-run the same 10,000 sources and [qualify fixes](../tests/README.md#qualifying-a-change). Publish a report of unique causes, fixes, remaining exceptions and failed or skipped runs.

**Exit check** — No unclassified disagreements or unfixed confirmed compiler defects remain in the first batch. All promoted regressions pass. Every exception has a reproducer, rationale and condition for review.

## Phase 4 — Expand interactions and equivalence checks

- [ ] Add generics with overloads and conversions, enums with nested aggregates, and borrowing with mutation. Then add arithmetic boundaries, loop bounds, packages, threads and foreign calls. Use local package fixtures, controlled scheduling and deterministic host shims where applicable.
- [ ] Add paired programs that should behave identically under the spec. Start with renaming, independent declaration reordering, helper extraction, direct versus closure calls, equivalent append forms and serialization round trips.
- [ ] Document when each transformation is valid. Test a valid pair and a counterexample for each, including side effects or aliasing that would change the result. Compare each pair within every applicable configuration.

**Exit check** — Publish a feature-pair matrix with counts of executed, rejected, skipped and mismatching cases. Every new family has a reproducible example and every transformation has a test that prevents invalid use.

## Phase 5 — Integrate with CI

- [ ] Add a differential job to [compiler qualification](../.github/workflows/ci.yml) and a scheduled workflow. Preserve existing approval controls. Run fixed seeds on pull requests and rotate recorded seeds on longer runs.
- [ ] Measure the proposed budgets below against Phase 1 throughput. Tune concurrency, sharding and time limits before enabling required checks. Record actual program counts and elapsed time.
- [ ] Upload summaries, manifests and replayable failure bundles. Start in reporting mode. Verify a deliberately introduced mismatch fails the job and can be reproduced locally before requiring the pull-request check.

| Trigger | Proposed programs per run |
|---|---:|
| Pull request | 250 |
| Push to main | 2,000 |
| Nightly | 25,000 |
| Weekly | 100,000 |

**Exit check** — A clean run passes, a new reproducible disagreement fails, and an incomplete run is reported as incomplete. A documented exception applies only to its recorded case and behavior.

## Phase 6 — Target under-tested compiler paths

- [ ] Collect compiler branch coverage on a pinned corpus. Associate coverage with feature tags and retain small programs that reach previously untested paths.
- [ ] Compare coverage-guided and random generation using the same seeds, tools and wall-time budget. Track new branches, feature pairs, successful executions, distinct confirmed bugs and reduction time.
- [ ] Publish the comparison and retain unsuccessful experiments. Keep the simpler strategy unless guidance improves coverage or finds additional confirmed defects at the same cost.

**Exit check** — Record a reproducible comparison, the chosen generation strategy and the next set of untested interactions.
