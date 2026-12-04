# Project workflow

- Use plain upstream Goose as the language reference. Follow the [compatibility tracker](docs/FEATURES.md#squid-lang-compatibility) before tuning `squid-lang`. Keep the sibling checkout read-only and measure frozen inputs.
- [Qualify changes](tests/README.md#qualifying-a-change). Measure compiler and runtime changes. Pin sources, tools, workloads and engines. Label separate reference runs and preserve rejected experiments. Keep README benchmark text and charts in step with the dated evidence.
- Keep `build/` and other build output directories tidy. Remove superseded binaries, Wasm files, and disposable build output after verification to free disk space. Keep artifacts required for active work or benchmark baselines.
- Push each batch to `origin/main` as soon as it qualifies and verify the remote commit.

## Agent credit

- End each AI-assisted commit message with an `AI-Contributor` trailer for every agent that materially contributed, including delegated agents and reviewers. Record the harness, agent, model when available, and role. Use the identifiers reported by the session and use `unknown` for fields the session does not expose.
- Keep the human author and any existing credit. Add the standard `Co-authored-by` trailer for each co-author with an established Git identity.

```text
AI-Contributor: harness=Codex | agent=Codex | model=GPT-6 | role=implementation and verification
AI-Contributor: harness=Antigravity | agent=Neon | model=Gemini | role=review
```
