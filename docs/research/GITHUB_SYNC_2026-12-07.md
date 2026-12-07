# GitHub source synchronization — 2026-12-07

The local application, launcher, tests, research notes, brand assets, landing
page, and project presentation are included in `codex/auto-launch-doctor-audit`.
The landing page is stored as ordinary files, so a clone does not require a
separate unconfigured submodule. Its local repository metadata is preserved.

Local build workspaces, hosting outputs/configuration, caches, and the unrelated
PDF under `output/pdf/` are excluded. No runtime dependencies were added or
copied into the repository. Brand asset provenance remains alongside the assets.

## Verification

- C++ Debug build and CTest: passed (1/1 CTest entry).
- Compiled CLI: `--help` and `--version` ran successfully.
- Swift model tests: `AwilineModelTests: PASS`.
- Optimized macOS application executable: compiled successfully.
- Python macOS tests: passed (2 tests).
- Landing-page JavaScript syntax: passed. Local HTTP requests for the page,
  JavaScript, CSS, and both image assets returned HTTP 200 with nonempty bodies.
- Staged content: checked for whitespace errors, oversized files, and common
  private-key/token patterns; no findings. This is a limited pattern scan.

The complete Python suite is **not passing**. Its first run completed 344 tests
with one failure:
`test_steam_environment.SteamEnvironmentTests.test_game_failure_is_handled_while_health_publication_is_slow`.
The assertion expected `[False]` but observed `[True]` for whether the game child
was still alive during delayed health publication. The individual test passed
when rerun, and all 28 tests in its module passed separately. A second full run
also completed 344 tests with the same single failure. The cause is unresolved;
the working branch is published for preservation, without promoting it to main.

No Windows-game compatibility, Wine runtime launch, signed app packaging, or
interactive macOS UI validation was performed during this synchronization.

## Versions

- Awiline CLI: `0.0.3-dev`.
- Git: `2.50.1 (Apple Git-155)`.
- Python: `3.9.6`.
- CMake: `4.4.0`.
- Apple clang: `21.0.0 (clang-2100.1.1.101)`.
- Apple Swift: `6.3.2 (swiftlang-6.3.2.1.108 clang-2100.1.1.101)`.
- Node.js: `v26.0.0`.

## Commands

Executed from the repository root, with build outputs outside the repository:

```sh
git fetch origin
git diff --cached --check
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py'
PYTHONPATH=tests/scripts python3 -B -m unittest test_steam_environment.SteamEnvironmentTests.test_game_failure_is_handled_while_health_publication_is_slow -v
PYTHONPATH=tests/scripts python3 -B -m unittest test_steam_environment -v
python3 -B -m unittest discover -s tests/macos -p '*test.py'
cmake -S . -B /tmp/awiline-github-sync-20261207 -DCMAKE_BUILD_TYPE=Debug
cmake --build /tmp/awiline-github-sync-20261207 -j 4
ctest --test-dir /tmp/awiline-github-sync-20261207 --output-on-failure
swiftc -swift-version 5 -parse-as-library macos/AwilineModel.swift macos/AwilineCLI.swift tests/macos/AwilineModelTests.swift -o /tmp/awiline-github-sync-model-tests
/tmp/awiline-github-sync-model-tests
swiftc -swift-version 5 -parse-as-library -O -framework AppKit -framework SwiftUI -framework UniformTypeIdentifiers macos/AwilineModel.swift macos/AwilineCLI.swift macos/AwilineTheme.swift macos/LibraryViewModel.swift macos/GameDetailView.swift macos/EnvironmentsView.swift macos/ContentView.swift macos/AwilineApp.swift -o /tmp/awiline-github-sync-app
/tmp/awiline-github-sync-20261207/awiline --help
/tmp/awiline-github-sync-20261207/awiline --version
node --check website-awiline-landing/dist/app.js
```

Additional local Python checks served the landing page over loopback HTTP,
scanned staged blobs, and verified staged paths and file sizes. Git staging
included nine explicit landing-page blobs through `git hash-object -w` and
`git update-index --add --cacheinfo`, preserving its nested `.git` directory.
