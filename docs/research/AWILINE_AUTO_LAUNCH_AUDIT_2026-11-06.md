# Auto-Launch audit and first slice — 2026-11-06

Baseline: `48d8051` plus the user's existing working-tree changes. Original
branch: `codex/canonical-launch-tcc-fix`; working branch:
`codex/auto-launch-doctor-audit`. Existing changes were retained, not committed,
reverted or replaced. A binary diff and initial status were retained locally.

## Component map and requirement status

| Component / requirement | State | Evidence / boundary |
| --- | --- | --- |
| EXE selection and library | Partial | `macos/LibraryViewModel.swift:chooseGame`, `AwilineModel.swift:GameEntry`; picker accepts EXE, not directories; extension is not a role classifier |
| Product routing | Implemented, limited | `src/cli/cli.cpp:RunRegisteredProduct`, `launcher/product.py`, `launcher/steam_environment.py`; separate ordinary/Steam paths |
| Explicit prefix | Implemented on inspected execution paths | `src/launcher/launch_plan.cpp`, `doctor/isolation.py`, legacy `isolated_env`; runtime records retain actual environment |
| Exact verified application profiles | Absent from inspected product resolver | `ResolveRegisteredLaunch` matches source pathname and receipts, not an exact application/runtime/host evidence tuple; registration is not compatibility proof |
| Bounded Doctor process execution | Implemented | `doctor/engine.py:run_program`, `doctor/manifests.py`; default 24 s, maximum 120 s for ordinary process execution; bootstrap and cleanup have separate bounds |
| End-to-end resource budget | Partial | Execution/candidate/log bounds exist; no claim of a single wall-clock bound for all filesystem/bootstrap work |
| Typed candidate providers | Implemented, limited | `doctor/managed.py`, `graphics_provider.py`, `manifests.py`, `launcher/promotion.py`; provider hash checks are not application compatibility profiles |
| Oracle and uncertainty | Partial across layers | `doctor/models.py` requires an oracle; product/native paths and `LibraryViewModel.launch` can report `launched` from process state/exit code |
| Separate diagnosis and repair | Partial | Doctor clones experiments; product launch can call Doctor and promote a result automatically; graphics confirmation is a separate path |
| Prefix generations and user data | Partial | `launcher/promotion.py` preserves rollback bottle; this does not prove rollback of external installer effects |
| Installer/launcher/game/updater classification | Absent from generic intake | PE architecture/CLR/import analysis exists; role cannot be inferred from filename/subsystem alone |
| Offline deterministic operation | Available for tested baseline | Audit used a one-runtime local catalog, no provider payload/download or model |
| Publisher/community/local trust separation | Not implemented as an application profile catalog | No new trust policy selected |
| Distribution, notarization, permissions, arbitrary-game readiness | Unknown in this audit | Swift linked; no signed shipping bundle or GUI interaction was tested |

The two research drafts were treated as alternatives. Relevant sections reviewed
include routing/components, recipe schema alternatives, readiness, H10/H18/H24/
H29/H35/H38/H40/H42/H45/H48/H62/H73/H74/H77–79/H83/H87, and the explicit
anti-patterns. Their external platform claims were not revalidated here and are
not implementation facts. The drafts total 838,206 bytes; this is a focused
repository audit, not validation of every research hypothesis/source.

Documentation drift: `docs/DOCTOR.md` describes an older three-class/no-provider
phase. Current `doctor/models.py:SUPPORTED_FAILURES` includes seven classes, and
the default catalog names managed/graphics providers. Current implementation,
not the older prose, was used to assess this slice.

## Decision record

On 2026-11-06 the user explicitly selected **one baseline, no automatic fixes**
for an unknown EXE. Alternatives presented:

1. One bounded baseline: fewer unverified actions; no compatibility guarantee.
2. Existing candidate/retry/promotion pipeline: reuses more code, but can execute
   an unknown installer repeatedly before its role has been established.
3. Exact profile catalog first: requires separate decisions on scope, evidence,
   provenance and trust policy. Deferred; no speculative production schema.

The first option is selected. Existing registered bottle/Steam routes are kept
as existing routes, not renamed as verified profiles. No Wine patches, model,
network catalog, new dependency or host permission change is needed.

## Approved first slice and acceptance criteria

New, unregistered, self-contained EXE selection uses the existing Doctor with an
explicit baseline-only mode. One selected program invocation, no candidate
discovery, provider installation, download, promotion or persistent bottle
registration. Companion files are copied from a dedicated bounded folder; links
and special files are refused. Application role remains unknown. A prefix is
configuration isolation, not a host security sandbox.

Completed diagnostics without an oracle surface `launch_unverified` / `UNKNOWN`
in the JSON protocol and UI, never `launched`. An observed terminal blocker is
reported separately from infrastructure failure; neither establishes universal
unsupported status. Cancellation stays distinct and retains evidence. Repeating
uses a new report/prefix and preserves previous runs and original inputs.

Acceptance: test baseline-only provider/retry exclusion; test malformed/linked/
oversized input refusal before execution; test result and UI mapping; compile
C++ and Swift; execute the harmless repository fixture on this host; verify
UNKNOWN without oracle, PASS with exact stdout oracle, bounded timeout/cancel,
repeat preservation and scoped cleanup. Folder selection, generic install
support, exact profiles and a shipping bundle remain outside this slice.

## Initial verification (before product edits)

Host: arm64, macOS **26.6.2 (25G83)**. Python **3.9.6**; CMake **4.4.0**;
AppleClang **21.0.0.21000101**; Apple Swift **6.3.2**
(`swiftlang-6.3.2.1.108`), language mode 5; MinGW GCC **16.1.0**;
runtime **wine-11.0**, logical ID `wine-11.0-rosetta`.

Commands actually executed:

```sh
cmake -S . -B /tmp/awiline-autolaunch-audit-build -DCMAKE_BUILD_TYPE=Debug
cmake --build /tmp/awiline-autolaunch-audit-build -j 4
ctest --test-dir /tmp/awiline-autolaunch-audit-build --output-on-failure
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/scripts -p 'test_*.py'
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/scripts -p 'test_steam_environment.py'
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tests/scripts python3 -m unittest test_steam_environment.SteamEnvironmentTests.test_game_failure_is_handled_while_health_publication_is_slow
swiftc -swift-version 5 -parse-as-library macos/AwilineModel.swift macos/AwilineCLI.swift tests/macos/AwilineModelTests.swift -o /tmp/awiline-autolaunch-audit-model-tests
/tmp/awiline-autolaunch-audit-model-tests
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/macos -p '*test.py'
swiftc -swift-version 5 -parse-as-library -O -framework AppKit -framework SwiftUI -framework UniformTypeIdentifiers macos/AwilineModel.swift macos/AwilineCLI.swift macos/AwilineTheme.swift macos/LibraryViewModel.swift macos/GameDetailView.swift macos/EnvironmentsView.swift macos/ContentView.swift macos/AwilineApp.swift -o /tmp/awiline-autolaunch-audit-app
WINEPREFIX=/tmp/awiline-audit-version-only .awiline-dev/build/wine-11.0-rosetta/wine --version
```

C++ build + CTest 1/1 passed; Swift model passed; 2 macOS build-safety tests
passed; complete Swift executable linked (GUI not opened). Full Python suite:
**312/313 passed**, one failure in
`test_game_failure_is_handled_while_health_publication_is_slow` (`[True]` rather
than `[False]`). Separate test 1/1 and Steam module 28/28 passed afterwards.
Root cause is not established; the initial failure is not erased by reruns.

Real execution used a newly compiled `tests/pe-smoke/hello.c`, a one-runtime
local catalog, a new prefix and a data-only stdout oracle. Commands and exact
absolute paths are in the retained JSON command arrays. Result: exit 0,
`VERIFIED_SUCCESS`, exact stdout PASS, no timeout/signal. Without the oracle:
exit 0, `UNKNOWN`, source prefix unchanged. Both cleanup reports have
`complete=true`, `remaining={}`. Reported runtime features are build/config
observations, not exercised capability claims beyond this console fixture.

Local retained evidence (ignored development data, no uploads):
`.awiline-dev/doctor/auto-launch-audit-20261106-6zb3wuwb/` contains
`summary.json`, `SHA256SUMS.json`, inputs/oracle/catalog, command arrays, both
reports, stdout/Wine logs, bootstrap log, cleanup records and original diff.
Large temporary prefixes remain at the original paths recorded in the reports;
they were not moved into the evidence copy or removed.

Exact initial hashes:

| Input | SHA256 |
| --- | --- |
| Fixture source | `25790f3b542fce2ab4ad49e6e296940ef073257e9901293ead511b725a12af56` |
| Built fixture | `8dcb728a4835c2f88687138b4bbab96553d83889a62996ab407fabc635eec24c` |
| Wine launcher | `d3bce0b58b03796a54b77a7727842e2fe301f24a8e193f7857fe55fc08f95fe5` |
| Wine config.log | `f46dca0ad22d2fb8206ebf797f6979bfe259fca753d3587c6d797a250cbd61f6` |

These hashes do not seal the entire runtime tree. Bootstrap/run diagnostics
remain: unavailable Vulkan, Wine Bluetooth driver startup, setupapi copy/style
and wineusb registration errors, OLE marshaling/RpcSs errors, and routine FIXMEs.
All observed warning/error/FIXME lines and counts are retained in
`wine-diagnostics.json`; none is claimed fixed. Disconnected host drive mappings
are recorded in reports, not treated as sandbox protection.

## Implemented slice and final verification

Files changed for this slice (other dirty files belong to the initial state):

- `doctor/engine.py`, `doctor/cli.py`: opt-in baseline-only mode and CLI flag;
  selected-runtime probes only, no repair-pool loading or candidate discovery.
- `launcher/baseline.py` (new), `launcher/product.py`: folder admission,
  standalone dispatch for unregistered selection, retained evidence, conservative
  result and cancellation mapping.
- `macos/AwilineModel.swift`, `AwilineCLI.swift`, `LibraryViewModel.swift`,
  `AwilineTheme.swift`, `GameDetailView.swift`: uncertainty events, completion and
  history mapping, next-step text, actual report location and scope explanation.
- `tests/scripts/test_baseline_launch.py` (new),
  `tests/macos/AwilineModelTests.swift`: admission/routing/provider-exclusion and
  UI protocol regressions.
- `tests/pe-smoke/baseline_wait.c`, `tests/scripts/baseline_launch_smoke.py`
  (new): explicitly invoked harmless timeout/cancel/repeat verification.
- `README.md`, `docs/DOCTOR.md`, this audit and
  `docs/superpowers/plans/2026-11-06-auto-launch-baseline.md`: scope/decisions.

Tests were observed failing for the missing mode, UNKNOWN/cancellation/refusal
mapping and Swift's missing uncertainty state before implementation. New Python
tests then passed **10/10**, Swift model passed, complete Swift application
linked, macOS build-safety tests passed **2/2**. No library dependency or Wine
source/configuration change was introduced.

Independent review identified an important scope defect: implicit source
inference could copy an entire enclosing Wine prefix instead of the admitted
folder. A failing regression confirmed it. Explicit standalone baseline now
skips that inference; explicit developer source-prefix/bottle behavior remains.
Re-review found no remaining critical/important finding in this scoped slice.

After the correction the actual CLI was exercised again:

```sh
python3 -B tests/scripts/baseline_launch_smoke.py \
  --repository-root /Users/alibi/Documents/Awiline \
  --cli /tmp/awiline-autolaunch-audit-build/awiline \
  --output /Users/alibi/Documents/Awiline/.awiline-dev/doctor/auto-launch-baseline-runtime-final-20261106
```

| Final-source runtime case | Observed result |
| --- | --- |
| Fresh hello EXE | CLI 0, `launch_unverified`, Doctor UNKNOWN, process 0 |
| Same EXE/game ID again | New run/prefix, UNKNOWN, prior report hash unchanged |
| Wait fixture | UNKNOWN, timed out, recorded duration 24.454 s including termination work |
| Cancel after fixture's own marker | CLI 130, `cancelled`, incomplete Doctor with explicit cancellation error |
| Explicit baseline-only with exact stdout oracle | CLI 0, VERIFIED_SUCCESS, oracle PASS, no candidates/retries |

All product cases retained no candidates/retries/selection, created no persistent
bottle for their new IDs and reported complete cleanup without remaining observed
processes. Original EXEs, previous owned prefix state and prior reports were
unchanged; fixture input directories contained only the expected EXE files.
All final runs registered engine SHA256
`6276f643c4e1c3416fb06a1cde2457693a212d1de000742388e9d7ef24f7e624`,
matching the file checked after execution. CLI binary SHA256:
`14ad8af457d4a755625ba3ba5c17beecf551eac10644e519a1b636b9a9bde4f4`.

Retained evidence:
`.awiline-dev/doctor/auto-launch-baseline-runtime-final-20261106/verification.json`
contains actual command arrays, compiler/fixture identity, result paths and
cleanup/report hashes. `oracle-command.json`, `oracle-cli.stdout` and
`oracle-run/report.json` retain the fifth run. `tested-source-sha256.json`
records implementation/fixture files. Versions are those above; Swift bundle
source declares 0.1.0 (1), CMake project 0.0.3. A shipping bundle was not rebuilt,
installed or claimed tested.

Final aggregate commands, executed after the last runtime run:

```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py'
ctest --test-dir /tmp/awiline-autolaunch-audit-build --output-on-failure
```

Final Python result: **322/323 passed**, same pre-existing failure
`test_game_failure_is_handled_while_health_publication_is_slow`, again `[True]`
instead of `[False]`. It occurred before edits and in both full-suite reruns;
separate initial reruns passed. Cause remains unresolved. Steam source/tests
were not changed by this slice. Final CTest: **1/1 passed**. Exact logs/exit codes
are in `final-checks.json` and `final-check-*.log` beside runtime evidence. No
aggregate-green, merge-ready or complete-product claim is made.

Nine initially dirty tracked files outside the slice still match the
reconstructed original state byte-for-byte; four have deliberate scoped edits.
Three pre-existing untracked Swift UI files were patched in place. All originally
changed paths remain present. New status entries are only documented source,
docs and tests. This is a targeted repository/input check, not an inventory of
every file on the host. Original diff/status and preservation review remain in
the initial audit evidence directory. Changes remain uncommitted on the audit
branch for review; no merge, push or PR was performed.

Remaining work: exact application profiles and publisher trust policy, folder
picker, installer/launcher/game/updater classification, installer reconciliation,
and a generic functional-readiness oracle. The GUI was compiled and its
status/protocol logic tested, but the live picker-to-window flow, TCC identity
and distributable bundle were not runtime-tested. Admission is not a concurrent
filesystem snapshot; blocked filesystem reads, total bootstrap/storage cost and
automatic cleanup of old generations remain outside its process-time bound.
No game compatibility is established by these fixtures. Wine warnings listed
above remain, and the existing full-suite failure is an open blocker.
