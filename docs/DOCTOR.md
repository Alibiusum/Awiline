# Awiline Doctor

Doctor is a bounded diagnostic subsystem for the local macOS development build.
It uses the existing v0–v2 engines; their scripts and evidence remain regression
benchmarks. Ordinary diagnosis can test validated candidates in disposable
copies. Provider acquisition and persistent product repair are separate existing
paths; the baseline-only mode below does neither.

## One-baseline launch for a new EXE

An unregistered `awiline launch --bottle game-<uuid> /absolute/program.exe`
now performs one Doctor baseline, without candidate discovery, providers,
downloads, retries, promotion or creation of a persistent game bottle. Existing
registered bottle and Steam routes retain their previous behavior; they are not
an exact verified-profile catalog.

Before that baseline, the new-EXE route now checks the code-owned
`launcher/builtin-profiles.json`. The initial `baseline_stdout` profile requires
the exact whole input folder, entrypoint, literal arguments, full Wine build
(including resolved file-link payloads), actual selected Wine path, host model,
architecture, macOS version and OS build. It can only enable a data-only stdout
oracle and a process bound at most 24 seconds. It cannot express shell commands,
installers, downloads, overrides or repairs. The actual prepared copy is checked
again before execution, and applicability is rechecked afterwards.

A current passing oracle with both guards yields `verified_launch`, displayed
as a scoped profile check. A lookup/guard mismatch or failed inspection does not
attach the profile oracle or cause a second execution. Missing/tampered catalog
is reported as unavailable, separately from no exact match. Neither condition
removes the ordinary one-baseline path.

The catalog is digest-pinned in resolver code; the build script copies it into
app Resources before signing. A packaged helper reads only the adjacent catalog,
without falling back to a checkout copy. Development code/runtime still depend
on the checkout: this is not a verified self-contained publisher-trust boundary.
The only initial profile is the repository hello fixture, not a game. See
[catalog scope and evidence](research/AWILINE_BUILTIN_PROFILES_2026-11-06.md).

The selected EXE must be a regular file (up to 64 MiB) in a dedicated
self-contained folder (up to 512 MiB and 4096 entries). Admission scanning has a
5-second checked budget, rejects symlinks/special files and requires 2 GiB free.
These are admission checks, not a reservation, filesystem snapshot or a hard
deadline on a blocked OS read. Only that folder is copied: a surrounding Wine
prefix is not implicitly imported. The selected application runs once, in its
copied folder, with literal arguments and an explicit temporary `WINEPREFIX`.
Without an exact profile application role stays `unknown`; child executables are
not selected by discovery.

The application process bound is 24 seconds. Seed bootstrap (60 seconds),
cleanup and filesystem work are additional phases. This is a diagnostic check,
not an unlimited gameplay session or an end-to-end 24-second guarantee. Wine
prefixes do not protect host files/network from malicious Windows applications.

Profile runtime observations additionally have a checked 60-second shared budget
for tree hashing/native inspection, 30,000 entries, 4 GiB resolved file bytes and
128 native binaries. This may be repeated for lookup and the pre/post guards;
the measured first profile path is much slower than the process itself. These
budgets do not preempt a blocked filesystem operation or promise a fast path.

Without an oracle the final product event is `launch_unverified`,
`outcome=UNKNOWN`, even for exit 0 or a timed-out visible process. A known
terminal blocker produces `compatibility_problem`, not a universal unsupported
verdict. Exit 0 means the check completed; 20 means an observed compatibility
problem; 21 means infrastructure failure; 23 means an input requires user action;
130 means cancellation. Read the event/report, not just the exit status.

Reports and temporary generations are retained at
`.awiline-dev/product/runs/<run-id>/`. Repeating creates a new run and keeps
earlier data. No automatic promotion to a working profile or cleanup of old
generations is implemented for this slice.

For explicit developer verification with a data-only stdout oracle:

```sh
awiline doctor /absolute/program.exe --app-root /dedicated/program \
  --baseline-only --oracle /path/oracle.json --output /path/new-report
```

`--baseline-only` probes only the selected runtime and ignores repair payload
pools; it accepts a stdout oracle or no oracle. Explicit `--source-prefix` or
`--bottle` retains Doctor's existing clone behavior. Without either, combining
baseline-only with `--app-root` forces a fresh seed. Ordinary Doctor defaults
are unchanged. See the [audit and decision record](research/AWILINE_AUTO_LAUNCH_AUDIT_2026-11-06.md)
for actual checks, warnings and remaining limits.

## CLI

```sh
awiline doctor /absolute/path/program.exe
awiline doctor /absolute/path/program.exe --bottle my-bottle
awiline doctor /absolute/path/program.exe --source-prefix /path/prefix \
  --catalog /path/catalog.json --baseline runtime-id --output /path/new-report \
  --oracle /path/oracle.json -- argument1 'argument with spaces'
```

Use `.awiline-dev/build/awiline-mvp/awiline` from this checkout, or the CLI in
`dist/Awiline.app/Contents/Resources/awiline`. `awiline doctor` without an EXE
retains the existing environment health check. `awiline run` keeps its existing
implementation, runtime choice, argument handling and cancellation defaults.

Doctor infers an enclosing Wine prefix and a managed bottle's runtime metadata.
For an EXE outside a prefix it initializes a temporary seed and copies the EXE.
Use `--app-root /dedicated/program/folder` to include companion files. App-root
inputs must be self-contained and have no symlinks. Output must be separate from
input folders and must not already exist.

`--timeout` bounds ordinary diagnostic runs to at most 120 seconds (default 24).
The v2 adapter retains its fixed 60-second bound. Its capture protocol requires
fresh frame telemetry, three captures after at least 60 presented frames, and a
visible test window on the current desktop. Graphics runs require a registered
fixed-scene oracle and an explicit graphics `--baseline`.

The CLI prints a compact JSON summary. The full machine-readable result is
`report.json`; each completed baseline/retry has `record.json`, the legacy
`run.json`, environment inventories, stdout, Wine logs, and capture evidence
where available. Reports retain errors and `UNKNOWN` after cancellation or an
incomplete experiment. Existing output is never overwritten.

Exit status is **0 for a completed diagnostic**, including `UNKNOWN`; **2 for
input/infrastructure failure**. Read `outcome`, not the CLI exit status, to
interpret compatibility. Cancellation uses conventional signal status through
the C++ bridge and retains any completed evidence. Doctor alone gets a 30-second
cleanup grace and SIGTERM handling; ordinary run retains its existing SIGINT
handling and two-second grace.

## Small common layer

| Type | Responsibility |
| --- | --- |
| `RunRecord` | Executable/runtime identities, process outcome, failure, oracle result, artifacts and environment references |
| `FailureEvidence` | Observations for `TEXT_FONT`, `MISSING_DEPENDENCY`, `GRAPHICS_OUTPUT`, or `UNKNOWN` |
| `EnvironmentFingerprint` | SHA256, inventory location and explicit scope |
| `Candidate` | Manifest identity, kind, reason, bounded changes and legacy plan |
| `ExperimentResult` | Baseline, candidates/retries, comparisons, selection, source integrity and errors |
| `Outcome` | The six public comparison results |

`src/cli` forwards literal arguments through the existing process runner to
`scripts/awiline-doctor.py`. `doctor/engine.py` coordinates records and adapters;
`models.py` owns the shared contract; `manifests.py` validates local inputs;
`isolation.py` prepares seeds; `benchmark.py` seals and checks study inputs.
`legacy.py` lazily imports the preserved research engines.

- v0 supplies capability discovery, crash symbolization and runtime ranking.
- v1 supplies PE analysis, dependency evidence, provider closure/ranking,
  app-local application of DLLs, prefix clones and process recording.
- v2 supplies backend application, capture, normalization and graphics metrics.

The only v1 research-engine correction accepts an already-stopped prefix server
(`wineserver -k` status 1), while still requiring successful `-w`. This matches
v2 cleanup semantics. Classification, ranking and execution remain the existing
mechanisms; their original evidence is preserved.

Every EXE baseline/retry runs in a fresh clone of the same prepared seed. Internal
links are rebased. Host directory links, including Z:, are disconnected before
execution. Owned `external/` data from prior isolated clones is retained inside
the seed. Source inventories before/after cover the original prefix and owned
external data; disconnected host directories are not read recursively.

## Catalogs and verification

The default `doctor/catalog.json` contains the existing public Wine runtime
entries. Provider and graphics pools are explicit optional catalog fields;
missing pools do not trigger downloads or speculative fixes. To enable those
adapters, provide a catalog containing the validated local manifests:

```json
{
  "schema_version": 1,
  "default_runtime": "runtime-id",
  "runtimes": [
    {"id": "runtime-id", "build": "/path/wine-build",
     "source": "https://upstream.example/source", "license": "LGPL-2.1-or-later"}
  ],
  "providers_root": "/path/providers",
  "graphics_catalog": "/path/graphics-catalog.json",
  "capture_tool": "/path/capture-window",
  "freeze_dependencies": ["/path/additional-runtime-dependencies"]
}
```

Top-level paths may be relative to the catalog. Provider/backend files retain
the existing v1/v2 schemas, provenance/license fields and payload SHA256 checks.
Graphics manifests retain v2's explicit absolute build/payload paths. The full
policy defaults are in `doctor/catalog.json`; unknown policy settings are rejected.
Candidates are ranked from observed evidence and capabilities, never application
names, hashes, expected output or benchmark labels. Guest architecture must be
supported. Provider retries apply the best complete closure (up to four providers);
no existing DLL is overwritten. The total candidate budget is at most four
(default three). The subsystem does not chain combinations of fixes; in particular,
a graphics run does not combine an additional provider plan with a backend switch.

Two data-only oracle formats are supported:

- `{"schema_version":1,"kind":"stdout_bytes","expected_base64":"..."}`:
  exact output bytes from the registered invocation.
- A v2 fixed-scene graphics JSON (optionally `"kind":"graphics"`) with attributed
  reference image/hash, geometry/color normalization and capture settings.
  Threshold, delta, tolerance, frame/sample count and spread must match the catalog.

No oracle scripts execute. `VERIFIED_SUCCESS` requires a passing oracle, exit 0,
no timeout, and no observed failure. A zero exit alone is `UNKNOWN`. Removed
blockers can yield `PROGRESSED`; that does not establish functional success.
A changed blocker yields `DIFFERENT_FAILURE`, a repeated blocker `SAME_FAILURE`,
and measured deterioration/new failure after a clean run `REGRESSED`. Unmeasurable
capture remains `UNKNOWN` and does not trigger a graphics switch. Graphics
selection retains the highest measured score within an equal positive outcome.

## Blind benchmark harness — prepare before the first held-out run

```sh
awiline doctor benchmark freeze --catalog /path/catalog.json --output /study/lock.json
awiline doctor benchmark verify --lock /study/lock.json --seal LOCK_SHA256
awiline doctor benchmark register --lock /study/lock.json --seal LOCK_SHA256 \
  --suite /study/suite.json --output /study/registration.json
# Only after the study has been approved and sealed:
awiline doctor benchmark run --lock /study/lock.json --seal LOCK_SHA256 \
  --registration /study/registration.json --registration-seal REGISTRATION_SHA256 \
  --output /study/new-results
```

`freeze`, `verify` and `register` launch **no Windows programs**. Save the printed
SHA256 seals independently of the mutable files. Freeze records the Git revision,
exact source set/hashes, CLI binary, complete runtime trees, provider payloads,
graphics manifests/payloads, capture helper, policy, interpreter/stdlib,
Pillow/numpy, host OS/build and controlled locale/environment. It also discovers
non-system Mach-O load paths and seals their complete directories, covering Wine's
FreeType/MoltenVK loading through rpath. Declare additional externally loaded
runtime dependencies in `freeze_dependencies` before sealing.

Suite format:

```json
{
  "schema_version": 1,
  "sampling_protocol": "Describe held-out selection, exclusions, success criteria and repetitions before running.",
  "cases": [
    {"id": "case-001", "executable": "/inputs/program.exe",
     "source_prefix": "/inputs/prefix", "baseline_id": "runtime-id",
     "arguments": [], "oracle_path": "/inputs/oracle.json",
     "provenance": "Record source, version, license and why this program is held out."}
  ]
}
```

Paths may be relative to the suite. Source/app-root/oracle are optional as in the
CLI. Registration resolves the effective source and baseline, fingerprints all
program inputs and adjacent runtime metadata, and seals every case before any
execution. Host mappings are recorded without following them. `expected_outcome`
may be recorded for evaluation; it is never passed to Doctor. Repeat counts are
represented by preregistered cases with distinct ids; do not add repeats after
seeing results.

The harness checks the evaluator and all registered inputs before the suite,
before each case and after each case. Drift aborts the study, including directory
membership changes. Results/errors remain visible; incomplete runs stop the suite.
Outputs cannot overlap frozen or registered inputs. Resuming/overwriting a study
is not supported. A modified Doctor/catalog/policy requires a newly sealed study,
not a continuation of the old held-out evaluation.

## Limits

- Current normalized classes are listed in `doctor/models.py:SUPPORTED_FAILURES`;
  they do not imply an available validated fix for every class. Scope remains
  local public Wine builds on one Mac.
  No new failure classes, LLM dependency, online fix service or app-specific rules.
- Graphics verification covers an instrumented fixed scene and the registered
  oracle; it does not establish arbitrary game's correctness or independent
  Windows-reference equivalence. Three captures are within one run; cold-repeat
  requirements must be preregistered separately.
- Interactive/network-dependent programs can time out and remain unverified.
  Network services and timing are not frozen. User interaction and capture
  permissions/current desktop can affect measurability.
- A cloned bottle is not a security sandbox for untrusted executables.
- The development CLI still depends on this checkout, system Python and installed
  local runtime assets. This integration does not create a standalone redistributable
  Doctor package. Existing Pillow/numpy/native capture dependencies are reused;
  no software dependency was added.

See [integration verification](research/AWILINE_DOCTOR_INTEGRATION.md) for the
actual regressions, versions, commands and retained evidence.
