# Awiline Doctor — Active Experiments 001

## EXPERIMENT STATUS

**COMPLETE WITH EXPLICIT LIMITATIONS.** All five requested cases were addressed. Seventeen isolated Windows launches include original application conditions, one Mono installation, a managed trace follow-up, and generic controls. No Doctor vNext implementation was performed.

The matched audio-capability A/B for S05/S06 is **CAPABILITY_NOT_AVAILABLE**. The shared failure mechanism is strongly supported by real application traces and reproduced by generic controls; an audio repair was not tested.

This is post-hoc research using known training fixtures. It is not a blind benchmark, a new fix-rate measurement, or evidence of held-out generalization. BENCH-001 remains **FAILED TO GENERALIZE** with its original metrics.

### Starting state and boundaries

- Frozen Doctor: `df0111da47bdc0abe885972fd798b60830be2494`.
- Historical results commit: `9a35cb5`.
- The completed postmortem was committed first as **`4d890f2`**, `Document BENCH-001 diagnostic root-cause postmortem`; git status was then clean.
- Original evaluator, registration, raw-result and assessment seals were verified and saved before the first launch, then verified again after all launches.
- Workspace: `/Users/alibi/Documents/Awiline/.awiline-dev/experiments/AWILINE-ACTIVE-001/`.
- Every launch used a new sanitized clone with explicit `WINEPREFIX`, isolated `HOME`/temporary directory and no outgoing host drive mappings. Original registered bottles and inputs were read only. APFS clones were created through the existing isolation helpers.
- Production `doctor/`, scripts, CLI/GUI, candidate catalogs, providers, thresholds, ranking and historical benchmark artifacts were unchanged. BENCH-002 was neither selected nor run.

The [machine-readable report](doctor-active-experiments-001.json) records all commands, environments, runtime/input fingerprints, results and evidence hashes. Raw data and fixture sources remain in the separate research workspace.

## Root cause table

| Sample | Hypothesis | Controlled variable | Baseline | Variant/control | Result | Causality confidence |
|---|---|---|---|---|---|---|
| **S04 SumatraPDF** | Missing FreeType causes the string-sizing crash | Existing Wine 11 baseline → Wine 11 with FreeType only | `gdi32!ScriptString_pSize` AV, crash dialog/dump | No original AV; registered PDF criterion passes at 12 and 20 seconds | **CONFIRMED / CAUSAL_CONFIRMED** | High for this host/scenario pair |
| **S05 Neverball** | No usable audio endpoint leads to failed master initialization and a source-voice AV | Baseline trace; generic direct FAudio versus XAudio2.7 wrapper control | Primary audio AV then debugger/font cascade | Zero endpoints; direct master error; wrapper reports success; source faults at matching RVA | **SUPPORTED** for app causal hypothesis; generic mechanism **CONFIRMED**; repair **NOT TESTABLE** | High correspondence; no restored-audio intervention |
| **S06 OpenTTD** | Same generic master/source failure; black frame is insufficient diagnosis | Baseline trace and XAudio2.8 control | Primary audio AV, later GDI AV, black capture, exit 2 | Same zero-endpoint/error-propagation/source-AV chain | **SUPPORTED**; generic mechanism **CONFIRMED**; repair **NOT TESTABLE** | High shared-mechanism evidence |
| **S07 GpuTest** | Context succeeds; fragment compilation fails; renderer stops with exit 0 | Equivalent invalid/valid fragment expressions inside one control context | Compiler error, terminal renderer initialization failure, exit 0 | Invalid expression rejected; valid control compiles/links and renders verified pixel | **CONFIRMED** | High for the failure stage and equivalent operation; no application repair |
| **S09 KeePass** | Disabled bootstrap and absent CLR are separate blockers | A disabled override; B override only; C B + local Mono | IL-only loader failure, exit 53 | B: missing Mono, exit 255. C: managed Main entered, then new font failure | **CONFIRMED** | High for sequential blockers; full functional success not reached |

## E1 — SumatraPDF / TEXT-FONT

### Design

`E1-A` and `E1-B` began with **identical complete prefix inventories**, the same executable hash, `benchmark.pdf`, arguments and DLL overrides. A used `wine-11.0-rosetta`; B used the existing `wine-11.0-freetype` runtime. Both report Wine 11.0.

The declared capability difference is exactly `freetype: false → true`. The generated `config.h` diff contains only `HAVE_FT2BUILD_H` and `SONAME_LIBFREETYPE`. B uses FreeType 2.14.3. No fonts, PDF contents, application configuration or other candidate were added. These are separately built binaries, so this is a controlled runtime-capability comparison rather than a switch inside one identical binary.

### Observations

- **A:** `CreateToolbar` precedes AV at `0x6ffffe16bc39`, read `0x70`. Module base gives **gdi32 RVA `0x3bc39`**, symbolicated against the frozen x64 module as `ScriptString_pSize`, `usp10.c:3799`. Fresh application crash text and minidump are retained. Captures show the crash dialog.
- **B:** no corresponding AV or fresh crash artifact; stdout records successful loading of the one-page PDF. Both visible captures show readable **AWILINE-BENCH-001**, **PDF rendering: text and three colors**, and red, green, blue squares in order. The images were visually inspected.
- Both remained alive until the planned 24-second observation bound. The recorded natural exit is `null`, with harness termination `-15`; total durations including cleanup were 26.001 and 26.596 seconds. Timeout is not the success criterion.

**Result: CAUSAL_CONFIRMED.** The existing FreeType candidate removed the original crash and passed the registered PDF scenario. This is one observed working repair. It does not establish every PDF feature, a clean natural exit, or generalization. Minor toolbar/icon rendering imperfections remain outside the registered document criterion.

Evidence: `runs/E1-A/{stdout.txt,wine.log,fresh-artifacts/}`, `runs/E1-B/{stdout.txt,capture-12s-pid11703.png,capture-20s-pid11703.png}`, `freetype-config.diff`, `symbolication.json`.

## E2 / E3 — Neverball and OpenTTD / AUDIO

### Available capability

All inspected local Awiline Wine builds omit a usable audio driver. The three frozen runtimes explicitly disable CoreAudio and the other relevant drivers. Runtime traces try `pulse,alsa,oss,coreaudio`; each load fails and no driver is selected.

A separate reference bundle does contain `winecoreaudio.so`. Its metadata identifies another Wine source revision, toolchain and multiple Wine patches/capabilities. It is **not** a matched audio-only candidate. Neither its components nor its entire runtime were substituted as purported causal proof. Preparing a matched audio-capable Wine build would be additional engineering; it was not undertaken.

Therefore the requested audio-restoration A/B is **CAPABILITY_NOT_AVAILABLE**, with no claim that audio restoration would fix either entire application.

### Real application observations

- `E2-A`, Neverball 1.6.0 x86: unavailable drivers → XAudio2.7 master creation call → source creation call → AV in **`xaudio2_7!FAudio_INTERNAL_VoiceOutputFrequency`, RVA `0x11c64`, read `0x84`**. Debugger/font errors occur later. The process remained until the 24-second bound; no gameplay verification.
- `E3-A`, OpenTTD 15.3 x64: unavailable drivers → XAudio2.8 master/source calls → AV at **RVA `0x15a85`, read `0xdc`**, in the same FAudio function. A later `gdi32!ScriptString_pSize` AV is retained separately. Exit **2**, total 7.111 seconds. One captured client area was black; no meaningful gameplay frame was established.

The application logs demonstrate call ordering, but do not expose every internal return value. No source-voice HRESULT is invented: that call faults before returning.

### Generic HRESULT controls

`audio_probe.cpp` was compiled for x86 and x64 and linked against the **unchanged frozen `libfaudio.a`** for each architecture. No Wine or FAudio source was patched or rebuilt. It enumerates active MMDevice endpoints, calls FAudio directly, then calls the public XAudio2 wrapper. A vectored handler records the source fault's module/RVA and terminates the control with 90 to avoid a debugger cascade.

| Observation | x86 / XAudio2.7 | x64 / XAudio2.8 |
|---|---|---|
| MMDevice enumeration | `S_OK`, **0 endpoints** | `S_OK`, **0 endpoints** |
| Direct FAudio device details | `0x88960001` | `0x88960001` |
| Direct common FAudio master call | `0x88960001`, null master | `0x88960001`, null master |
| Public XAudio master call | **`S_OK`**, non-null wrapper | **`S_OK`**, non-null wrapper |
| Public source call | AV at matching `0x11c64`; no returned HRESULT | AV at matching `0x15a85`; no returned HRESULT |

The existing Wine wrapper source discards the FAudio master return and reports `S_OK`. The control **experimentally recovers the lost underlying error** and reproduces the downstream crash signature. For XAudio2.8, the direct control exercises the common master routine called by the version-8 path. It is not an internal-register trace of the original application.

**Conclusion:** S05 and S06 share one generic missing-endpoint/master-error propagation mechanism. This is stronger than postmortem source inference. It is not two successful repairs, and it does not eliminate possible later blockers.

Evidence: `audio-availability.json`, `runs/E2-A/wine.log:419`, `runs/E3-A/wine.log:252`, both `*-audio-probe/stdout.txt`, `fixtures/audio_probe.cpp`, `build-audio.json`, `symbolication.json`.

## E4 — GpuTest / shader stage

`E4-A` reran the original arguments with OpenGL/WGL diagnostic channels. The preserved fresh application log proves:

1. Renderer/context initialization succeeds.
2. Renderer is **Apple M2**, vendor Apple, **OpenGL 2.1 Metal - 90.5**, **GLSL 1.20**; application reports 153 extensions.
3. A pixel/fragment shader fails with the exact compiler diagnostic: **`'>' does not operate on 'vec3' and 'float'`**.
4. The render thread reports initialization failure, the engine shuts down and the application exits **0**.

Wine's API trace corroborates context creation, shader submission/compilation and retrieval of the failing shader's information log. The full submitted application shader was not extracted. No meaningful scene frame was observed; context creation or a cleared buffer would not satisfy the Piano scenario.

### Control

`shader_probe.c` creates a legacy WGL context through the same baseline Wine/native-GL path, prints versions and extension strings, and compiles two fragment variants **inside that one exact context**:

- `if (c > 0.0)` with `c` a `vec3`: compile status **0**, same compiler error.
- `if (all(greaterThan(c, vec3(0.0))))`: compile status **1**; link status **1**; a triangle renders and framebuffer readback is **RGBA 26,204,51,255**, `GL_NO_ERROR`.

The shared-context A/B isolates the offending operation from basic context/device/render-buffer support. This control's context matches API/vendor/renderer/version; it is not the original application's context handle. Readback verifies rendering before presentation. The desktop capture was unavailable, so no screenshot-based presentation claim is made.

**Conclusion: CONFIRMED failure chain and equivalent operation reproduction.** No GpuTest patch or replacement backend was attempted. The optional OpenCL load failure and GPU-monitor count zero precede successful GL initialization and are not treated as sufficient causes.

Evidence: `runs/E4-A/fresh-artifacts/drive_c/benchmark-app/GpuTest_Windows_x64_0.7.0/_geeks3d_gputest_log.txt`, `runs/E4-A/wine.log:2511`, `runs/E4-shader-control/stdout.txt`, `fixtures/shader_probe.c`.

## E5 — KeePass / disabled capability versus missing runtime

### Test A: override only

`E5-A` and `E5-B` start from identical prefix inventories and the same Wine build. Their effective environments differ only in the DLL override and required per-clone paths.

- **A:** `mscoree,mshtml=` disables the bootstrap DLL even though both architecture files exist. `fixup_imports_ilonly` fails; exit **53**.
- **B:** `mscoree=b;mshtml=` enables only builtin mscoree, leaving mshtml disabled. Bootstrap loads and reaches **`Wine Mono is not installed`**; exit **255**. No runtime was installed in B.

Thus the override is a real first blocker; removing it reveals a separate missing-runtime blocker. It does not fully fix KeePass.

### Test B: local managed runtime

The already cached **Wine Mono 10.4.1** MSI matched the Wine 11 embedded SHA-256:

`071f4b2887e1c97a11d791ff3d65be9429eed6dec4c2708888bfd546ba358e23`

Source: [official WineHQ package](https://dl.winehq.org/wine/wine-mono/10.4.1/wine-mono-10.4.1-x86.msi). Its mixed licensing is recorded from the [tagged upstream COPYING](https://raw.githubusercontent.com/wine-mono/wine-mono/wine-mono-10.4.1/COPYING): MIT/X11, LGPL and other component licenses; no proprietary native .NET package was installed. The [tagged project documentation](https://raw.githubusercontent.com/wine-mono/wine-mono/wine-mono-10.4.1/README.md) describes its use with Wine's builtin mscoree.

`E5-Mono-install` installs that MSI silently into a new clone, with exit **0** and retained installer log/files/registry changes. `E5-C` starts from a fresh clone of this candidate state with the same baseline Wine and B override. The candidate is research-only and was not added to any production catalog.

| Milestone | Observation |
|---|---|
| Bootstrap reached | **Yes**, builtin mscoree loads |
| CLR initialized | **Yes**, x64 libmono, mscorlib and domain initialization |
| Target managed Main entered | **Yes**, explicit `Program.Main` entry in a generic `WINE_MONO_TRACE=program` follow-up |
| Functional main window | **No verified workspace**; constructor fails with a new font error |

The follow-up `E5-C-trace` reveals **`System.ArgumentException: FontFamilyNotFound`** through GDI+/Windows Forms during the main form's menu construction, followed by the application's fatal-error handler. This is a new blocker after managed startup. Both C runs remained until their observation bounds; survival is not functional success.

The window was hidden/off-Space. A research foreground attempt arrived after the trace process ended and returned `not-found`; no prompt was dismissed or application state changed. No passwords or databases were used. FreeType was **not** combined with Mono, so the new font failure's remedy remains untested.

**Conclusion: both sequential blockers CONFIRMED; bootstrap and CLR progress observed; full application fix not demonstrated.** A managed PE32 running under the x64 CLR also cautions against diagnosing an architecture mismatch from its PE machine field alone.

Evidence: `mono_candidate.json`, `runs/E5-A/wine.log`, `runs/E5-B/wine.log:378`, `runs/E5-C/wine.log:382`, `runs/E5-C-trace/wine.log:409`, `runs/E5-C-trace/wine.log:2168`.

## GENERIC DIAGNOSTIC SIGNALS

These are proposed rules in prose, **not production code or new production failure classes**.

| Signal | Normalized incident | Required capability | Potential candidate class | Verification |
|---|---|---|---|---|
| Corroborated terminal font-sizing AV, mapped module/RVA, missing font backend | Text/font incident with provenance and architecture | Working font metrics/backend | Compatible existing FreeType runtime | Original signature absent **and** readable document criterion |
| Unavailable drivers/zero endpoints, failed master or matching primary source AV | Audio initialization incident; preserve underlying versus wrapper HRESULT and later cascade | Loadable driver, endpoint, valid master/source | Reviewed compatible audio-capable runtime/provider | Voice initialization succeeds and original scenario passes |
| Valid GL context, shader error, terminal renderer-init failure, even with exit 0 | Shader-stage failure, distinct from device/context failure | Observed shader-language/compiler compatibility | Only API-compatible reviewed graphics backend | Compile/link and meaningful frame; successful fallback must remain a positive control |
| CLR metadata/import, existing bootstrap DLL, disabling override, loader failure | Capability disabled at managed bootstrap | Enabled bootstrap, then compatible installed CLR | Separate reviewed override and managed-runtime actions | Bootstrap, CLR, target entry and functional GUI assessed separately |
| Parent alive/exit 0 after child fatal event or missing required marker | Process, incident and functional outcomes separated | Guest lifecycle visibility and explicit criterion | None solely from exit/liveness | Correct child attribution plus required scenario milestone |

Optional dependency warnings, secondary debugger messages, registry changes and missing screenshots alone are insufficient triggers. A known absent required marker differs from having no oracle at all.

## CONFIRMED ROOT CAUSES / REFUTED HYPOTHESES

- S04's FreeType hypothesis now has a controlled working repair and functional evidence.
- The S05/S06 no-endpoint/master-error/source-AV mechanism is reproduced generically with actual error values; restoration-based repair causality remains untested.
- S07's shader failure despite exit 0 is reproduced, including a successful same-context control.
- S09's disabled bootstrap and missing CLR are independently demonstrated; the next font failure is directly observed.

**None of the five core postmortem hypotheses was refuted.** Stronger claims that are experimentally false include: override removal alone fully fixes KeePass; Mono alone fully fixes it on baseline Wine; exit 0 implies functional success; XAudio master `S_OK` proves a valid underlying master; an existing DLL is necessarily loadable. These were not previously established postmortem facts, and this report does not retroactively change benchmark judgments.

## INCONCLUSIVE CASES / MISSING CAPABILITIES

- No matched audio-only candidate exists locally; the repair effect for S05/S06 is **NOT TESTABLE** here. The external reference bundle is not an admissible one-variable substitute.
- No compatible alternative native-GL backend was tested; an equivalent shader operation is not a full extracted GpuTest shader or application fix.
- KeePass's new font failure is confirmed, but its repair was not tested. Its full workspace was not verified.
- Source-voice HRESULTs do not exist for calls that faulted before return. Internal FAudio HRESULTs were recovered in generic controls, not by tracing the original games' return registers.
- One controlled pair does not establish repeatability across machines or generalization.

## WHICH FIXES ACTUALLY WORKED

1. **Full registered scenario:** existing FreeType-enabled runtime for S04, with visible PDF evidence.
2. **Blocker removal only:** enabling mscoree removes the disabled-bootstrap blocker; installing local Mono then removes the missing-CLR blocker and reaches managed Main. A new failure remains.
3. **Diagnostic control only:** the valid relational shader renders in the control. GpuTest itself was not repaired.
4. **No demonstrated audio repair.**

There is deliberately no new aggregate fix rate: this is a targeted research set with unequal interventions, not another benchmark.

## WHAT vNEXT SHOULD IMPLEMENT

The minimum experimentally supported scope is three small generic mechanisms around the existing runner:

1. **Evidence normalization with provenance and incident order.** Preserve fresh application logs, structured stack/managed traces and architecture-correct module/RVA mapping. Recover primary incidents without promoting cascades or repeated warnings.
2. **Effective capability diagnosis.** Reconcile PE metadata, actual DLL loading policy, runtime availability, endpoint/initialization results and candidate coverage. Explain disabled, missing and unsupported capability states independently from whether a candidate exists.
3. **Independent process and functional outcomes.** Preserve successive blockers and milestones; a running process, clean exit, missing old crash or loaded CLR cannot alone establish verified success. Retain explicit observation-unavailable states and positive fallback controls.

These experiments support implementing those diagnostic contracts. They do not validate a future parser's accuracy, a new ranking policy or general-purpose repair coverage. Existing isolation, candidate execution and functional-oracle machinery need not be replaced.

## WHAT vNEXT SHOULD NOT IMPLEMENT

- App-name/hash recipes, automatic manual shader rewriting, or fixes selected from secondary noise.
- Automatic audio/managed/native-GL providers justified only by the existence of these hypotheses.
- New universal hang/black-frame classes based on liveness or a flat image.
- Success inferred from exit 0, DLL presence, wrapper `S_OK`, timeout or partial milestone progress.
- A broad architecture rewrite, new LLM dependency or immediate BENCH-002 work.

## REGRESSION FIXTURES TO BUILD

Three small generic source fixtures have already been built and executed in the research workspace:

- `fixtures/audio_probe.cpp`: x86/x64 endpoint enumeration, direct/master error propagation and source-voice AV.
- `fixtures/shader_probe.c`: invalid shader plus successful fallback/control inside one GL context, with framebuffer readback.
- `fixtures/lifecycle_probe.c`: exit 0 without a functional marker; child fatal exception while parent survives and exits 0; present-but-disabled DLL versus enabled DLL.

The child fixture deliberately raises a noncontinuable AV, records it in a handler and exits 91. It is a controlled fatal-event fixture, not a test of unhandled WER/minidump generation. Parent output records guest child PID/exit; host `ps` observations did not enumerate a separate guest child. Guest/host PID correlation and short-child coverage therefore remain explicit observation limitations.

Actual E2/E3 traces already provide the primary-incident → debugger/font-cascade fixture; manufacturing another cascade was unnecessary. Likewise real E4 and E5 data supply shader-init and disabled-managed-bootstrap cases.

**Future integration only:** convert retained cases into bounded offline parser assertions, renamed-path/ASLR invariance tests, cascade/optional-warning/fallback controls and capability/functional-outcome contracts. No fixture was added to production Doctor logic or its test suite in this task.

## TESTS / INTEGRITY

- **80 recorded-evidence assertions PASS**: run presence, isolated prefixes, cleanup, actual executable hashes, log/snapshot completeness, identical A/B initial states, expected HRESULTs/signatures, shader controls, managed milestones and generic negative controls.
- Original evaluator seal and **55,365 inventory entries PASS**.
- Original registration seal, **14 direct input entries** and **23,729 prefix entries PASS**.
- Original raw-result seal and **47,379 entries PASS**.
- Original assessment/metrics seal PASS. Before/after canonical seals and file hashes match exactly.
- Research evidence sealed separately: **221 files**, canonical SHA-256 **`9956489f8ef6019888b289b240cc1e8a573274d069f8c345e2e81810e1c95755`**. Scope includes commands, logs, process/capture observations, complete before/after filesystem inventories, copied fresh diagnostics, fixture sources/binaries/build records and analysis. Full clone/seed payloads remain retained; their recorded inventories are included in the compact seal.
- All 17 launches completed prefix-scoped server cleanup. No default `~/.wine` was used.
- Production and historical tracked-file diff against `9a35cb5` is empty. Ordinary CTest/TrackMania regression was **not rerun or recertified**: this task changes no product code and requested causal experiments only.

### Versions and provenance

| Component | Version/source |
|---|---|
| Host | Apple M2 / arm64, macOS 26.6.2, build 25G83 |
| Wine runtimes | Frozen Wine 11.0 baseline and existing FreeType variant; recorded executable/config hashes unchanged |
| FreeType | 2.14.3, existing verified public bundle dependency, FTL/GPL; provenance retained from prior integration |
| FAudio | `251200` reported by probes and Wine; linked unmodified frozen architecture-specific archives; zlib license |
| Managed candidate | Wine Mono 10.4.1, official cached MSI, verified pinned hash; mixed upstream licenses as linked above |
| Fixture compiler | MinGW GCC/G++ 16.1.0 for x86 and x64; existing local toolchain, no installation |
| Orchestration | Python 3.9.6; existing capture helper and Pillow 11.3.0 for read-only image inspection |
| Programs | SumatraPDF 3.6.1; Neverball 1.6.0; OpenTTD 15.3 + OpenGFX 8.0; GpuTest 0.7.0; KeePass 2.61.1 |

### Commands executed and remaining warnings

Exact executable argument vectors, working directory, effective environment and timeout for **every Windows launch** are in each `runs/<id>/command.json` and the report JSON. Compiler/linker commands and stdout/stderr are in `build-audio*.json`, `build-shader.json`, `build-lifecycle.json`; symbolication commands are in `symbolication.json`.

Main research entry points actually executed were `run_research.py` for A/B applications, Python calls to its `run(...)` for candidate/control conditions, `run_controls.py`, `validate_evidence.py`, and `integrity.py before` / `integrity.py after`. `git diff --check` and final artifact/hash validation complete the report checks. All project-importing Python runs disabled bytecode writing.

Retained non-product warnings/failures:

- First audio-control link attempt lacked `MFCreateSourceReaderFromURL`; adding the existing `mfreadwrite` import library resolved the research build. Both initial failure logs are retained; no package or product dependency was added.
- Research foreground helper emitted a macOS deprecation warning for `activateIgnoringOtherApps`; its sole activation attempt returned `not-found` after the test process had exited. It was not used to claim a visible window.
- Hidden/off-Space captures remain unavailable. For shader control, framebuffer readback is distinct from visible presentation. For KeePass, a traced fatal constructor failure supplies evidence despite unavailable screenshots.
- Audio-capability A/B, full GpuTest shader extraction/backend repair and KeePass's subsequent font repair remain unperformed for the reasons above.

## FILES CHANGED

- Prior postmortem's two files committed as `4d890f2` before experiments.
- New report: `docs/research/AWILINE_DOCTOR_ACTIVE_EXPERIMENTS_001.md`.
- New machine-readable report: `docs/research/doctor-active-experiments-001.json`.
- New ignored research workspace: `.awiline-dev/experiments/AWILINE-ACTIVE-001/`, containing raw results, isolated clones, plans, research helpers and generic fixture sources/binaries.
- **No production, catalog/provider, historical evidence or threshold edits.**

## Minimum vNext changes now supported experimentally

**Provenance-preserving incident normalization; effective capability/policy diagnosis; and independent incident/lifecycle/functional verification.** The experiments demonstrate why all three are necessary. They do not authorize or establish automatic repairs for every diagnosed cause.

**Stop point:** causal research and reporting complete. No vNext implementation, further repair campaign or BENCH-002 work started.
