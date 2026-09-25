# AWILINE-BENCH-001: post-hoc diagnosis postmortem

**Scope:** read-only analysis of S04, S05, S06, S07 and S09; no repairs or new Wine/Windows execution.

**Historical benchmark:** `9a35cb5`; evaluated Doctor: `df0111da47bdc0abe885972fd798b60830be2494`. This document is a new interpretation, not an amendment to the sealed benchmark.

**Main factor: diagnosis**, specifically loss of available evidence and failure to distinguish a known incident from the absence of a supported repair. Catalog coverage is an independent major barrier. The orchestration architecture does not need replacement, and no fundamental inability of Wine to run these programs has been established.

## Executive findings

- **S04:** a text/font crash had an address, module list and matching Wine exception. Doctor reduced it to an unknown dump. A FreeType-enabled runtime was already available, but its benefit remains untested.
- **S05/S06:** both hit the same FAudio mastering-voice problem after audio-driver initialization failed. These are not two proven graphics failures. The Wine wrapper ignores the underlying mastering-voice creation result; later source-voice creation dereferences a missing master. All frozen runtimes lack CoreAudio. Secondary font crashes complicate the evidence.
- **S07:** OpenGL renderer initialization succeeded, then a pixel shader failed to compile and the application exited 0. The fresh application log contains the failure chain; Doctor's artifact filter and diagnosis input omit it.
- **S09:** the managed bootstrap DLL is present on disk but disabled by `WINEDLLOVERRIDES=mscoree,mshtml=`. The CLR header and static import were already collected. The generic missing-dependency class is useful, but the component and effective loading policy are lost. No managed-runtime provider exists; copying one DLL is not a CLR installation.
- No case proves a launcher survived a dead application child. Two cases remained alive after a known failure, but this does not establish a new universal hang class. Process liveness, functional failure, visibility and oracle availability should be independent observations.

The original **4 WORKS / 5 FAILS / 1 UNKNOWN**, **0 candidates**, **0 fixes**, **7/10 raw UNKNOWN** and verdict **FAILED TO GENERALIZE** remain unchanged.

## Evidence discipline

Read: original reports and RunRecords, stdout/Wine logs, application logs, minidump headers, source/output filesystem and registry snapshots, process/window observations, Doctor source, frozen runtime/provider/graphics declarations, local Wine source, and primary upstream documentation/source. Static PE and minidump decoding only reads bytes; it does not load executable code.

No sample was relaunched. No Wine invocation, build, package installation, runtime probe, provider change, threshold adjustment or UI interaction was performed. Only this document and its companion [JSON](doctor-bench001-postmortem.json) are new deliverables. All BENCH-001 artifacts remain immutable. The JSON records exact evidence hashes, source locations, original seals, and the final integrity result.

Evidence root on the study host: `/Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/`. Paths below beginning with `runs/` or `observations/` are relative to that root. The original [benchmark report](AWILINE_DOCTOR_BLIND_BENCH_001.md), [machine report](doctor-blind-bench-001.json) and [evidence archive](doctor-blind-bench-001-evidence.zip) remain the historical record.

Confidence distinguishes **observed incident/locus** from **causal trigger** and **proposed remedy**. HIGH confidence in a crash address does not establish that changing one capability will make the whole application work.

### Versions and analysis commands

Version identities come from the sealed run records: Wine **11.0**, macOS **26.6.2 (25G83)** on Apple M2 arm64, Python **3.9.6**, Pillow **11.3.0**, NumPy **2.0.2**. No Wine version probe was rerun. Application versions are specified in the five case headings. Offline symbolication results were already sealed in `posthoc-symbolication.json`; this task read them and the corresponding source, without invoking a debugger or rerunning symbolication.

Read-only commands used include `rg -n` and `nl -ba`/`sed -n` for source/log inspection, native `python3` with JSON/hashlib/struct for recorded data and PE/minidump decoding, and these Git checks:

```sh
git status --short
git log -3 --oneline
git diff --exit-code 9a35cb5 -- doctor scripts src CMakeLists.txt docs/research/AWILINE_DOCTOR_BLIND_BENCH_001.md docs/research/doctor-blind-bench-001.json docs/research/doctor-blind-bench-001-evidence.zip
git diff --check
```

Integrity checks used native Python with `PYTHONDONTWRITEBYTECODE=1`, calling the existing pure `doctor.benchmark.verify_seal` and `assert_inventory` on the evaluator lock, raw-results inventory, registration/input inventories and judgment seal. These functions hash local files; they do not launch Wine. The postmortem's 50 referenced evidence files were also checked individually. Native Python file writes were restricted to the two new postmortem deliverables. No application or regression test suite was executed in this analysis-only task.

## Root-cause matrix

| Sample | Actual symptom | Available evidence | Doctor saw | Doctor missed | Likely root cause | Missing mechanism | Existing candidate possible? |
|---|---|---|---|---|---|---|---|
| S04 SumatraPDF | Toolbar startup crash; process survives until bound; PDF not verified | Crash text, dump, repeated AV, gdi32 load base, font-sizing log | Fatal dump; unknown module/address/class | Text crash format, x64 mapping, causal font context | Invalid glyph/font cache during string sizing; absent FreeType is a plausible trigger | Crash normalization and module correlation | **Yes, relevant FreeType runtime experiment**; no proven fix |
| S05 Neverball | AV before observed gameplay; debugger error cascade; timeout | XAudio load, no audio driver, AV address, 86 console-font errors after first fault | Unknown access violation | Primary audio fault versus secondary debugger failures | No audio endpoint/master, followed by FAudio null dereference | Incident ordering plus effective audio capability model | **No audio candidate**; font runtime would target secondary errors |
| S06 OpenTTD | Black window, audio crash, later font fault, exit 2 | JSON stack, XAudio load/base, no audio driver, capture, dump | Unknown fatal dump; nonzero exit | Named audio stack and later secondary text fault | Same FAudio master-voice failure as S05 | Structured stack normalization and multi-incident attribution | **No primary audio candidate**; FreeType may affect later crash UI only |
| S07 GpuTest | Renderer starts; shader compilation fails; shutdown with exit 0 | Fresh application log, GL/GLSL versions, shader error, terminal init failure | Exit-zero-unverified; no failure | Changed text log and functional initialization failure | Shader/compiler-language incompatibility in the observed native OpenGL path | Fresh-log ingestion plus stage-specific initialization diagnosis | **No relevant native OpenGL candidate** in D3D9 catalog |
| S09 KeePass | Loader exits 53 before managed entry | IL-only error, mscoree import/CLR header, disabled override, DLL files on disk | MISSING_DEPENDENCY; empty component list | IL-only diagnostic format, effective disablement, managed capability | Managed bootstrap disabled; usable CLR environment also not demonstrated | Requirement/capability reconciliation and explicit no-provider reason | **No**; app-local DLL providers do not supply a managed runtime |

## 1. S04 — SumatraPDF 3.6.1 x64

### Expected and observed

Expected: open the registered PDF with legible heading/subtitle and the ordered red/green/blue squares. Actual: toolbar initialization raises an access violation, invokes the application's crash handler, and remains alive until the 24-second bound (recorded 24.455 s). `exit_code=null` denotes harness termination, not a clean application exit. Captures at 4/12/20 seconds reject an eligible window as hidden/on another Space. Neither blank content nor a deadlocked event loop was observed.

### Failure chain

1. The correct registered PDF path is resolved; toolbar font size 11 is selected.
2. Wine records AV `c0000005` at `0x6ffffe16bc39`, read target `0x70` (`wine.log:239–271`). The first callback exception is ignored by Wine; a later occurrence reaches the crash handler. A first-chance exception alone would not prove fatal failure.
3. `sumatrapdfcrash.txt:21–23` names `gdi32.dll`; line 84 gives mapped base `0x6ffffe130000`. The resulting **RVA is `0x3bc39`**. The adjacent `01:...3ac39` notation is a section-relative address, not the module RVA.
4. Previously sealed offline symbolication resolves the RVA to `ScriptString_pSize`, local Wine `dlls/gdi32/uniscribe/usp10.c:3799`: accessing the first glyph cache's text metrics. Registers show a null value and the low invalid read address.
5. The crash handler attempts symbol download/report activity, fails to obtain symbols, and produces text plus a minidump. Later network errors are consequences, not the initial fault.

Static decoding of the dump confirms thread `0x24`, `c0000005`, the same IP and read target. Its standard module-list count is zero despite a reserved stream region. A dump-only mapper is insufficient here; the text module list and Wine load log supply the missing context. No full memory/debugger execution was required.

### Why Doctor loses the diagnosis

- `artifact_snapshot` finds crash-named files, but `FATAL_TEXT` does not match the report's `Exception: C0000005 EXCEPTION_ACCESS_VIOLATION` spelling. The `.dmp` is accepted by extension and then read as text, producing a generic fatal exception.
- `parse_crash_artifact` expects `at address 0x...` and `START-END: module`, not `Faulting IP: ...` and `Module: BASE SIZE NAME`.
- `symbolize` chooses `i386-windows` and an i686 tool regardless of actual module architecture. Its tools are found through PATH; the frozen PATH has no cross-addr2line/objdump, although post-hoc tools exist under `/opt/homebrew/bin`. This is an additional limitation, not the original parser failure.
- The module/address is therefore lost before the existing `TEXT_FONT` classifier and runtime-capability ranker can work.

**Hypothesis/confidence:** text/font cache crash **HIGH**; missing FreeType as the upstream trigger **MEDIUM**. `init_script_cache` has failure paths when font metrics are unavailable, and the baseline lacks FreeType, but no log proves the exact failed call/return. A further application bug or later blocker is not excluded.

**Frozen space:** the FreeType runtime is already compatible with x64 and enables a relevant capability. The necessary diagnostic information existed; a working repair has not been demonstrated. Gaps: `MISSING_SIGNAL` at normalization and interpretation, plus `ORACLE_LIMITATION` for confirming PDF display. This is not evidence for a Sumatra-specific rule.

## 2. S05 — Neverball 1.6.0 x86

### Expected and observed

Expected: load the bundled bumps course, showing ball, textured platform and HUD in two captures. Actual: unhandled read at `0x84`; no eligible window at 4/12/20 seconds; process still observed at the bound (24.782 s). There is no recorded child exit or proven deadlock.

### Failure chain

1. SDL and imported OpenGL libraries load. Loading `opengl32.dll` alone does not demonstrate a renderer/context or first frame.
2. `xaudio2_7.dll` loads at `0x78430000` (`wine.log:416`). `mmdevapi` immediately reports that none of the configured audio drivers initialized (line 418).
3. The first relevant AV is at `0x78441c64`, read `0x84` (lines 505–533). **RVA `0x11c64`** resolves to `FAudio_INTERNAL_VoiceOutputFrequency`, `FAudio_internal.c:1600`, dereferencing `audio->master`.
4. Wine starts debugger handling. Only afterward the log contains **86** console-font errors and **85** unhandled divide-by-zero notices. These are a diagnostic failure cascade; counting or classifying the most frequent message would target the wrong primary blocker.
5. The application log only reports startup and a locale warning. It contains no level-render evidence.

The tagged [Neverball startup source](https://raw.githubusercontent.com/Neverball/neverball/neverball-1.6.0/ball/main.c) calls audio initialization before video initialization and level loading. Its [audio code](https://raw.githubusercontent.com/Neverball/neverball/neverball-1.6.0/share/audio.c) uses `SDL_OpenAudio`. This supports a pre-video audio failure; the exact SDL/XAudio return sequence was not traced in this run.

### Why Doctor loses the diagnosis

The Wine line says `at address 78441C64` without `0x`; the parser misses it. The already recorded `loaddll` base is never joined to that event. `diagnose` receives only a generic crash with unknown subsystem, not the audio initialization chain. Although the legacy v0 code knows some AUDIO modules, the integrated `FailureEvidence` only admits three failure classes; an AUDIO result would be retained as an unhandled observation and demoted to UNKNOWN. Merely adding another regex would not create an audio candidate.

**Hypothesis/confidence:** audio failure locus **HIGH**; absent audio endpoint/master followed by unchecked failure propagation **HIGH as the leading explanation**, not an observed API-return trace. All frozen runtimes disable CoreAudio, and there is no audio driver/provider action. The secondary font problems may remain after audio progress.

**Gaps:** `MISSING_SIGNAL`/incident attribution, `MISSING_FAILURE_CLASS` in the supported action vocabulary, and `MISSING_PROVIDER`/runtime capability. The richer domain can be preserved without immediately creating a new top-level class. No graphics-output fix is justified by the absence of a window.

## 3. S06 — OpenTTD 15.3 x64

### Expected and observed

Expected: seeded new game with OpenGFX, visible terrain/objects and readable gameplay toolbar/status. Actual: a window titled OpenTTD 15.3, one black-client capture at about 4 s, a crash report, and exit 2 after 6.006 s. It did not remain hung through the 24-second bound.

### Failure chain

1. The crash configuration confirms **OpenGFX.9499** loaded, video driver **win32**, hardware acceleration disabled. `NoSound.2` is the selected sound asset set, not proof that the sound driver is disabled. `opengl32.dll` being loaded does not show that OpenGL rendering was selected.
2. `xaudio2_8.dll` loads at `0x6ffffc560000`; `mmdevapi` reports no initialized audio driver (`wine.log:232–235`).
3. AV at `0x6ffffc575a85`, read `0xdc` (lines 236–243), **RVA `0x15a85`**. The application's JSON stack already names `FAudio_INTERNAL_VoiceOutputFrequency → FAudio_CreateSourceVoice → IXAudio2Impl_CreateSourceVoice`.
4. Later, the same Wine log records a second AV at `0x6ffffe16bc39`, read `0x70` (lines 269–276), matching S04's gdi32 text-sizing locus. It follows the audio crash and is consistent with a crash-report/UI failure; the complete secondary caller stack is unavailable.
5. The process exits 2. The black frame is evidence of unmet functionality during initialization, not evidence of a wrong rendered scene.

The tagged [OpenTTD XAudio2 driver](https://raw.githubusercontent.com/OpenTTD/OpenTTD/15.3/src/sound/xaudio2_s.cpp) checks mastering-voice HRESULT before source-voice creation. The matching [Wine 11.0 wrapper](https://raw.githubusercontent.com/wine-mirror/wine/wine-11.0/dlls/xaudio2_7/xaudio_dll.c) discards the underlying FAudio mastering-voice result and returns success. Local FAudio source can return before creating a master when device details are unavailable, while its later source-voice path dereferences that master. This explains why an application checking HRESULT can still proceed into the observed fault. No patch is proposed or applied in this task.

The minidump exception stream differs from the live log/JSON: thread `0x24`, code `0xc0000025`, address zero. This must be reported as conflicting evidence, not overwrite the corroborated audio stack. The cause of this dump discrepancy is unproven; parsing binary dumps alone does not solve evidence reconciliation.

### Why Doctor loses the diagnosis

The structured JSON uses `EXCEPTION_ACCESS_VIOLATION` and `stacktrace`; neither is understood by the fatal-text gate/parser. The `.dmp` is accepted as a generic fatal artifact. Existing named symbols and module load ranges are ignored. `xaudio2_8` is also absent from v0's exact AUDIO-module list, and integrated normalization does not support AUDIO as an action class. A font candidate based only on the last exception would address a secondary symptom.

**Hypothesis/confidence:** audio crash and source-voice locus **HIGH**; missing endpoint/master plus discarded FAudio error **HIGH as the leading source-supported chain**. Exact return values require active confirmation. Secondary text fault **HIGH** as an event, **MEDIUM** as crash-UI attribution.

**Frozen space:** no runtime has CoreAudio; no audio provider/configuration action. Existing FreeType candidates may affect the secondary fault but are not established remedies for the first blocker. Gaps mirror S05. This is one shared mechanism across two applications, not two independent fixes.

## 4. S07 — GpuTest 0.7.0 x64 / PixMark Piano

### Expected and observed

Expected: recognizable Piano scene across two captures and nonzero frame/FPS or advancing frame evidence. Actual: initialization stops and the process exits **0 in 1.983 s**, before the first scheduled capture. No crash artifact and no observed child failure exist. Whether a short-lived window appeared cannot be determined from 4-second sampling.

### Failure chain

The new `_geeks3d_gputest_log.txt` records:

1. Optional OpenCL discovery fails and the GPU monitor finds no GPUs; initialization continues.
2. **OpenGL renderer init OK**, vsync control available, 153 extensions; Apple M2, OpenGL 2.1 Metal 90.5, GLSL 1.20 (lines 9–16).
3. Pixel shader compilation rejects a relational operation between `vec3` and `float` (lines 17–25).
4. Render-thread Piano initialization fails, engine shuts down, process exits (lines 27–29).

[GLSL 1.20 §5.9](https://registry.khronos.org/OpenGL/specs/gl/GLSLangSpec.1.20.pdf) restricts those relational operators to scalar expressions and specifies separate vector comparison functions. The log establishes a shader-language/compiler-path failure. It does not show the full submitted source or establish whether another implementation, source generator or compiler mode would accept it.

### Why Doctor misses even detection

- The filesystem diff correctly lists the new application log.
- `ARTIFACT_NAME` admits crash/exception names and `.log` suffixes, but this file ends `_log.txt`; it never becomes a changed candidate artifact for interpretation.
- Even a discovered plain application log is only tested for a few fatal-crash phrases. Shader errors and terminal initialization failure are outside that predicate.
- `diagnose` sees stdout plus Wine stderr, both without this functional-error text; it has no compiler/init-event parser.
- No built-in functional oracle was registered, and exit 0 alone correctly does not earn success. The result is `EXITED_ZERO_UNVERIFIED`, no failure class and UNKNOWN.

**Hypothesis/confidence:** shader compilation failure is **HIGH**. Exact root reason within shader generation/compiler compatibility is **MEDIUM**. Missing OpenCL, the count of extensions, and Wine's missing-Vulkan warning are not established causes. No framebuffer failure or pixel-output corruption was observed.

**Frozen space:** D3D9 backends are not native OpenGL shader fixes. Gaps: `MISSING_SIGNAL`, missing initialization semantics, `ORACLE_LIMITATION`, and `UNSUPPORTED_ACTION_SPACE`. A fundamental Wine limit is **not established**. Finding the failure must not trigger irrelevant D3D9 retries.

## 5. S09 — KeePass 2.61.1 managed PE32

### Expected and observed

Expected: legible main workspace/menus/toolbar; first-run prompts alone would be UNKNOWN. Actual: `fixup_imports_ilonly` reports `mscoree.dll` unavailable; loader reports `c0000135`; exit 53 after 1.336 s. No window or application-created file is recorded. The managed entry point was not reached.

### Failure chain and corrected interpretation

1. The already collected PE fingerprint has `clr_header=true` and the import `mscoree.dll`.
2. Read-only CLR header decoding yields metadata string `v2.0.50727`, CorFlags `0x9`, ILONLY true, 32BITREQUIRED and 32BITPREFERRED false. This PE32 is not evidence of a native-only x86 requirement or a demonstrated architecture mismatch.
3. The shipped configuration lists v4.0 and v2.0.50727 with legacy activation policy. Metadata version alone is not a reliable minimum framework version. [KeePass's official Wine instructions](https://keepass.info/help/v2/setup.html) require .NET 4.5 or higher.
4. Both system32 and syswow64 `mscoree.dll` files exist. The recorded environment explicitly sets `mscoree,mshtml=`; [Wine's documented override syntax](https://raw.githubusercontent.com/wine-mirror/wine/wine-11.0/tools/wine/wine.man.in) disables a DLL with an empty load order.
5. Wine's `fixup_imports_ilonly` attempts to load mscoree, reports the failure, and cannot install `_CorExeMain` as entry. Neither CLR selection nor managed code execution is evidenced.
6. Conventional `windows/mono` and `windows/Microsoft.NET` directories are absent and no managed-runtime installation is declared in the catalog. This supports a missing runtime environment but is not an exhaustive proof about every possible host/system Mono location. The immediate disabled-bootstrap blocker is already decisive.

### Why no candidate appears

The dependency regex recognizes `import_dll Library ... not found` and a particular `LoadLibrary` form, not the IL-only loader message. It falls back to `c0000135`, preserving a useful class with an **empty component list**. Static CLR/import metadata and the known override are not reconciled. `rank_provider_plans` returns immediately for an empty set.

Even with the component parsed, no provider supplies a usable managed environment. v1 providers are reviewed **app-local DLL closures**. They do not provision CLR, version policy, Windows Forms, registration or Wine-Mono activation. Microsoft's [CLR hosting documentation](https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/hosting/clrcreateinstance-function) also identifies mscoree as a hosting entry surface, not the entire framework. Removing the override alone is not a demonstrated fix.

**Confidence:** disabled managed bootstrap and missing matching provider **HIGH**; a specific successful .NET/Wine-Mono remedy **unverified**. This is **not a pure diagnosis failure**: `MISSING_SIGNAL`/policy interpretation, `CONFIGURATION_DISABLED_CAPABILITY`, and `MISSING_PROVIDER`/catalog coverage overlap. No fundamental Wine or architecture limit is established.

## 6. Process state, windows and functional state

| Case | Process observation | Window/frame evidence | Functional failure independent of exit? | What is not established |
|---|---|---|---|---|
| S04 | Alive at 4/12/20 s, then harness timeout | Eligible but hidden/off-Space; raw visibility null | Yes: application crash handler/dump + AV | Deadlock, blank visible page, dead child |
| S05 | Alive at 4/12/20 s, then timeout | No eligible window at those samples | Yes: primary unhandled AV | Full child lifecycle, graphics device failure |
| S06 | Visible at 4 s, exits 2 around 6 s | One black client frame; 3 eligible windows in capture metadata | Yes: audio JSON stack/AV | Sustained black rendering, GPU init failure, hang |
| S07 | Exits 0 before 2 s | No observation before exit | Yes: fresh shader/init-failure log | No-window-ever, failed device/context creation |
| S09 | Loader exits 53 before 1.4 s | No sampled window | Yes: managed bootstrap loader failure | GUI hang, rendering failure, architecture mismatch |

All raw `subprocesses` arrays contain only one observed host process. Polling is best effort, and Wine debugger activity is visible in S05's log despite missing detailed child lifecycles. The arrays are a last-observed PID/parent/command map: no child exit codes, first/last-seen times or guest-to-host mapping. Root-process polling controls the deadline; a detached or short-lived child can be missed. This is a coverage limitation, **not evidence that a launcher-child failure caused these five outcomes**. Wine's default hexadecimal log prefix must not be assumed to be a host PID; distinguish guest thread/process IDs explicitly.

### Do not add PROCESS_ALIVE_BUT_FUNCTIONALLY_FAILED as a root-cause class

S04/S05 support the **state combination** “process alive after a confirmed incident.” They do not support a new shared cause. S07 has the opposite lifecycle and the same unmet functional goal. Represent independent axes instead:

- Process: running / exited / harness-terminated; exit/signal and observation interval.
- Incident: none observed / confirmed / unresolved, with subsystem and stage.
- Window observation: observed / absent in a sampled interval / unavailable, with reason.
- Functional result: PASS / FAIL / UNKNOWN, tied to an independently defined criterion.
- Candidate coverage: match available / none compatible / unsupported action / insufficient evidence.

A timeout, low CPU, window title, empty screenshot or lack of changes cannot alone promote UNKNOWN to FAIL. Likewise, a removed crash or longer lifetime cannot establish functional PASS.

## 7. Why v2 GRAPHICS_OUTPUT did not activate

There are four separate gates, all relevant to interpreting these results:

1. `doctor/engine.py:135–150` loads graphics backends only when the built-in oracle kind is `graphics`; all five cases have `oracle=null` and `registration.graphics_candidates=[]`. The catalog was frozen, but not loaded into those runs' graphics path. External benchmark captures were not feedback into Doctor.
2. v2 expects fresh application-produced `graphics-signals.json`, including device/window creation and frame count, plus a registered fixed scene/reference. Unknown apps were not modified to emit this telemetry. No score could honestly be manufactured from their windows.
3. Even on that path, `classify_graphics` distinguishes GRAPHICS_INIT and UNMEASURABLE from GRAPHICS_OUTPUT. The integrated model demotes unsupported labels to UNKNOWN. Ranking is currently gated on GRAPHICS_OUTPUT and a selected backend.
4. Available backends declare D3D9 support. GpuTest's observed OpenGL path is not an API match; the games' primary blockers are audio, and OpenTTD reports win32 video with acceleration disabled.

Thus the absence of GRAPHICS_OUTPUT here is not evidence that the frozen pixel threshold failed. The controlled v2 image comparison remains useful within its scope.

| Observation kind | BENCH-001 evidence | Honest interpretation |
|---|---|---|
| Incorrect rendered output versus valid reference | None of these five | No pixel-quality classification available |
| No rendering observed | S05; S07 before first capture | Distinguish absent observation from zero presented frames |
| Failed initialization | S07 shader stage; S05/S06 audio stage; S09 loader stage | Preserve subsystem/stage, not one graphics bucket |
| Window without useful frame | S06 at one time point | Corroborate with failure chain; blackness is not a root cause |
| Capture unavailable | S04; S03 control case | Observation failure stays separate from program failure |

## 8. Generic signals: value, noise and cost

Costs are engineering/collection estimates, not measured performance. Collection remains bounded and prefix-scoped; provenance and freshness are required.

| Signal | Existing evidence/coverage | Signal-to-noise and failure risk | Cost / recommendation |
|---|---|---|---|
| Root exit, signal, timing | Present; S07 proves exit 0 is insufficient | High for explicit termination, weak for functionality | LOW; retain |
| Process tree/lifecycle | Sampled PID map; no exits/timestamps | Useful for attribution; absence does not prove no child | MEDIUM; add first/last-seen and provenance before deeper tracing |
| Loaded modules and bases | Already in +loaddll logs | High for address mapping; import/load does not prove API use | LOW–MEDIUM; normalize existing data |
| DLL load failures | S09 explicit but unmatched spelling | High when terminal and correlated; optional failed loads can be benign | LOW–MEDIUM; include policy/static PE context |
| Structured crash text/dump | S04/S06; artifacts can conflict | High for confirmed incidents; first-chance exceptions and corrupted/partial dumps require care | MEDIUM for bounded parsers; defer full debugger/unwinding framework |
| Fresh application text logs | S07 decisive; currently skipped by filename | High for corroborated terminal init failure; avoid generic “error” keyword rules | MEDIUM; inspect bounded new/changed text by content/type, not app filename |
| Window count/title/lifetime | Partial root-only data, one external count | Useful observability; title is not success, hidden != absent | MEDIUM; attach observation interval and availability reason |
| First meaningful frame | Only registered external criteria; no generic meaning detector | High with oracle, low without it; static/black scenes can be valid | HIGH for a generic solution; retain explicit oracles, no universal entropy classifier |
| CPU activity | Not collected | LOW diagnostic specificity: idle UI, busy loading and deadlock overlap | LOW collection / HIGH inference risk; optional context, not verdict |
| stderr/Wine debug channels | +seh,+loaddll already sufficient for several misses | Mixed: Vulkan/RPC warnings appear in passing controls too | LOW for current normalization; extra tracing MEDIUM–HIGH volume and perturbation |
| Filesystem delta | Present; catches S07 log and S04/S06 dumps | Useful freshness anchor; caches/logs/settings are not functional progress | LOW incremental cost using existing inventory |
| Registry delta | All five have changes; S09 only system.reg | Mostly weak for progress; overrides/install state may be relevant | MEDIUM semantic interpretation; no raw hash-to-success heuristic |
| Repeated event signatures | S05 debugger cascade; S04 repeated AV | Useful deduplication and ordering; repetition alone is not causality | LOW–MEDIUM; retain counts and earliest fatal event separately |
| Graphics-init events/API errors | S07 app log; no general API trace | Strong with terminal stage evidence, noisy for fallback attempts | MEDIUM; bounded normalization before any new instrumentation |

**Negative controls matter:** missing-Vulkan and RPC exception messages appear in baseline-compatible S01/S02/S08/S10 too. S07 logs optional OpenCL discovery failure yet proceeds to successful GL initialization. S05's dominant console-font errors occur after its audio AV. Any global `err:`/missing-DLL/flat-frame classifier would create misleading diagnoses.

## 9. Minimal shared mechanisms and priority

Three mechanisms cover the evidence without one class per application:

| Priority / mechanism | Generality | Evidence | Implementation cost | False-positive risk | Potential BENCH-001 impact |
|---|---|---|---|---|---|
| **P0 M1 — provenance-preserving incident normalization** | Native crashes, structured reports, loader logs across x86/x64 | Strong: S04/S05/S06 lose existing crash context; S07 fresh text is missed | MEDIUM; full symbolic debugger would be HIGH and is excluded | LOW for explicit fatal facts; MEDIUM for causal ordering | Recover three crash loci; ingest S07 log; avoid secondary-fault misranking |
| **P1 M2 — initialization requirements versus effective capabilities** | Managed bootstrap, audio endpoint/device startup, shader compilation | Strong: terminal errors and configuration already available in S05/S06/S07/S09 | MEDIUM for diagnosis/coverage reporting; new runtime providers separate HIGH work | MEDIUM; optional components/fallbacks must not be called terminal | Precise “known blocker, no compatible action”; one plausible existing S04 runtime match after M1 |
| **P2 M3 — orthogonal lifecycle, observability and functional verification** | GUI, games, short-lived tools and launchers | Strong need to separate states; weak evidence for actual child-root causality here | MEDIUM for structured observations; generic functional verifier HIGH and not proposed | LOW if unavailable stays UNKNOWN; HIGH for blind window/CPU heuristics | Honest S04/S05 timeout state, S06 blank-frame context, S07 exit-zero failure; preserve S03/S08 distinctions |

Generality describes mechanisms, not a claimed number of applications fixed. M1/M2 could produce informative diagnoses for all five; **only S04 has an evidenced relevant existing primary candidate**. No predicted verified-fix percentage is defensible. M3 provides the ability to evaluate progress without false success; it does not repair audio, CLR or shader problems.

## 10. Attribution: do not invent a percentage partition

The categories overlap and no intervention was run. The following are sample coverage counts, **not additive causal percentages**:

| Factor | What the evidence permits |
|---|---|
| Diagnosis weakness | 4/5 failures have UNKNOWN class; the fifth loses its component/policy context. Useful class rate remains the historical 1/4 detected. |
| Knowledge/catalog/action gap | No relevant primary remedy evidenced for 4/5 (audio ×2, native OpenGL, managed runtime). This includes action scope and configured capability, not merely missing recipe text. |
| Functional verification | 5/5 have no built-in functional oracle; external criteria still establish failure. S03/S08 separately demonstrate observation/automatic-verification gaps. |
| Experiment execution | 0 candidate retries: effectiveness cannot be measured. Absence of observed execution faults is not proof the executor is sufficient. |
| Fundamental Wine limitation | 0 proven irreducible incompatibilities. A concrete Wine error-propagation defect and a shader-language boundary are not proof of an unfixable platform limit. |

**Chosen main factor: diagnostic.** The current pipeline has enough raw material to identify several blockers but loses it before matching. A broad architectural rewrite is not supported. However, a diagnosis-only iteration must not promise repairs: audio and managed-runtime capability/action coverage would still be absent, and the shader case has no evidenced candidate. This refines the earlier post-hoc interpretation without changing any historical metric.

## 11. Minimal Doctor vNext plan — design only

**Goal:** preserve and explain failures generically, select only technically compatible actions, and verify functionality independently.

**Architecture:** keep the integrated runner and v0/v1/v2 adapters. Add a small pure normalization layer and explicit diagnostic/coverage details to existing records; do not build a second orchestration engine. Future schema changes must remain backward-readable for old reports.

**Tech stack:** existing Python/C++ CLI bridge, static PE inspection, current Wine logs and macOS capture helper. No LLM dependency, remote fixer or new package is needed for the first diagnostic tranche.

```mermaid
flowchart LR
  S[Existing logs, deltas, process and window observations] --> N[Bounded normalization with source references]
  N --> F[Incident: domain, stage, confidence and causal order]
  F --> C[Requirements matched against effective capabilities]
  C -->|compatible action| E[Existing isolated experiment runner]
  C -->|no supported action| U[Explain gap; preserve UNKNOWN outcome]
  E --> V[Independent functional oracle and existing comparison]
```

### Signal → Normalization

Proposed new `doctor/signals.py`: pure parsers over bounded bytes/JSON supplied by the collector; no subprocess launch, payload installation or network lookup. Preserve source path/hash and line/byte range, run freshness, guest architecture, exception code/IP, module base/RVA, and whether the source is a live log, application report or dump. A path may locate evidence but cannot be a rule keyed to application identity. Bound data before reading; do not trust executable-supplied paths outside the clone.

Start with already present module-load records, fatal event forms and structured stack/module fields. Normalize multiple formats by their structure. Keep contradictory sources and secondary incidents; never silently choose the last or most frequent error. Symbolication is optional enrichment using a declared, versioned tool path and matching module architecture; a stable module/RVA is useful when symbols are unavailable. No full debugger is necessary for this milestone.

### Normalization → Failure model

Proposed `doctor/diagnosis.py`: consume normalized facts plus existing PE/environment evidence. Record domain, stage, observed failure status, confidence, unmet requirement and competing explanation. Keep the existing top-level failure/outcome vocabulary initially; unsupported domains can carry detailed evidence under UNKNOWN. Do not lose an AUDIO or shader-init diagnosis just because no action class exists.

Require a terminal error or independent failed criterion before treating a subsystem message as a functional failure. Mark first-chance/recovered exceptions, optional-library failure, missing capture and unsupported observation separately. S07 demonstrates a graphics pipeline **shader stage** failure after successful context/renderer initialization, not a device-creation failure.

### Failure model → Candidate matching

Extend the existing matcher only to consume explicit requirements and report rejection/coverage reasons: evidence insufficient, capability disabled by current policy, provider absent, architecture/API mismatch, or action type unsupported. Reuse current ranking and provider closure checks when requirements fit.

For managed code, reconcile PE CLR metadata, activation configuration, effective DLL overrides and declared installed runtime capability. Do not equate an existing mscoree file with a working CLR or an arbitrary mscoree DLL payload with a complete installation. For audio, distinguish compiled support, loadable driver, endpoint availability and successful initialization. For graphics, use the observed API and stage, never the application's game/demo label.

Provider expansion is a separate reviewed stage after confirmation, with source/license/hash and installation/verification semantics. It must not be smuggled into the parser milestone or implemented as these five applications' recipes.

### Candidate → Experiment

Preserve `doctor/isolation.py`, cloning, source fingerprints, bounded retry budgets, prefix-scoped cleanup and no production promotion. Preserve v0 runtime capability ranking, v1 DLL closure/architecture checks, and the existing experiment/outcome records. Keep `awiline run` and GUI paths unchanged.

### Experiment → Verification

Retain byte oracles and v2's registered fixed-scene scoring/capture thresholds unchanged within their existing scope. Preserve capture-unavailable behavior. Add explicit lifecycle/functional state without translating “still alive”, “no new crash”, or “black pixels” into success.

Where the application stays open, success needs a registered milestone and explicit planned termination semantics; a harness timeout is not itself that milestone. Where only a blocker disappears, report progress with its limited scope and require the functional oracle for VERIFIED_SUCCESS. Exact comparison behavior must be specified and tested before the next freeze; do not silently alter the old study's outcomes.

## 12. Next implementation order and validation plan

This section is a handoff plan only. Implementation and active experiments are not authorized by this task. BENCH-001 is now a **training/regression set**, never fresh evidence of generalization.

### Step 1 — offline incident fixtures and M1

Future files: create `doctor/signals.py`; extend `tests/scripts/test_doctor_subsystem.py`; create a separate `tests/fixtures/doctor-diagnostics/` collection copied from or reduced from immutable evidence. Record provenance; do not edit the originals.

- [ ] Add independent fixtures for x64 `Faulting IP` plus module table, Wine AV without a `0x` prefix plus module load base, structured JSON stack, empty/contradictory dump metadata, and primary AV followed by debugger faults.
- [ ] Assert S04 module/RVA and text domain; S05/S06 audio locus and incident order; no promotion of debugger-font messages to primary cause.
- [ ] Rename executable/report filenames, relocate clone roots, change ASLR bases while preserving RVAs, and reorder unrelated diagnostic lines. Expected diagnosis must be invariant. These tests detect app/hash/path recipes.
- [ ] Add counterexamples: handled first-chance AV, empty/partial dump, stale shipped log, binary content, huge file, path escape and duplicate repeated events. No invented certainty or unbounded reads.
- [ ] Implement the smallest normalizer and integrate through `doctor/engine.py`; retain raw legacy records. Run the existing Python test file with `PYTHONDONTWRITEBYTECODE=1 python3 tests/scripts/test_doctor_subsystem.py` and existing v0/v1/v2 pure tests; inspect their actual assertions rather than claim runtime certification.

### Step 2 — M2 diagnosis and coverage, without providers

Future files: create `doctor/diagnosis.py`; extend `doctor/models.py`, `doctor/engine.py`, `doctor/manifests.py` only where necessary; retain legacy scripts as reference/regression mechanisms.

- [ ] S07 fixture: renderer OK → shader error → terminal init failure → exit 0 yields known functional failure/domain-stage evidence, with no D3D9 candidate.
- [ ] Counterexample: shader compile error followed by successful fallback and a passed independent criterion must not be treated as terminal failure solely because of the error line. Optional OpenCL discovery failure alone is not a required dependency.
- [ ] S09 fixture: CLR header/import + existing DLL + disabling override yields managed-bootstrap-disabled detail and named component. Keep MISSING_DEPENDENCY for compatibility, with reason-specific coverage; do not suggest copying a DLL.
- [ ] Counterexamples: ordinary native dependency, CLR-looking filename without CLR metadata, PE32 IL-only with no 32-bit requirement, unknown runtime installation state, incompatible API/architecture provider. Missing evidence must remain unknown.
- [ ] Audio fixtures: failed driver initialization + corroborated XAudio crash yields audio-init failure; warning followed by successful fallback does not. Assert no audio candidate with the frozen three runtimes.
- [ ] Keep existing outcomes backward-readable and zero changes to ordinary Awiline run/GUI behavior.

### Step 3 — M3 lifecycle/verification contract

Future files: evolve existing v1 observation integration in `doctor/engine.py`/`doctor/models.py`; change `scripts/doctor-capture-window.swift` only if interval/availability metadata cannot be preserved by the adapter. Do not duplicate v2 image scoring.

- [ ] Unit fixtures distinguish process-running-after-crash, exit-zero-functional-failure, user/registered termination, harness timeout, hidden window and unavailable capture.
- [ ] Add a synthetic timeline of child failure while launcher lives, detached child and very short child. Label sampling gaps honestly. These are prospective tests, not claims that BENCH-001 exhibited them.
- [ ] Preserve S03 as unobserved and S08's external success versus raw Doctor UNKNOWN when replaying the historical records. Retrospective interpretation is separate from the sealed report.
- [ ] Assert that missing screenshots, low CPU, unchanged files and flat images cannot alone trigger fix selection or VERIFIED_SUCCESS.

### Step 4 — separately authorized active validation

Only after explicit permission for the experiments below: use new temporary prefixes and a new output namespace, record every run/condition, and retain historical S04/S05/S06/S07/S09 as internal regressions. No active validation may write into BENCH-001.

Expected **diagnostic** internal targets: recover S04 font incident; recover primary audio incidents in S05/S06 despite secondary faults; recognize S07's terminal shader failure at exit 0; report S09's disabled bootstrap and absent matching capability. Target all five informative diagnoses with no false success. This is a training-set acceptance target, not a predicted repair rate.

Re-run ordinary CTest, Doctor v0/v1/v2 regressions and TrackMania preflight only during that later implementation/validation phase. This task does not execute or recertify them.

### Step 5 — freeze vNext, then select AWILINE-BENCH-002

- Freeze a new commit, CLI, normalized schema/rules, toolchain/symbol tools, candidate/runtime/provider catalogs, thresholds, budgets, capture policy and oracle definitions **before selecting program identities**.
- Preregister a new entirely held-out set, distribution and independently checkable criteria. Select no BENCH-002 identities now. Do not reuse these five or any v0/v1/v2/training identities as held-out.
- Report both frozen class/outcome metrics and richer diagnosis/coverage metrics. Predefine the useful-diagnosis denominator so adding labels cannot inflate it after results.
- Proposed operational acceptance gates, to finalize before selection: no false VERIFIED_SUCCESS or source-bottle mutation; all negative synthetic controls retained; useful actionable diagnosis in at least 70% of confirmed failed baselines; meaningful progress in at least two failed programs with different mechanisms, including at least one independently verified fix; no selected regression/irrelevant recommendation in a ten-case pilot. If there are fewer than three confirmed failed baselines, report insufficient repair evidence rather than change the sample after seeing outcomes.
- Keep candidate/experiment budgets fixed across programs. Seal all raw results and preregistered metrics before further post-hoc work. No repair tuning between samples.

These gates define an engineering decision for the next study, not statistical proof that two different small purposive samples are directly comparable. A diagnostic-only release can improve explanation coverage while still failing to demonstrate repair generalization.

## 13. What not to build

- No executable-name, hash or path-based recipes; no app-specific sound flags as Doctor rules.
- No generic PROCESS_ALIVE_BUT_FUNCTIONALLY_FAILED class replacing causal evidence.
- No rule that every `err:`, failed optional DLL load, timeout or black screenshot means a repairable graphics failure.
- No global Vulkan/DXVK retry for any game, and no assumption that a loaded graphics DLL proves active backend use.
- No single-DLL “.NET provider”; no automatic network fix lookup/LLM dependency inside Doctor.
- No universal semantic frame recognizer, full debugger/unwinder or complete process tracing platform for this first tranche.
- No wholesale architecture rewrite, production-bottle changes or retrospective edits to BENCH-001.
- No claims of successful repairs from the hypotheses in this document.

## 14. ACTIVE EXPERIMENTS REQUIRED

Read-only analysis is complete. The following would distinguish remaining hypotheses; **none was run, and work stops here after the report**.

| Experiment requiring separate authorization | Controlled comparison | Evidence to collect / decision |
|---|---|---|
| **E1: text/font trigger** | S04 in new clones, baseline versus existing FreeType runtime only; same document and visible desktop | Font/cache incident and registered PDF criterion. Determine blocker removal versus complete function; keep secondary issues. |
| **E2: shared audio chain** | Synthetic XAudio2 2.7/2.8 initialization on baseline; then a separately built/reviewed audio-capable runtime with other capabilities held constant | Driver/endpoint enumeration, mastering/source-voice HRESULTs and first fault. Test whether ignored mastering failure explains both game crashes. Do not patch Wine first. |
| **E2b: internal game regression after E2** | S05/S06 on matched audio conditions, unchanged app arguments/assets; separate font condition only if needed | Primary audio blocker, subsequent text failures, independently observed gameplay milestone. Audio-off application flags would only be explicit experimental controls, not generic repairs. |
| **E3: native GL shader compatibility** | Minimal extracted/reconstructed failing operation under the observed GLSL/context, then a compliant control; alternative backend only if it truly supports native OpenGL | Exact submitted shader, compiler/linker logs, API/context versions and whether a meaningful frame is reached. This tests shader validity/driver tolerance, not D3D9 translation. |
| **E4: managed activation** | New clone with current override versus only mscoree enabled; then a separate verified managed-runtime environment, one change at a time | Distinguish disabled bootstrap from absent CLR, version/Windows Forms requirements and actual main-window criterion. No expectation that removing the override alone succeeds. |
| **E5: prospective observation validation** | Synthetic native parent/child, handled crash, delayed frame, static valid scene and exit-zero failure | Verify sampling/attribution/functional state and measurement overhead. No claim these patterns were all observed in BENCH-001. |

Prerequisites for every active run: explicit future authorization, registered hypothesis/conditions/budget/oracle, known source/license of any added component, explicit temporary WINEPREFIX, and a new evidence location. These are proposed experiments, not commands issued by this task.

## Final read-only verification

- Evaluator seal and all **55,365** frozen inventory entries: **PASS**.
- Raw-results seal and all **47,379** inventory entries: **PASS**.
- Registration seal, 14 direct inputs and **23,729** prefix entries: **PASS**.
- Original judgment/metrics seal: **PASS**; historical results unchanged.
- All **50** specifically referenced evidence-file hashes: **PASS**.
- Git comparison against `9a35cb5`: no tracked Doctor/product/benchmark artifact changes. Only the two new postmortem files are present; HEAD remains `9a35cb5`.
- Document/JSON consistency, local links and whitespace: **PASS**.
- Windows/Wine invocations, sample reruns, active experiments and implementation changes in this task: **0**.

## Final answer

The main limitation is **diagnostic**, with substantial **knowledge/catalog and effective-configuration gaps** that would remain after better classification. Existing raw data already reveals three crash loci, a terminal shader failure and a managed-loader blocker; Doctor discards or cannot combine that data. There is no evidence requiring a new orchestration architecture or proving a fundamental Wine ceiling. The next step is a small normalization/diagnosis layer and honest capability/verification reporting, followed by separately authorized validation — not immediate fixes for these five programs.
