# Contributing to Awiline

Awiline is experimental. Start with [development](docs/development.md), [architecture](docs/architecture.md), and [engineering rules](AGENTS.md).

Before substantial work, describe the concrete problem and a minimal reproduction in an issue. For a change, use a focused branch, preserve existing behavior and attribution, and submit a pull request with the problem, resulting behavior, validation commands, environment, and remaining failures. Read the current licensing status before contributing; no repository-wide license has been selected.

Use explicit development Wine prefixes. Do not commit game files, runtime binaries, populated prefixes, credentials, private reports, or proprietary vendor components. New dependencies require their source, version, and license. Source patches need a demonstrated source-level failure; prefer configuration fixes first.

Run applicable [checks](docs/testing.md) and `git diff --check`. State what you could not test. Compatibility reports need versioned evidence and actual gameplay observations; exit zero is insufficient. Redact personal paths, account information, and tokens from shared logs.

Do not rewrite history, change licensing, disable macOS security mechanisms, or introduce unrelated refactors in a presentation/documentation change.
