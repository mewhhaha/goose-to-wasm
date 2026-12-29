# Source and output contracts

From the repository root, with a C compiler and Node installed:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/bootstrap.py --verify
.venv/bin/python tests/conformance.py --compiler build/bin/goosew \
  --output-dir build/conformance --known-gaps tests/conformance/known-gaps.json
```

Use a new output directory. The [manifest](conformance/cases.json) freezes the sources, inputs, output, exit statuses and failure phases. `--known-gaps` requires the observed failures to match the recorded gaps for the selected rows. Type errors must parse successfully. The suite runs only the compiler under test.

Use `--filter corpus/`, `--levels 0`, `--targets native`, `--engine v8` or `--frontend-only` for focused runs. `--jobs N` sets concurrency. Every case runs in a fresh process. The sort fixture gets 30 seconds. After the other workers finish, a timeout retries that execution once using the same module, input and limit. Cases that access files run once. Both attempts appear in the report. Wasmtime is the default Wasm engine. With `--wasm-memory64 --targets wasm-direct`, use [the memory64 gaps](conformance/known-gaps-memory64.json). Memory64 uses the [release Rust host](../host/rust/README.md) when built and falls back to Python. Select the reference with `--python-host` or another executable with `--host`.

`--native-cache DIR` reuses successful GCC builds keyed by tool, flags and direct inputs. Cases with `native_sources` rebuild because their transitive headers are untracked. `--native-units N` builds program units beside a reusable runtime unit. `--prune-native-cache` removes entries the run did not use.

## Upstream reports

The [regression tracker](../docs/UPSTREAM_FIXES.md) links upstream issues and fixes to individual test programs. Run `.venv/bin/python -m unittest tests.test_upstream_fixes` after bootstrapping. The four-binding parse error runs with the conformance manifest.

## Specification coverage

The [Goose specification map](../docs/SPEC_COVERAGE.md) links each rule group to its pinned lines and gives exact case IDs. To inspect an upstream test, look up its `source` in [cases.json](conformance/cases.json) and read the path after `upstream:` from the archive. For example, the following commands show a test of left-to-right evaluation and run its contracts.

```sh
tar -xOzf tests/conformance/upstream.tar.gz test/codegen/evaluation_order.goose
.venv/bin/python tests/conformance.py --compiler build/bin/goosew \
  --filter upstream/codegen/evaluation_order --output-dir build/spec-evaluation-order
```

Edit the Markdown table directly when adding evidence. Run `python3 tests/test_spec_coverage.py` to check the ranges, case IDs, test methods, target and rejection labels, known failures and chapter totals offline. When updating the upstream pin, review changed wording and update the normative ranges in the test. The reviewed `docs/goose_spec.md` at `052dc6ff` has SHA-256 `81e52c462b13b679a3405af126b3b7207442f1b3f0c081d824fda1b2728e6e5c`.

The [differential testing checklist](../docs/DIFFERENTIAL_TESTING.md) tracks live comparisons with upstream Goose, generated programs and promotion of minimized failures into frozen contracts.

## Smaller checkouts

Qualification skips historical result payloads. To use the same source tree locally, start a fresh checkout with a blob filter so Git can skip downloading the excluded files.

```sh
git clone --filter=blob:none --no-checkout https://github.com/mewhhaha/goose-to-wasm.git
cd goose-to-wasm
git sparse-checkout set --no-cone '/*' '!/bench/results/' '!/selfhost/results/'
git checkout
```

The [archive index](../bench/ARCHIVE.md) stays available. Run `git sparse-checkout disable` to fetch the full tree before reproducing archived experiments or building charts.

## Qualifying a change

```sh
.venv/bin/python scripts/qualify.py --output-dir build/qualify-1 \
  --baseline build/baselines/goose-previous
```

This verifies bootstrap, runs the default and memory64 contracts, checks the native runtime and runs unit tests. The split native pass runs when native code generation, `native/` or the runner differ from `--since` (default `origin/main`). Use `--units-pass always` to force it. The bootstrap and native build caches live under `build/qualify-cache`.

When supplied, `--baseline` compares output against an executable built from the previous sources. Require an empty `differing` array in `equivalence/report.json` for a performance change. The qualification exit status does not judge equivalence differences. For a quick local comparison, pass `--filter tests/fixtures/enum_equality.goose` to `tests/output_equivalence.py`. The runner still checks the archive digest and only unpacks upstream sources when selected. A `DIFFERS` line lists the changed fields and any differing artifacts relative to the output directory. Use a full unfiltered run for qualification.

For lifetime optimizations, compare analysis state too. Apply [the logical fingerprint helper](../bench/results/2026-11-17/lifetime-compact-reads/tools/logicalfp.py) to separate baseline and candidate source copies, then check the same inputs. Use `fingerprint` for pass boundaries and `fpframes` for samples every 2,000 frames. Set `LIFE_CONCRETE_FRAMES` in the copies to exercise early class behavior. When a change reuses tuple slots or skips a discovery pass, use the [structural fingerprint helper](../bench/results/2026-11-19/lifetime-store-delivery/README.md#reproducing-the-checks) to compare tuple contents, common pass boundaries, final validation and exported provenance.

`summary.json` records stage results. Contract reports record exact commands, observations and input hashes. `GOOSE_COMPILER` selects the compiler for unit tests that launch it.
