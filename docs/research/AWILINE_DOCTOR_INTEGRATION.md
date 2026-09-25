# Doctor subsystem integration — 2026-09-25

Scope: promote the existing three Doctor mechanisms into a bounded Awiline
subsystem, preserve the ordinary product path, and prepare an honest held-out
harness. This is engineering integration; no new failure class or general
compatibility claim is introduced. The research verdict remains **PROMISING
EVIDENCE**. A held-out benchmark has **not** been run.

## Architecture and shipped entry points

See [Doctor guide](../DOCTOR.md) for the CLI, shared dataclasses, schemas,
isolation, comparison rules and benchmark protocol. `awiline doctor <exe>`
creates a baseline and eligible isolated retries, persists `report.json`, and
returns one of the six requested outcomes. UNKNOWN has no guessed fix.

The C++ bridge uses literal arguments and a controlled environment. Bare Doctor
remains the old health check. The ordinary `RunWindowsProgram` function is byte
identical to base commit `7ba5a00`; GUI, bottle and runtime sources are unchanged.
The process runner has two optional Doctor settings: 30-second cancellation
grace and SIGTERM handling. Their defaults preserve the ordinary path.

The built CLI was copied into the existing app bundle with the old CLI backed up
at `.awiline-dev/backups/doctor-integration-cli/awiline`. The bundle was ad-hoc
re-signed and its signature verified. No GUI source or UI flow changed. Signing
changed the GUI executable's signature bytes; the GUI was not rebuilt.

Research scripts remain usable. v0 and v2 are byte unchanged. The only v1 change
accepts `wineserver -k` status 1 for an already-stopped prefix and still requires
`-w` status 0, matching the existing v2 rule. PE analysis, dependency closure,
classification and ranking are unchanged. Original v0–v2 evidence was retained.

## Runtime regressions

Final results and command arrays are recorded in
`doctor-integration-evidence.json` and the local `.awiline-dev/doctor-integration/`.
All diagnostics ran in cloned/temporary bottles with explicit WINEPREFIX.

| Regression | Expected evidence | Required result |
| --- | --- | --- |
| v0 / TrackMania Nations Forever | GDI/text crash on baseline; font-capable runtime removes it | TEXT_FONT → PROGRESSED, source unchanged |
| v1 / GNU sed 4.2.1 | Missing libintl3.dll/regex2.dll; complete iconv/intl/regex provider closure | Exact registered stdout + healthy exit → VERIFIED_SUCCESS, source unchanged |
| v2 / Microsoft D3D9 tutorial scene | Baseline output score below frozen threshold | GRAPHICS_OUTPUT → VERIFIED_SUCCESS, source unchanged |

Reference v2 measurements repeated through both entry points:

| Backend | Render score |
| --- | ---: |
| WineD3D OpenGL | 0.92974031 |
| D9VK / Vulkan | 0.99766381 |
| WineD3D Vulkan | 0.99677084 |

Threshold 0.98; progress delta 0.02; allowed within-run spread 0.01; three
captures, minimum 60 presented frames. Highest measured successful candidate is
D9VK. This verifies the registered fixed scene, not arbitrary gameplay.

The preserved v0 entry point returned PROGRESSED. The preserved v1 entry point
returned compatibility PROGRESSED; a separate exact-byte check passed. Its legacy
functional field remains UNVERIFIED by design; the unified oracle supplies
VERIFIED_SUCCESS. The preserved v2 entry point returned FUNCTIONAL_SUCCESS.

Additional runtime controls:

- A repaired sed invocation **without an oracle** returned UNKNOWN, selected no
  candidate and performed no retry.
- A standalone sed EXE outside any prefix was staged in a new temporary seed;
  its missing-DLL blocker was removed and it returned PROGRESSED without an oracle.
- Direct SIGTERM during a real graphics baseline returned CLI status 143,
  persisted UNKNOWN/cancellation evidence, preserved the original seed and left
  no running prefix server (`wineserver -w` completed in 0.021 seconds).
- Ordinary CTest and packaged TrackMania preflight passed. Preflight verified the
  working runtime/game hashes, Rosetta, bottle readiness and runtime binding.
  A new interactive race was not requested for this integration; prior user
  gameplay confirmation is not relabeled as a fresh automated gameplay test.

## Failures encountered and retained

1. The first legacy v0 invocation supplied a relative output path, producing a
   relative WINEPREFIX for its version probe. Wine rejected it before EXE launch.
   The corrected invocation used absolute paths and passed.
2. The first freeze parser treated a universal Mach-O architecture header as a
   dependency path. The parser now accepts only dependency lines; actual freeze
   and verification succeeded.
3. The first direct-SIGTERM control exposed the C++ parent's SIGINT-only handler.
   The child completed independently. Doctor-only SIGTERM handling corrected it;
   the real cancellation retry passed.
4. A final v0 pass hit v1's strict cleanup check when `-k` returned 1. The report
   conservatively remained incomplete/UNKNOWN and the source remained unchanged.
   The v1 correction is the same acceptance rule already present in v2; mandatory
   `-w` failures are still surfaced. Failed attempt `v0-final` is retained.
5. A graphics retry with hidden/off-Space windows returned UNKNOWN, selected no
   candidate and retained capture errors. After restoring the visible desktop,
   the final graphics check was repeated without changing Doctor or thresholds.
6. Independent review found and fixed equal-outcome graphics selection, inferred
   input/metadata sealing, host-link traversal during registration, output/input
   overlap, architecture filtering and benchmark cancellation dispatch. These
   have focused regression tests. Final review found no actionable issues.

These failed attempts are not counted as successful repetitions. Wine logs retain
existing setup/driver/Vulkan warnings from these local builds; v0 bounded runs
remain unverified, and graphics results are limited to their declared oracle.

## Versions and provenance

- Awiline CLI 0.0.3-dev; the integration code is identified by the Git commit and
  complete source hashes in reports/benchmark lock.
- macOS 26.6.2 (25G83), Apple M2 / arm64, Rosetta 2.
- Wine 11.0: `wine-11.0-rosetta`, `wine-11.0-freetype`,
  `wine-11.0-ft-vulkan`; SHA256 identities are in machine evidence.
- FreeType 2.14.3; MoltenVK 1.4.2; D9VK 1.10.3-20230507-async from the previously
  verified public bundle. Wine LGPL-2.1-or-later, FreeType License,
  MoltenVK Apache-2.0, D9VK Zlib. No proprietary CrossOver components were used.
- Python 3.9.6, Pillow 11.3.0 (MIT-CMU), numpy 2.0.2 (BSD-3-Clause plus bundled
  notices); these dependencies were already installed for v2.
- CMake/CTest 4.4.0; Apple Clang 21.0.0; Swift 6.3.2.

No dependency was added or downloaded. Existing dependency source/license fields
are preserved in provider and graphics manifests. Exact version-command output
is retained in `.awiline-dev/doctor-integration/versions.json`.

## Commands and tests

```sh
cmake --build .awiline-dev/build/awiline-mvp
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py' -v
WINEPREFIX="$PWD/.awiline-dev/doctor-integration/preflight-version-prefix" \
  scripts/trackmania-preflight.sh
```

Full literal runtime commands are saved as JSON argument arrays in machine
evidence. Reproduce each with the same seeds, catalog, oracle and timeout, but
choose a fresh output directory. Evidence directories are never overwritten.
Use the supplied command arrays to avoid shell quoting changes.

Final verification: **62 Python tests passed; CTest 1/1 passed; TrackMania
preflight passed**. All three final integrated regressions passed and reported
unchanged source fingerprints.

The Python suite covers model/oracle gates, UNKNOWN no-retry, isolation and host
links, provider/graphics mechanisms, source/environment changes, candidate
architecture, score selection, frozen input drift, output boundaries, timeout
regression and stopped-server cleanup. CTest includes literal CLI argument
forwarding, missing entry points, default versus Doctor cancellation behavior,
real delayed cleanup and signal-handler restoration.

## Benchmark readiness

The harness implements `freeze`, `verify`, `register`, `run`. Integrity tests
use controlled unit fixtures. A real freeze/verify smoke launched zero Windows
programs; after later Doctor edits, the old lock correctly refused verification
with `Doctor source set changed`. A fresh final lock is generated after the
integration commit. Registering an already-known regression fixture only checks
registration; it is explicitly not a held-out cohort and is not executed.

Before an actual blind study, freeze all of:

1. Doctor source set, Git revision, CLI binary and Python/capture dependencies.
2. Runtime builds and external native libraries, runtime/provider/graphics
   manifests and payload hashes, availability declarations and candidate budgets.
3. Outcome rules, timeouts, render thresholds, normalization and capture protocol.
4. Host OS/build/architecture and controlled environment; establish visible
   desktop and capture permissions before any graphics case.
5. Held-out sampling/exclusion protocol, program versions and complete inputs,
   baseline policy, independently defined oracles, outcome criteria and repeats.
6. Lock and registration SHA256 seals saved independently, before the first run.

A changed evaluator or candidate pool requires a new study. The harness stops on
such drift and retains failures. It does not freeze external network services or
turn a cloned bottle into a security sandbox. UNKNOWN results must remain in the
denominator. A broad graphics benchmark needs eligible independently specified
oracles; uninstrumented programs may legitimately remain UNKNOWN.
