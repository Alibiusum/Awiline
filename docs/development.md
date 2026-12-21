# Development

Follow [installation](installation.md) for the CLI build and runtime prerequisites. All development state belongs under `.awiline-dev`; never use the default Wine prefix. See [AGENTS.md](../AGENTS.md) for engineering rules.

| Directory | Purpose |
| --- | --- |
| `macos/` | Native SwiftUI application and library models |
| `src/` | C++ CLI, process handling, bottle and runtime control |
| `launcher/` | Product launch policy, library, profiles, Steam integration, promotion |
| `doctor/` | Common diagnostic engine, providers, manifests, evidence contracts |
| `scripts/` | CLI bridges, runtime/app builders, bounded smoke helpers |
| `tests/` | C++, Swift, Python, shell, and Windows test fixtures |
| `docs/research/` | Historical experiments, including unsuccessful results |

## Validation workflow

Run the commands in [testing](testing.md), inspect `git diff --check`, and confirm that only intentional files are staged. A Python regression run can take several minutes and can exercise local process cleanup. Game and graphics integration tests require the documented runtime assets and a visible desktop; do not equate unit-test success with integration readiness.

Keep changes minimal and reversible. Prefer configuration repairs over Wine patches, retain the original environment, and investigate with a scratch bottle. Do not add third-party dependencies without source and license records. Preserve failed results and attribution.

## Branch migration review

At review, GitHub's live default was `codex/auto-launch-doctor-audit` at `3145345`; `origin/main` was six commits behind and an ancestor. Local `main` was older still. Other branches include separate graphics and standalone-app work and must be reviewed independently; the default branch cannot be described as globally newest or stable from ancestry alone.

Safe migration: review and merge this documentation PR first; open a separate PR from the then-current default to `main`, inspect its complete source diff and CI results, and merge without rewriting history. Only then change the default to `main` with maintainer confirmation. Preserve all feature branches. The initial presentation review did not merge PRs or change the default branch. The authorized follow-up integrates the standalone branch history and permits merge and default-branch migration after successful checks. Re-fetch and recheck ancestry immediately before migration.

## Repository hygiene review

The ignore rules now cover local agent/browser settings and unpublished `output/` and `tmp/` workspaces. Already tracked presentation and website build artifacts remain tracked; no user files or historical evidence were deleted. The follow-up [privacy audit](privacy-audit.md) sanitizes personal paths in research, compatibility and legacy guides; synthetic test paths remain intentionally controlled fixtures. They identify machine-specific evidence and should be reviewed before broader reuse. New public setup commands use repository-relative paths.

A bounded scan of tracked files smaller than 5 MB found no matches for private-key headers, GitHub token patterns, or AWS access-key patterns. This is not a complete secret audit; archives, Git history, and other credential formats were not exhaustively scanned. Historical research ZIPs and internal presentation notes remain unchanged and need a separate privacy/editorial review.
