# Awiline Doctor: application evidence integration

Date: 2026-09-28. Base: `c2f6484`; previous production Doctor: `bfe6c14`.
Branch: `codex/doctor-v2-graphics`. **Doctor core implementation: PASS.**
This is engineering validation on synthetic and previously consumed cases, not a new blind benchmark or evidence of generalization. BENCH-003 was neither selected nor run.

## Architecture delta

The existing CLI, orchestration, legacy adapters, providers and graphics ranker remain in use. `doctor/evidence.py` supplies bounded, descriptor-safe reads and pre-run diagnostic metadata. `doctor/application.py` adds structural application observations. Existing `incidents.py`, `models.py` and `engine.py` retain primary selection, records and orchestration.

The machine-readable record separates:

- `diagnosis_status`: `UNKNOWN` or `DIAGNOSED`;
- `causal_diagnosis`: primary incident and meaningful details;
- `legacy_repair_class`: existing repair mapping, never replaced by a generic category;
- `capability_inference`: status and required capability;
- experiment `candidate_status` and existing comparison `outcome`.

Candidate states are `NOT_EVALUATED`, `DIAGNOSED_NO_ACTIONABLE_CAPABILITY`, `DIAGNOSED_NO_CANDIDATE`, `CANDIDATE_AVAILABLE`. Useful diagnosis does not imply an available repair or functional success.

Invocation is unchanged: `awiline doctor <exe> --catalog <catalog> --output <new-directory> [--oracle <oracle>]`. The full result remains `report.json`; individual records remain `record.json`.

## Why BENCH-002 lost useful diagnoses

The previous collector omitted `.err/.out`; the terminal primary selector excluded generic exceptions; native apphost PE metadata did not explain a managed runtime exception after CoreCLR loaded. These were evidence interpretation gaps. The observed exceptions do not prove a missing installable capability. Historical benchmark results, rates, seals and verdicts are unchanged.

## Evidence ingestion and safety

The collector accepts `.err/.out` in addition to existing text formats. It consumes the runner's changed-file inventory rather than introducing another arbitrary prefix scan. New runs declare executable/cwd, user diagnostic, Windows temporary and isolated retained-data scopes.

Pre-run metadata records file existence separately from the hash budget. Hashing remains bounded to 64 files, 2,000,000 bytes each and 12,000,000 bytes total. Confirmed append reads only the new byte range. Rewritten or unhashable existing files remain unattributed observations; the 65th pre-existing log cannot become causal just because its content changed. Binary diagnostics are skipped.

Every diagnostic file open walks pinned directory descriptors with no-follow flags, then checks the opened descriptor's regular-file type and identity. Tests include final symlink escape, a replaced parent-directory symlink, and an external sentinel. macOS `/var`, `/tmp` and `/etc` system aliases are normalized before the protected walk.

Sources and incidents carry byte ranges, freshness and ownership. Truncation emits `INCOMPLETE_EVIDENCE` and prevents an absence-of-failure success claim. Legacy crash scans no longer read an entire giant log into memory before slicing. Raw streams remain available in evidence archives.

## Incident model and primary selection

New generic categories are `APPLICATION_FATAL`, `MANAGED_EXCEPTION`, `NATIVE_EXCEPTION`. Backend initialization is an observation, not a repair class. Details include exception type/message, requested identity, runtime state, physical file presence where directly checked, fault code and backend where observed.

`disposition` is authoritative: `TERMINAL`, `RECOVERABLE`, `SUPERSEDED`, `UNKNOWN`; the compatibility `terminal` field is derived. Causal roles and capability confidence remain independent. PID ownership is never assigned to a whole shared file.

Structural fatal/unhandled envelopes and outcome context matter. A warning containing “fatal”, first-chance exception, handled SEH or an intermediate backend failure does not create a terminal primary. Explicit same-owner fallback and renderer success can supersede an earlier attempt; merely mentioning OpenGL cannot. Functional PASS conflicting with a strong root crash remains a contradiction. Attributed child crashes retain their scope.

Selection preserves validated subsystem evidence and rejects unresolved cross-process/stream competition. Repeated handled faults are counted per process/thread/address instead of exhausting the incident budget. A scoped PID-less crash report can corroborate an owned matching fault without receiving its PID. Different known PIDs are never merged by address. Cross-file mtimes do not establish causal order.

## Candidate safety

One `candidate_gate` runs before catalog enumeration and again before retry. It requires a terminal primary, validated legacy mapping, `KNOWN_REQUIRED` capability, direct reference, no unresolved contradiction, and a validated candidate changing that capability. Renderer candidates must change the renderer, not arbitrary metadata.

Existing FreeType, complete DLL-provider closure and graphics candidates remain available. Generic incidents and `UNKNOWN`/`SUSPECTED` capability cannot activate them, even with font/DLL/Vulkan/Mono/audio words or a retained legacy mapping nearby. No provider, runtime, threshold, budget or LLM dependency was added.

## Regression results

| Case | Expected | Actual | Capability / candidate | Retries |
|---|---|---|---|---:|
| SuperTux, saved BENCH-002 trace | Useful application fatal | `APPLICATION_FATAL`, primary; resource/path rejection | UNKNOWN; none | 0 |
| ILSpy, saved BENCH-002 trace | Managed exception, not bootstrap/dependency | `MANAGED_EXCEPTION`; FileNotFoundException; CoreCLR loaded; requested file PRESENT; Main UNKNOWN | UNKNOWN; none | 0 |
| WinMerge, saved BENCH-002 trace | Pre-debugger native crash | `NATIVE_EXCEPTION`, divide-by-zero; cascade secondary | UNKNOWN; none | 0 |
| GZDoom, saved BENCH-002 trace | Initial Vulkan failure not terminal primary | UNKNOWN primary; backend failure observation retained | UNKNOWN; none | 0 |
| v0 / TrackMania Nations Forever 2.11.26 | Font blocker removed | `TEXT_FONT` → `PROGRESSED` | TEXT_RASTERIZER; FreeType runtime selected | 2 |
| v1 / GNU sed 4.2.1 | Complete provider closure and exact stdout | `VERIFIED_SUCCESS` | DLL_PROVIDER; iconv + intl + regex | 1 |
| v2 / D3D9 fixed scene | Validated graphics improvement | `VERIFIED_SUCCESS` | GRAPHICS_RENDERER; D9VK selected | 2 |
| BENCH-001 saved regression set | Preserve five validated diagnoses | 5/5: TEXT_FONT, AUDIO_INIT, AUDIO_INIT, GRAPHICS_SHADER_COMPILE, MANAGED_BOOTSTRAP | Existing mechanism contracts preserved | Replay only |

Final real v0/v1/v2 registrations have code hashes identical to the final production files, completed reports, no errors and unchanged source fingerprints. v2 scores: OpenGL **0.92974031**, D9VK **0.99766381**, WineD3D/Vulkan **0.99677084**. v0 remains bounded progress without a supplied functional oracle, not a new gameplay-success claim. The BENCH-002 rows are trace replays, not additional application launches.

## Tests and audit

- **113 Python tests PASS**: full `tests/scripts/test_*.py` suite.
- **CTest 1/1 PASS** in a separate local build; the historical CLI-only build directory had no test registration and was not counted as a pass.
- Safety assertions cover stale/rewrite/append/65th-file provenance, binary and huge logs, explicit truncation, symlink escape/race, unknown/helper ownership, different PIDs, debugger cascade, nested managed errors, fallback chains, contradictory terminal evidence, metadata-only candidate deltas and all generic-category/capability combinations.
- Metamorphic tests rename diagnostic files, executable/assembly/backend identities and vary native divide fault representations, including numeric exception code. No exact application-specific sequence is required.
- BENCH-001 saved assertions: **5/5 PASS**. BENCH-002 saved assertions: **4/4 PASS**, zero candidates. Full historical trace replay confirms the physically present requested managed assembly independently of the compact test excerpts.
- Cancellation on current production code: **PASS**, source unchanged, no owned processes remaining.
- Ordinary `awiline run`: **PASS**, exit 0 and expected lifecycle-probe output; C++/GUI/ordinary runtime path files unchanged. The first smoke hit its 30-second bound; the retained temporary clone completed on recheck with a 60-second bound and file-backed output. This does not establish the cause of the earlier timeout.
- Hardcode audit: **PASS**. No application names, benchmark IDs, fixture paths, sample hashes, `console.err` or `System.Runtime.dll` dependencies in production Python. “division by zero” is one generic fault spelling alongside divide-by-zero and exception code `0xc0000094`; backend recognition is parameterized and process/stage scoped.
- `git diff --check`: PASS. No new dependencies or Wine source/build changes.

### Commands and versions

```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py'
cmake -S . -B .awiline-dev/application-evidence/build -DBUILD_TESTING=ON
cmake --build .awiline-dev/application-evidence/build -j4
ctest --test-dir .awiline-dev/application-evidence/build --output-on-failure
python3 -B .awiline-dev/application-evidence/run-final.py
python3 -B .awiline-dev/application-evidence/replay.py
python3 -B .awiline-dev/application-evidence/cancellation-final.py
python3 -B .awiline-dev/application-evidence/ordinary-recheck.py
bash scripts/trackmania-preflight.sh
git diff --check
```

Exact CLI invocations and receipts are in `.awiline-dev/application-evidence/*-invocation.json` and `final-commands.json`. Host: Apple Silicon, macOS **26.6.2 (25G83)**, Python **3.9.6**. Test toolchain: CMake **4.4.0**, Apple Clang **21.0.0 (clang-2100.1.1.101)**; existing image libraries Pillow **11.3.0**, NumPy **2.0.2**. Existing Wine **11.0** F02 builds: baseline `wine-11.0-rosetta`, `wine-11.0-freetype`, `wine-11.0-ft-vulkan`. Final registrations retain exact loader/config/provider/backend hashes; no Wine rebuild occurred. Existing graphics catalog includes MoltenVK **1.4.2** and D9VK revision `f229921c1b7f14edeadeccff04a9e65d0a016148`.

## Storage and preserved evidence

Evidence root: `.awiline-dev/application-evidence/`. Each completed run has an `*-evidence.zip` and `*-preservation.json`. Before deleting generated prefixes, every archived entry was read back and its SHA256 compared with the source. Reports, logs, ingested diagnostic files, captures, inventories and invocation receipts remain; initial unsuccessful attempts are retained too. Only this task's temporary prefixes were removed after verification and process checks. Final audit found zero remaining temporary prefixes and no Wine processes; free space was **33 GiB**. Historical BENCH-001/002, F02/R02 and working TrackMania bottles were not removed or rewritten.

Compact BENCH-002 excerpts under `tests/fixtures/doctor-application/` include original-source hashes, byte lengths and truncation metadata. They are explicitly consumed regression data. The historical BENCH-002 evidence ZIP still has SHA256 `e742721b7776e44b438e43798fd9753c03572ed9421b8b95fba6dd4613aa2a0e`.

## Historical SHA limitation and remaining limits

The unchanged TrackMania preflight reports `TrackMania Wine build changed`. It pins the deleted pre-F02 Wine loader (`e41e5d4d…16288c`); F02's FreeType loader is `b75003c2…e5e80`. This mismatch was already recorded during F02 recovery, predates this implementation, and is not a new Doctor regression. Runtime functionality is separately supported by the current-code v0 run. The historical pin was not changed to force a green result.

Ownership remains conservative when the trace cannot attribute a guest process. Runtime-loaded evidence does not establish that application Main ran. File presence does not establish successful assembly resolution. Structural parsers cover a bounded set of generic envelopes, not arbitrary GUI messages or all exception formats. Generic diagnosis does not add repair capabilities. Existing no-audio/Vulkan/service warnings remain in runtime logs.

The capture helper already checks Screen Recording permission, PID/window geometry and visible Space during target capture. **A benchmark-only pre-launch synthetic control-window gate is not implemented.** A properly frozen control binary, its lifecycle and its integration with benchmark preregistration require a separate capture-tooling change; this closeout does not add it. Target capture failures still leave functional verification unavailable rather than creating a Doctor diagnosis.

**READY FOR BENCH-003: NO for unattended visual benchmarking.** Doctor core gates pass, but the control-window preflight and a new code/environment/protocol freeze must precede another honest visual held-out run. No new sample selection, development phase or benchmark was started here.
