# Built-in exact profile slice — 2026-11-06

User decision: immutable built-in catalog, updated with the application. This
extends the one-baseline slice on `codex/auto-launch-doctor-audit`. Initial dirty
state and scoped originals were saved in
`.awiline-dev/doctor/catalog-stage-start-20261106/`; previous stage data remains.
No unrelated user changes, Wine source, security settings or dependency installs
were changed. No commit/push/merge or installed-app replacement was performed.

## Scope and decisions

`launcher/builtin-profiles.json` is a strict versioned data resource whose SHA256
is pinned in `launcher/profiles.py`. The existing bundle builder copies it before
signing. A helper inside `Contents/Resources` loads its adjacent resource only;
the development helper uses the code-owned checkout resource. There is no user,
community or remote catalog path setting. This pins data to existing code
integrity; it is not a separate cryptographic signature/key/update protocol.
Checkout-owned Python and Wine still prevent a claim of a self-contained signed
shipping product. Resource-routing tests use an uninstalled unsigned fixture.

The initial schema permits only `baseline_stdout`: exact entrypoint/arguments,
whole-folder content identity, a fixed supported runtime, exact host scope,
bounded process time, data-only stdout oracle, provenance and verification scope.
Unknown fields/kinds, commands, paths to arbitrary runtimes, empty stdout oracles
and traversal entrypoints are rejected. No download, script, installer, DLL
override, registry edit, provider, promotion or extra program run is available.
Editable personal profiles and an online signed update system were rejected for
this stage because they change the chosen trust/distribution boundary.

Whole-input identity includes directory membership, file bytes, size and mode;
application links/special files are refused. Runtime identity includes the full
3.2 GB build and resolved file-link payloads, including NLS source files. Directory
links are refused. Native dependency inspection must find no non-system roots
outside that build; system libraries are scoped by the exact host OS/build.
No raw host paths are published in the catalog's identity digests.

Runtime observations share a checked 60-second deadline between tree hashing and
native inspection, with 30,000 entries, 4 GiB resolved bytes and 128 native
binaries. Tool subprocess timeouts are clipped to the remaining budget. Blocked
OS filesystem reads cannot be preempted by these checks. Hashes are observations,
not an atomic filesystem transaction or a sandbox. No cache is treated as proof.

The resolver retrieves only an exact candidate. Before Wine execution the actual
prepared prefix copy, selected Wine path/build and host are checked; after
execution applicability is checked again. A failed/mismatched/uncertain guard
withholds the oracle and never triggers a second invocation. `verified_launch`
requires the current passing stdout oracle and both guards. It is not a gameplay,
graphics, input/audio, installer or security claim.

Profiles retain a verification timestamp and scope, evidence/source digests,
limitations and license status. Lookup reports observed evidence age. A timestamp
in the future yields `CLOCK_UNCERTAIN`; no arbitrary expiry interval or network
revocation-freshness promise has been invented.

## Initial entry and evidence

Revision **2026-11-06.1**, entry **awiline-hello-x64-20261106**, catalog SHA256:
`22bb794f77bfbe9a92edbb168bab5dc1237430d5bf42bbccb06f40c8c3d48f06`.

The retained harmless `hello.exe` was compiled from `tests/pe-smoke/hello.c` with
MinGW GCC **16.1.0**, using the exact commands already retained in the first
stage. A new explicit Doctor stdout-oracle execution passed before this entry
was added. Whole-input, full-runtime and host observations before/after matched.
Proof: `.awiline-dev/doctor/builtin-profile-proof-20261106/` contains command,
stdout/stderr, before/after identities, full Doctor report and published entry.
The entry's evidence digest points to that exact report. Binary timestamps mean
a fresh recompile is not automatically the same app build; use the retained
exact fixture for a positive match, rather than weakening matching by filename.

Host scope: **Mac14,2**, arm64, macOS **26.6.2 (25G83)**. Runtime:
**wine-11.0**, ID **wine-11.0-rosetta**; complete runtime tree digest:
`fb68fc19f005f107093a2e80781ccdbc80cd0bbd84b8ececdcb47cb11d790ace`.
The fixture source digest is
`25790f3b542fce2ab4ad49e6e296940ef073257e9901293ead511b725a12af56`.
Its repository license is not declared; this is recorded explicitly. No external
component or library dependency was added or distributed.

An initial ordinary CLI launch selected the profile and passed its current
oracle; measured total time was **45.0 seconds**, including complete runtime
observations/bootstrap. This is evidence against advertising this implementation
as a startup-speed optimization. The final post-review run is retained separately
in `.awiline-dev/doctor/builtin-profile-final-20261106/verification.json`.

## Implementation and review

New files: `launcher/profiles.py`, `launcher/builtin-profiles.json`,
`tests/scripts/test_builtin_profiles.py`, `tests/scripts/builtin_profile_smoke.py`,
this report and `docs/superpowers/plans/2026-11-06-builtin-profiles.md`.

Scoped edits: `launcher/baseline.py`, `launcher/product.py`, `doctor/engine.py`,
`doctor/benchmark.py` (optional dependency-inspection budget parameters),
`scripts/build-macos-app.sh`, `macos/AwilineModel.swift`, `AwilineTheme.swift`,
`LibraryViewModel.swift`, `GameDetailView.swift`, Swift model tests, README and
Doctor docs. Existing ordinary Doctor, registered bottle and Steam routes are
preserved; they are not retroactively declared verified profiles.

Tests were observed failing before implementation and before each review fix.
Independent review found: the actual selected Wine path was not initially bound
to the hashed build; inspection subprocess failures needed unknown fallback;
native inspection needed the shared observation budget. All three were fixed
with regressions and re-reviewed. Empty stdout-as-readiness was also refused.
Focused result: **21 profile tests passed**, prior baseline tests **10 passed**;
Swift model passed, complete Swift application linked, build safety **2 passed**.

Commands executed for this stage include:

```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_builtin_profiles.py'
python3 -B -m unittest discover -s tests/scripts -p 'test_baseline_launch.py'
python3 -B -m unittest discover -s tests/macos -p '*test.py'
swiftc -swift-version 5 -parse-as-library macos/AwilineModel.swift macos/AwilineCLI.swift tests/macos/AwilineModelTests.swift -o /tmp/awiline-builtin-profile-model-tests
/tmp/awiline-builtin-profile-model-tests
swiftc -swift-version 5 -parse-as-library -O -framework AppKit -framework SwiftUI -framework UniformTypeIdentifiers macos/AwilineModel.swift macos/AwilineCLI.swift macos/AwilineTheme.swift macos/LibraryViewModel.swift macos/GameDetailView.swift macos/EnvironmentsView.swift macos/ContentView.swift macos/AwilineApp.swift -o /tmp/awiline-builtin-profile-app
cmake --build /tmp/awiline-autolaunch-audit-build -j 4
python3 -B tests/scripts/builtin_profile_smoke.py --repository-root /Users/alibi/Documents/Awiline --cli /tmp/awiline-autolaunch-audit-build/awiline --output /Users/alibi/Documents/Awiline/.awiline-dev/doctor/builtin-profile-final-20261106
```

Interpreter **Python 3.9.6**, CMake **4.4.0**, AppleClang
**21.0.0.21000101**, Apple Swift **6.3.2** (language mode 5). CMake version of
Awiline is **0.0.3**; bundle source version **0.1.0 (1)**. Compiler/runtime versions
above were actually queried in this work, not inferred as latest upstream.

Remaining boundaries: only one harmless console fixture is profiled; no real game
profile, generic readiness oracle, installer reconciliation or directory picker.
No live GUI/TCC/shipping-bundle execution was verified. Full runtime scans are
costly and not a fast path. Runtime/client code integrity and signed distribution
still need their own verification. Existing Wine startup/FIXME diagnostics and
the previously reproduced Steam full-suite failure are not claimed fixed.

## Final post-review results

All six cases in `tests/scripts/builtin_profile_smoke.py` completed on the final
implementation. No source changes followed this runtime verification.

| Case | CLI exit | Result | Total seconds |
| --- | --- | --- | --- |
| Exact profile | 0 | `verified_launch`, fresh oracle PASS, both guards MATCHED | 46.844 |
| Added harmless sibling file | 0 | `launch_unverified`, no exact match | 23.743 |
| Different literal arguments | 0 | `launch_unverified`, no exact match | 30.394 |
| Missing adjacent catalog | 0 | `launch_unverified`, catalog UNAVAILABLE | 24.716 |
| Tampered adjacent catalog | 0 | `launch_unverified`, catalog UNAVAILABLE | 27.655 |
| Cancellation during lookup | 130 | `cancelled` | 0.334 |

Every executed diagnostic had no candidates/retries/selection and complete
prefix-scoped cleanup with no remaining observed processes. Original fixture
identity and the previous positive report hash were unchanged. The prepared
source set, exact runtime and host were rechecked for the positive case. Missing
and tampered resources were tested with a copied own CLI helper in an unsigned,
uninstalled resource fixture; no real app installation/resource was overwritten.

The retained reports' hashes of `doctor/engine.py`, `launcher/profiles.py` and
`launcher/builtin-profiles.json` were checked against the final files.
`source-sha256.json` covers remaining implementation/tests/build/UI source;
`repository-check.json` verifies expected output binaries and source-status delta.
All original changed paths remain; new status paths are only the documented
catalog, resolver, tests, plan/report and optional-budget change. `git diff
--check` passed. These are scoped checks, not a full-host filesystem inventory.

Final aggregate commands:

```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py'
ctest --test-dir /tmp/awiline-autolaunch-audit-build --output-on-failure
```

Python: **343/344 passed**, same pre-existing
`test_game_failure_is_handled_while_health_publication_is_slow` failure,
`[True] != [False]`; **not fixed**. CTest: **1/1 passed**. Exact commands, durations,
exit codes and output are in `checks.json`, `check-0.log`, `check-1.log` beside
runtime evidence. No green-suite/merge-ready/complete-product claim is made.

`wine-diagnostics.json` retains all observed error/warning/FIXME lines and counts
from these runs. They include missing Vulkan support, Wine Bluetooth/driver and
initialization/setup diagnostics; none is claimed fixed by the catalog. Prior
runtime evidence and scoped dirty-source backups remain in their original owned
development directories. The work is left uncommitted for review.
