# Testing and validation

## Review environment and fresh results

Repository presentation review on macOS 26.6.2 (25G83), arm64. Tools: Apple Clang 21.0.0 (`clang-2100.1.1.101`), CMake 4.4.0, Apple Swift 6.3.3, Python 3.9.6, Pillow 11.3.0, NumPy 2.0.2. CLI reports `Awiline 0.0.3-dev`; the existing app plist declares 0.1.0. These are distinct component versions, not a released product version.

| Check | Fresh result | Scope |
| --- | --- | --- |
| CMake configure/build | Passed | C++ CLI, core, process probe, test executable |
| CTest | 1/1 passed | One registered executable aggregating 14 C++ test groups; not one individual assertion |
| Python script discovery | 345 tests; 344 passed, 1 failed | Includes pre-existing local Steam edits; failure below |
| Swift model/CLI bridge | Passed | Executable prints `AwilineModelTests: PASS` |
| SwiftUI source typecheck | Passed | All `macos/*.swift`, Swift 5 language mode |
| App-builder safety checks | 2 tests passed | Safety regression checks, not a newly signed bundle |
| CLI version and environment doctor | Passed | Existing Wine reports `wine-11.0`; x86_64 runtime launched on arm64 through Rosetta |
| Native application inspection | Observed | Existing running bundle; three real screenshots captured |

The full Python run failed at `SteamEnvironmentTests.test_game_failure_is_handled_while_health_publication_is_slow`: the observed process-alive state was true rather than false. Both the Steam implementation and its test file already had local edits before this review. They were preserved and excluded from the documentation commits. This review does not attribute the failure to those edits or claim the whole suite passes.

The first Swift model compile omitted `AwilineCLI.swift` and failed with missing types; the corrected command below includes the bridge and passed. No source workaround was applied.

## Reproduce the checks

```sh
cmake -S . -B .awiline-dev/build/public-review -DCMAKE_BUILD_TYPE=Debug
cmake --build .awiline-dev/build/public-review -j 4
ctest --test-dir .awiline-dev/build/public-review --output-on-failure
python3 -m unittest discover -s tests/scripts -p 'test_*.py'
swiftc -swift-version 5 -parse-as-library -typecheck macos/*.swift
swiftc -swift-version 5 -parse-as-library macos/AwilineModel.swift macos/AwilineCLI.swift tests/macos/AwilineModelTests.swift -o .awiline-dev/build/public-review/model-tests
.awiline-dev/build/public-review/model-tests
python3 tests/macos/build_macos_app_safety_test.py
.awiline-dev/build/public-review/awiline --version
.awiline-dev/build/public-review/awiline doctor
python3 scripts/check-public-docs.py
git diff --check
```

Python image-based tests require Pillow and NumPy. Their upstream sources/licenses are [Pillow](https://github.com/python-pillow/Pillow) (HPND) and [NumPy](https://github.com/numpy/numpy) (BSD-3-Clause). They were already installed; this review adds no application dependency. Full game/graphics tests additionally require runtime assets, valid software installations, and a visible desktop.

## Reproducible engineering inventory

- **1 built-in exact fixture profile**, counted from `launcher/builtin-profiles.json`; **0 built-in game profiles**. Doctor runtime/provider manifests are different entities.
- **2 recorded PE architectures:** i386/PE32 and x86_64/PE32+, supported by [historical PE smoke evidence](A2_PE_SMOKE.md).
- **2 tracked patch files:** `git ls-files '*.patch'`. One is an attributed public Rosetta thunk patch, one a pointer API patch. The MoltenVK workflow applies a separate shader workaround inline.
- **2 titles with explicit gameplay confirmation in the indexed reports:** TrackMania and One-armed cook. These are historical scoped confirmations, not freshly replayed games or universally supported titles.
- **345 Python tests executed in this working tree**, with the failure above. The count can change with local edits; reproduce it with unittest discovery. C++ groups and Swift checks use different counting units and are not added to it.

No FPS benchmark is published here. Historical fixed-scene graphics experiments, calibration images, and their limits remain in [Doctor v2 research](research/AWILINE_DOCTOR_V2_GRAPHICS.md). A frame-count smoke test is not a performance comparison.

## CI scope

[Source checks](../.github/workflows/ci.yml) build/test C++, typecheck SwiftUI, run Swift model checks, run selected dependency-free Python launch/profile regressions, and validate links/images in the public guides. It deliberately does not claim full Python coverage, signing, Wine execution, or game compatibility. The existing manual MoltenVK build workflow is preserved.

The documentation checker validates file targets, PNG headers/dimensions and JPEG boundary markers, and code-fence balance. It does not validate external URLs, Markdown heading anchors, or Mermaid syntax. Mermaid parsing and GitHub visual review are separate review tasks. Historical research paths are retained rather than mass-rewritten; some refer to unavailable local artifacts.

The selected CI Python suites passed locally: built-in profiles 21 tests, baseline launch 10, and product launch 44. They do not include the full-suite Steam failure. Screenshot files were also decoded and verified with Pillow (JPEG, 1762 × 1726 each).

Both inline architecture diagrams parsed successfully with Mermaid 13.0.0. Mermaid and jsdom 31.3.0 were installed only under ignored `.awiline-dev/public-doc-tools` for validation, with install scripts disabled. Sources/licenses: [Mermaid](https://github.com/mermaid-js/mermaid) (MIT), [jsdom](https://github.com/jsdom/jsdom) (MIT). They are not application dependencies.

## Follow-up verification

The standalone implementation history has been integrated. Fresh full discovery passed **399 tests** after fixing leaked CLI signal handlers. Both CLI entry points now restore the caller's SIGINT/SIGTERM dispositions in a finally block. Two new regression tests first failed, then passed; the original slow-health failure assertion is unchanged. The original failure was caused by cancellation leaving SIGTERM ignored across in-process invocations, inherited by later child processes.

C++ build/CTest, SwiftUI typecheck, Swift model/CLI checks, standalone Swift checks and builder safety checks were rerun. CI now installs the already-used Pillow/NumPy test dependencies with explicit versions and runs full Python discovery on Python 3.11 rather than only the selected launch suites. Prior tables are historical observations from the initial review. See [privacy sanitization](privacy-audit.md) and [alpha readiness](alpha-readiness.md).

The first expanded PR CI exposed a separate timer-sensitive workload test: one runner completed only 916 scheduled writes before the 16.5-second deadline. Its child now runs for both the existing health-overlap interval and at least 2000 writes, preserving the >1000-write assertion and <200 ms maximum-write-latency assertion. The slow-health regression named in the original report is unchanged. The failed CI run is retained in GitHub history.
