# Awiline Doctor vNext

## Status and scope

**PASS — ready to freeze for AWILINE-BENCH-002.** This is implementation and regression evidence on known training inputs. BENCH-001 retains its historical **FAILED TO GENERALIZE** verdict. No BENCH-002 programs were selected or executed.

Development started at `4d890f2` on `codex/doctor-v2-graphics`. The existing v0/v1/v2 adapters, catalogs and thresholds were retained. This commit also records the two previously completed, uncommitted ACTIVE_EXPERIMENTS_001 report files without rewriting their contents.

The [machine-readable evidence report](doctor-vnext-evidence.json) contains exact commands, code hashes, per-run diagnoses/results, candidate decisions, versions, source-isolation checks and the diagnostic evidence seal. Raw artifacts are under `/Users/alibi/Documents/Awiline/.awiline-dev/doctor-vnext/`; the final complete pass is `verified2/`. Every final report's code identity matches the committed production files.

## CLI and architecture

The public command remains:

```text
awiline doctor <exe> [--source-prefix <prefix> | --bottle <id>]
    [--catalog <catalog.json>] [--baseline <runtime-or-backend>]
    [--oracle <oracle.json>] [--output <new-directory>] [-- <arguments>]
```

The default catalog remains bounded to its installed capabilities. The graphics regressions explicitly use the existing integration catalog, which supplies validated graphics candidates and the capture tool. No runtime, provider or graphics catalog was expanded in this change.

```text
Raw signals → normalized incidents → primary failure → effective capabilities
            → validated candidate matching → isolated experiments
            → process result + progress result + functional result
```

| Layer | Implementation and contract |
|---|---|
| Records | `doctor/models.py`: existing RunRecord, FailureEvidence, EnvironmentFingerprint, Candidate, ExperimentResult and Outcome; new Incident; report schema 2 |
| Ingestion/selection | `doctor/incidents.py`: bounded fresh text/JSON/crash ingestion, owner-scoped module maps, stable module/RVA/symbol attribution, primary/cascade selection with uncertainty |
| Capabilities | `doctor/capabilities.py`: PE/CLR metadata, builtin COFF function lookup, architecture-aware DLL presence, environment/registry override precedence and hash-verified provider metadata |
| Orchestration | `doctor/engine.py`: existing v0 ranking, v1 provider/execution and v2 capture/scoring, candidate decisions, isolated retries and blocker history |
| Verification | `doctor/verification.py`: supplied fixed-window oracle, reusing existing PID capture and deterministic image scoring |
| Lifecycle | `doctor/processes.py`: prefix server shutdown plus revalidated prefix-owned detached process cleanup |
| Freeze | `doctor/benchmark.py`: capture libraries, optional resolved symbol tools and their non-system linked libraries, supplied image references |

No runtime LLM, network recipe lookup, new third-party package, Wine source patch or app identity rule was added. Optional existing MinGW binutils are diagnostic tools; their identities are frozen and missing symbols remain unknown. Native COFF resolution supplies useful attribution without making external tools mandatory.

### Incidents and causality

Incidents retain category, raw message, source/evidence reference, order/timestamp, guest PID/thread when logged, host child observations, module/address/RVA/symbol, required capability, confidence, terminality, causal role and contradictions. Absent information is null/unknown, never synthesized. Host process IDs and hexadecimal guest IDs are not conflated.

Module mappings cannot cross source/PID address spaces. Equal addresses in different processes are not assumed to identify one fault. Shader diagnosis requires context creation, compiler failure and terminal renderer failure in the same observed owner, without later render progress. A black window is insufficient. Unknown terminal crashes compete with supported classes; uncertain ordering remains unresolved. Later debugger console/font errors can be retained as secondary cascade evidence.

Fresh-file ingestion handles relative paths under `drive_c`, including `_log.txt` and `.json.log`. Pre-run hashes separate appended bytes from stale history, including the legacy crash adapter. Bounds are 64 files, 2 MB per source, 12 MB total and 512 incidents. Oversized/unmeasured old logs are skipped with a limitation. Binary dumps are preserved as raw artifacts rather than interpreted as arbitrary text evidence.

### Effective capabilities and candidates

States are `AVAILABLE`, `DISABLED`, `MISSING`, `UNKNOWN`. Presence describes a capability, not application correctness. In particular, an existing `mscoree.dll` with an empty disabling override gives `CLR_BOOTSTRAP: DISABLED`; missing Mono is a separate blocker. PE metadata does not imply a required installed runtime version.

Candidate decisions record required capability, effective state, declared capabilities, planned delta, eligibility/rejection and budget exclusion. Existing ranking prefers the smallest relevant change and verifies provider dependency closure. Already available/disabled text rasterization does not justify another FreeType runtime by inference. Audio, shader and managed diagnoses have **NO_VALIDATED_CANDIDATE**, with zero speculative retries.

Experiments start from independent clones of the original seed. A retry's distinct blocker produces `DIFFERENT_FAILURE` or bounded progress, with signatures and a parent-run link in `blocker_history`. Retries do not accumulate unverified mutations. The managed multi-step sequence remains covered by the preserved ACTIVE experiments and outcome contracts; this release does not ship a Mono repair candidate.

### Schema 2 and three independent results

Existing keys (`failure`, `verification`, `comparisons`, `outcome`, raw adapter records) are retained. Top-level `schema_version` is now 2; strict schema-1 consumers must accept the new version. Added fields include incidents, primary/secondary references, required/effective capabilities, candidate decisions/status and blocker history.

- **Process:** root host lifecycle, such as `EXITED_0`, `EXITED_NONZERO`, `TIMEOUT`; guest crash incidents remain separate. A wrapper's exit 0 can coexist with a guest failure.
- **Progress:** comparison with the baseline, including `SAME_FAILURE`, `DIFFERENT_FAILURE`, `REGRESSED`, `PROGRESSED`, `VERIFIED_SUCCESS`, `UNKNOWN`. Baseline records have `NO_COMPARISON`.
- **Functional:** `PASS`, `FAIL` or `UNKNOWN`, with oracle kind/scope. No supplied oracle always means `UNKNOWN`.

`VERIFIED_SUCCESS` requires a supplied oracle PASS and no remaining diagnosed/signature/process failure. Existing stdout and graphics oracles retain their rules. The explicit `window_image` contract permits a planned observation timeout after three passing observations; this is not a claim of natural clean exit or indefinite stability.

### Fixed-window PDF oracle

The supplied regression oracle uses an attributed, hashed raw-window reference from ACTIVE E1-B. Three PID-scoped captures occur at 12, 16 and 20 seconds, before the unchanged 24-second process bound. Five explicit regions cover the heading, subtitle and red/green/blue squares. Every region must pass the existing 0.98 threshold, 8-level pixel tolerance and 0.01 repeat-spread limit. The minimum region score prevents the large blank page from hiding missing text. A blank-window negative control fails; the reference positive control passes.

There is no app-name/title matching or PDF recognition in production code. The oracle is limited to the supplied document/scene and geometry. Hidden windows, another Space, unavailable capture or inconsistent measurements yield functional `UNKNOWN`. Minor toolbar/icon imperfections outside the registered document regions remain outside the success claim.

## Final real regressions

All eight final invocations used the integrated C++ `awiline doctor` command and the same final production code hashes. All source before/after inventories match, all reports completed without errors, and no new Wine processes remained after each case.

| Case | Before | vNext diagnosis | Candidate | Final outcome |
|---|---|---|---|---|
| v0 / TrackMania | GDI string-sizing crash | TEXT_FONT, `ScriptString_pSize` | Existing FreeType runtime | **PROGRESSED**; old blocker absent, process reaches bound; functional UNKNOWN |
| v1 / GNU sed 4.2.1 | Missing intl/regex DLLs | MISSING_DEPENDENCY | Existing iconv + intl + regex closure | **VERIFIED_SUCCESS**, exact registered stdout and exit 0 |
| v2 / D3D9 scene | Incorrect OpenGL output | GRAPHICS_OUTPUT | D9VK/Vulkan selected; WineD3D/Vulkan also passes | **VERIFIED_SUCCESS**, three-capture oracle |
| S04 / SumatraPDF 3.6.1 | `gdi32!ScriptString_pSize` AV | TEXT_FONT, RVA `0x3bc39`, missing text rasterizer | Existing FreeType runtime | **VERIFIED_SUCCESS**, PDF oracle PASS at the observation bound |
| S05 / Neverball 1.6.0 | Master/source audio failure and debugger cascade | AUDIO_INIT, FAudio voice fault, no usable endpoint | NO_VALIDATED_CANDIDATE | **UNKNOWN**; useful diagnosis, 0 retries, functional UNKNOWN |
| S06 / OpenTTD 15.3 | Audio fault, later GDI fault, exit 2 | AUDIO_INIT from fresh structured crash and endpoint evidence | NO_VALIDATED_CANDIDATE | **UNKNOWN**; useful diagnosis, 0 retries, functional UNKNOWN |
| S07 / GpuTest 0.7.0 | Context succeeds; shader fails; renderer stops; exit 0 | GRAPHICS_SHADER_COMPILE | NO_VALIDATED_CANDIDATE | **UNKNOWN**; exit 0 does not imply success; functional UNKNOWN without an oracle |
| S09 / KeePass | IL-only bootstrap failure, exit 53 | MANAGED_BOOTSTRAP; CLR_BOOTSTRAP DISABLED with DLL present | NO_VALIDATED_CANDIDATE | **UNKNOWN**; useful diagnosis, 0 retries, functional UNKNOWN |
| TrackMania LEVEL3 preflight | Existing working installation | Existing preflight checks | No mutation | **PASS — TRACKMANIA DEMO READY** |

Final v2 scores: OpenGL **0.92974031**, D9VK **0.99766381**, WineD3D/Vulkan **0.99677084**. Both S04 FreeType retries score **1.0 in every registered region in all three captures**, with zero spread. Final PDF and triangle captures were also visually inspected.

The unknown outcomes above are deliberate catalog/oracle limits, not failed acceptance tests. S07's external historical scenario failure is preserved in prior research; vNext does not fabricate a functional FAIL when this invocation supplies no functional oracle.

## Verification, isolation and ordinary Awiline

- **83 Python tests PASS**, including 21 new vNext tests for incidents, capabilities, uncertainty, process ownership, stale logs, candidate refusal, sequential blockers, schema and oracle counterexamples.
- **CTest 1/1 PASS**. The unchanged C++ CLI/GUI paths remain covered by existing tests.
- **Real cancellation PASS:** SIGTERM through the C++ bridge after Wine starts; exit 143, incomplete UNKNOWN report, source unchanged, no experiment-owned processes left.
- **Ordinary `awiline run` PASS:** existing lifecycle control in a disposable registered bottle, natural exit 0 and expected stdout. The temporary bottle was then removed from the ordinary catalog; its evidence is retained separately. This is an invocation smoke test, not a Doctor functional verdict.
- **TrackMania preflight PASS:** packaged app/CLI/runtime/game files, original working binary hashes, Rosetta and correct isolated working runtime.
- **Ordinary path unchanged:** no diff in `src/`, `macos/` or `CMakeLists.txt`; built and packaged CLI SHA-256 both `6c8f6643aaecc47a5355a72fe11db0f5200fad2a92d8d9ffd146cbd8cd6fbd5d`; GUI SHA-256 `6635580dd345f6a29784bdc9556efe41f32777391f85fccb9249cc7a0d0fb0f2`. No new interactive GUI gameplay claim is made; its launch implementation/binary is unchanged and preflight passed.
- **Harness PASS:** integrated freeze, verify and register-only training-reference check; zero programs executed by the benchmark harness. Missing provenance is rejected; the new window reference is in the registration inventory. This regression lock is not a BENCH-002 registration.
- **Hardcode audit PASS:** all production identity files checked against app names, BENCH/sample IDs, training path fragments and all ten executable hashes; zero matches. Names in tests/research metadata do not enter diagnosis or ranking.
- **Historical integrity PASS:** original BENCH lock/registration/raw/assessment seals, all registered input/prefix inventories, raw inventory and all 221 ACTIVE evidence files verified unchanged. The historical evaluator lock is preserved; current vNext code intentionally differs from that evaluator.
- Independent bounded code review found no remaining P1/P2 issues after fixes and rechecks. `git diff --check` passes.

All important Wine launches had explicit isolated prefixes. The runner first verified that preexisting Wine processes were only idle services attributed to old research prefixes. Those 42 older processes were not terminated or modified. Every final case was checked for newly left processes. Detached services created by Doctor are reaped only after prefix-cwd plus host birth/command identity is established and revalidated; unrelated processes are excluded.

### Commands actually executed

From `/Users/alibi/Documents/Awiline`:

```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py'
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
AWILINE_VNEXT_RUN_DIR="$PWD/.awiline-dev/doctor-vnext/verified2" \
  python3 -B .awiline-dev/doctor-vnext/run_regressions.py S04 v2 v0 v1 S05 S06 S07 S09
python3 -B .awiline-dev/doctor-vnext/lifecycle_checks.py
WINEPREFIX="$PWD/.awiline-dev/doctor-vnext/preflight-version-prefix" \
  /bin/bash scripts/trackmania-preflight.sh
python3 -B .awiline-dev/doctor-vnext/verify_history.py \
  .awiline-dev/doctor-vnext/integrity-after.json
python3 -B .awiline-dev/doctor-vnext/summarize.py
git diff --check
```

Exact expanded per-case CLI commands are in the machine-readable report. Harness freeze/verify/register commands and exit codes are retained in `harness-*.command.json`, `harness-check.json` and stdout/stderr. No `benchmark run` or new benchmark selection occurred.

### Versions and provenance

Apple M2 / arm64; macOS **26.6.2 (25G83)**; Rosetta; Python **3.9.6**; Apple clang **21.0.0 (clang-2100.1.1.101)**; CMake **4.4.0**; existing MinGW binutils **2.46.1** (GNU public source, GPL-3.0-or-later). Pillow **11.3.0** and NumPy **2.0.2** are the existing imaging dependencies.

All three local Wine variants report **Wine 11.0**. Existing components remain FreeType **2.14.3**, MoltenVK **1.4.2**, D9VK **1.10.3-20230507-async**; their previously verified public sources/licenses and hashes are unchanged. Provider closure versions remain libiconv **1.9.2**, gettext/intl **0.14.4**, regex **2.7**. Full runtime, provider, graphics and diagnostic-tool identities are registered with the final runs and harness lock. No dependency was installed in this task.

## Development failures and remaining limitations

Real regressions exposed and fixed relative artifact-root ingestion, stale appended-log reuse, cross-owner attribution, missing native symbol lookup, incomplete freeze inputs, and detached Wine service cleanup. The complete `verified2/` pass was run after the final production change.

Earlier captures on another Space were correctly unavailable. Bringing the Wine desktop into view allowed the final graphical pass. One later validation attempt and an initial CTest run encountered **ENOSPC**; these attempts are retained as invalid environment failures. Redundant Windows runtime copies in completed vNext temporary clones were pruned, freeing about 20 GB physically. Logs, crash artifacts, captures, records and fingerprints were retained; the exact deletion manifest is `temporary-clone-retention.json`. Original sources, working bottles, runtime builds, BENCH and ACTIVE evidence were not pruned. Final tests were rerun successfully afterward.

Remaining scope limits:

1. No validated audio repair, shader repair or production managed-runtime provider. Mono stays research-only. Later blockers can remain after any capability is restored.
2. Parsers recognize bounded generic evidence patterns, not every log format. Short-lived children may escape sampling; absent IDs/symbols remain unknown. No universal debugger or inferred PID joins.
3. Functional verification needs a supplied deterministic oracle. Window capture depends on permission, visibility, Space, geometry and display conditions. The PDF criterion covers document content, not every toolbar feature or long-running interaction.
4. Cloning and inventorying large prefixes consumes time and disk. Space must be reserved for the frozen experiment budget. Original prefix contents and catalog membership remain protected, but retained experiment copies need explicit evidence-aware housekeeping.
5. Schema-2 readers must handle the additive fields/version. Existing raw adapters remain schema 1. No held-out reliability, fix rate or generalization claim follows from this training regression pass.

## Before a frozen AWILINE-BENCH-002

**Ready: YES.** All requested implementation acceptance criteria pass. Remaining missing repairs are catalog/capability limits that the benchmark should measure honestly.

Before choosing or executing held-out inputs, freeze the committed Doctor/CLI and legacy adapter hashes; runtime builds/native dependencies; provider manifests and files; graphics catalog/binaries; capture tool/Python libraries; optional symbol tools and linked libraries; thresholds, ranking, timeouts, candidate/retry budgets and environment. Then preregister the independent sampling/exclusion protocol, complete program inputs/versions, clean starting prefixes, commands, fixed oracles/reference images/regions, metrics and stop rules. Reserve disk and establish the required visible desktop/permissions before execution. No tuning between programs; seal raw results before metrics/post-hoc research.
