# AGENTS.md

## Agent skills

### Issue tracker

Issues live in GitHub Issues on `azaria-molla/Airline-Operations-Intelligence-Platform`; use the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Agent roles

Two AI agents and one human share this repo. Each lane is distinct; no agent self-merges.

**Claude** — primary feature development. Drives `/tdd` red-green-refactor per ticket, writes the production code and the minimum-sufficient tests to prove correctness. Opens the PR and writes its body via the `/pr` skill. Addresses Codex review comments in the same PR thread.

**Codex** — independent code review on every PR, CI pipeline authorship and maintenance (see `docs/agents/issue-tracker.md` and the CI workflow under `.github/workflows/`), expansion of test coverage beyond the minimum Claude writes, and dependency updates. Codex does not implement feature tickets.

**Human (repo owner)** — final merge approval. Scope, priority, and architectural decisions. Merges only when both CI is green and Codex has approved the review.

**Merge rule.** `main` requires: CI green **and** Codex approval **and** human merge. No AI agent merges its own work. `main` must remain runnable as a local demo at every commit (`docker compose up` → working MVP).
