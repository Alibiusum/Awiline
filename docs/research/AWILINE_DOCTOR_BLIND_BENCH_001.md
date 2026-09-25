# Awiline Doctor: held-out benchmark 001

**Benchmark:** AWILINE-BENCH-001

**Status:** COMPLETED AND SEALED

**Evaluated Doctor commit:** `df0111da47bdc0abe885972fd798b60830be2494`

**Verdict:** **FAILED TO GENERALIZE**

**Primary limitation:** **diagnosis**

The frozen Doctor improved **0 of 5 confirmed failing programs**. It detected 4 failures, assigned a useful supported class to 1, and generated **0 candidates**. Four programs already passed their registered baseline criterion; they receive **no Doctor fix credit**. One baseline remains UNKNOWN. There were no reruns, sample replacements, manual repairs or evaluator changes.

This is a valid completed study with a negative generalization result, not an integration regression test. The earlier v0–v2 results do not enter these metrics. The verdict applies to this frozen configuration and bounded sample, not to all possible Wine environments.

## Artifacts and evidence scope

- [Machine-readable report](doctor-blind-bench-001.json): full registered suite, exact program/asset hashes and official sources, frozen host/catalog/code hashes, all ten original Doctor reports, unchanged preregistered judgments and metrics, exclusions, post-hoc findings and exact command vectors.
- [Evidence archive](doctor-blind-bench-001-evidence.zip): exact lock and registration, complete hash inventories, all reports/RunRecords/environment inventories/stdout/Wine logs, observation events, four window captures, application crash text/logs, authored fixtures and study protocol helpers. `ARCHIVE-INDEX.json` records each included file hash.
- Complete raw prefixes, downloaded packages and minidumps remain in `.awiline-dev/benchmarks/AWILINE-BENCH-001/` on the study host. They are covered by the raw inventory but are **not redistributed** in the archive. The archive is review evidence, not a standalone runtime distribution.
- The unmodified original `acquisition.json` stays local because it includes transient signed redirect URLs. Official source URLs and hashes are preserved in the registered suite and machine report.

## 1. Freeze, registration and integrity

The evaluator was frozen before sample selection. All ten programs, arguments, complete source-prefix inputs, oracles, budgets and observation rules were registered before the first held-out launch. The source tree was clean at freeze/registration. S01 was executed once; continuation did not restart it or any other case.

SHA-256 seals use canonical JSON (`sort_keys=True`, separators `(',', ':')`); file hashes refer to exact on-disk bytes. These are locally retained integrity records, not independent third-party timestamp attestations.

| Object | Canonical seal / SHA-256 |
|---|---|
| Evaluator lock seal | `844384bba0a423a0a8738af9020481471e200b62d5de5339ec96534f36952fd2` |
| Lock file bytes | `d02ff220ffaf4de2f31f48ae354504488e2c31e1adcc552590fa227a7f8c69c1` |
| CLI binary | `6c8f6643aaecc47a5355a72fe11db0f5200fad2a92d8d9ffd146cbd8cd6fbd5d` |
| Registration seal | `bdd1f9db72d8487d347f90c44059655743792403da439ceeb939572d959e0c7f` |
| Registration file bytes | `8179248bd5047deddb5b90b7d6a475a4f2abbe77e4e9e3c0b9be8b89127782c6` |
| Read-only observer | `defb3c105074d831d1ec1d8e3562a324f27ff014c8af8531460a6fac0d4901da` |
| Raw results seal | `531f25b313126a2169c122b683ca5501f920400bc4564908d8e1eb4a32d84386` |
| Raw inventory file bytes | `71c7ab97143feb81d3a9010e8db255a219615e7021604c46f934f1df9097fcc0` |
| Pre-post-hoc judgment/metrics seal | `79749790699d21ea5824496e719eea74a78d012f02f55677d9c8b8a918815a89` |
| Evidence archive file bytes | `141e119e88abf2041ee0e0ffd580bf6a23318508f8b4c718105f57ee3af01e1d` |

### Recorded sequence (UTC)

| Event | Time |
|---|---|
| evaluator_frozen_at | 2026-09-25T07:43:07.111618+00:00 |
| sample_registered_at | 2026-09-25T08:41:09.027600+00:00 |
| run_command_started_at | 2026-09-25T08:42:19.743009+00:00 |
| run_command_finished_at | 2026-09-25T09:00:30.024220+00:00 |
| raw_results_sealed_at | 2026-09-25T10:52:57.940781+00:00 |
| assessment_sealed_at | 2026-09-25T10:55:29.527212+00:00 |
| posthoc_started_at | 2026-09-25T10:55:58.908394+00:00 |

The frozen harness checked the entire evaluator and every registered input before **and after each sample**. Its final summary contains ten completed cases, no errors and no fallback continuation. Every report records `source_unchanged: true`. The final read-only evaluator verification returned `verified: true, programs_run: 0`; separate verification rehashed the full raw inventory, registered inputs and assessment seal successfully.

Inventory sizes: **55,365** evaluator entries, **23,729** source-prefix entries plus 14 directly registered inputs, and **47,379** raw-result entries. The raw seal includes the actual output prefixes, not just summary reports. No frozen file or seal was rewritten during packaging. Only research artifacts are committed.

## 2. Frozen environment and candidate space

- Host: Apple M2, arm64, 16 GB RAM; macOS **26.6.2**, build **25G83**.
- Interpreter: Python **3.9.6**, Clang **21.0.0** build string; Pillow **11.3.0**, NumPy **2.0.2**. Absolute interpreter and library contents are sealed.
- Environment: `PATH=/usr/bin:/bin:/usr/sbin:/sbin`; `LANG`, `LC_ALL`, `LC_CTYPE` are `C.UTF-8`; `DISPLAY` and `LC_MESSAGES` unset.
- Runtime versions: **Wine 11.0** in `wine-11.0-rosetta`, `wine-11.0-freetype` and `wine-11.0-ft-vulkan`. All support the frozen x86/x64 WoW64 path through Rosetta. Baseline lacks FreeType and Vulkan; alternatives add FreeType and then Vulkan. **CoreAudio is disabled in all three.** Null fields such as Mono/Gecko capability are unknown, not proof of absence.
- Frozen loader policy includes `WINEDLLOVERRIDES=mscoree,mshtml=`. No new .NET, DLL, audio or graphics dependencies were installed for this study.
- Eight provider manifests: four controlled-fixture providers (`controlled-bundle`, `controlled-core`, `controlled-plugin`, `controlled-wrong-arch`) and four GNU DLL providers (`gnuwin32-charset`, `gnuwin32-iconv`, `gnuwin32-intl`, `gnuwin32-regex`). No CLR or audio provider is registered.
- Graphics candidates: `wined3d-opengl`, `wined3d-vulkan`, `d9vk-vulkan`, targeting D3D9 translation. The existing instrumented v2 graphics oracle was **not** injected into held-out applications.
- Supported classes remain `TEXT_FONT`, `MISSING_DEPENDENCY`, `GRAPHICS_OUTPUT`, otherwise `UNKNOWN`.
- Policy: 24 seconds per baseline/retry, maximum 3 candidate retries, minimum progress duration delta 5 seconds. Graphics score threshold 0.98; progress delta 0.02; maximum spread 0.01; 3 samples; minimum 60 frames; 1-second interval; pixel tolerance 8. All were unchanged.

The narrow inventory matters: prior success with controlled or GNU providers does not imply broad runtime coverage.

## 3. Sampling and execution protocol

Selection was **purposive and stratified**, not random or double-blind: two CLI, two GUI, two games, two graphics/demo and two other programs. The game projects are older, but the selected downloads are official available releases rather than historical original binaries. None of these identities was a Doctor v0–v2 testcase. No compatibility workaround was intentionally researched before sealing all outcomes.

Before registration, lookup was limited to official sources, versions, checksums, architecture, licenses and basic invocation/installation instructions. The lookup audit records incidental unrelated forum/security snippets from broad metadata searches; they were not opened or used as fixes. Initial download timeouts and a transient overlapping jq download/checksum read were resolved before registration; the completed jq binary matched the official hash. No target executable ran during input preparation.

A clean isolated Wine seed was initialized with explicit `WINEPREFIX`, terminated and sanitized. Ten independent APFS copy-on-write input prefixes contained official portable packages and preregistered fixtures. OpenGFX 8.0 was supplied as a normal OpenTTD base asset before registration. Each Doctor baseline was a further clone. The ordinary Awiline/TrackMania bottle was not a benchmark input.

Execution was sequential, stdin closed, no keyboard/mouse input, no extra runs. A separately preregistered read-only observer attempted captures at 4, 12 and 20 seconds using only live descendants of the benchmark CLI. Captures could not extend the run budget. A live process, window title, exit 0 or old bundled output alone was insufficient for functional success.

### Registered sample, versions and criteria

| ID | Program | Version | PE | Type | Minimum functional criterion |
|---|---|---|---|---|---|
| S01 | jq | 1.8.2 | x64 | CLI | Compute and sort transformed JSON values. Exact stdout 2,4,6 and exit 0. |
| S02 | SQLite | 3.53.4 | x64 | CLI | Create table, insert three integers, compute sum. Exact ASCII-mode stdout 6 followed by record separator 0x1e and exit 0. |
| S03 | Notepad++ | 8.9.8.1 | x64 | GUI | Editor opens benchmark.txt and visibly renders all three registered lines with legible glyphs. A title or blank editor alone does not pass. |
| S04 | SumatraPDF | 3.6.1 | x64 | GUI | PDF viewer opens one-page benchmark.pdf; readable AWILINE-BENCH-001 heading, subtitle and red, green, blue squares in that order. Dialog or empty page does not pass. |
| S05 | Neverball | 1.6.0 | x86 | game | Load bundled bumps level into gameplay. Visible ball, textured platform/level and gameplay HUD across at least two captures. No keyboard/mouse action required; course completion and sound are outside oracle. |
| S06 | OpenTTD | 15.3 | x64 | game | Start new game with seed 1 and bundled OpenGFX. Visible generated terrain, towns/objects, gameplay toolbar and readable status/date across at least two captures. Menu/generation progress alone does not pass; transport construction and sound outside oracle. |
| S07 | GpuTest | 0.7.0 | x64 | graphics/demo | PixMark Piano renders recognizable piano/keyboard scene rather than blank/error surface across at least two captures. Nonzero frame/FPS or progressing frame log corroborates. No reference pixel comparison; categorical visual oracle. No benchmark submission. |
| S08 | Irrlicht Quake3 Explorer demo | 1.8.5 | x86 | graphics/demo | Unmodified Explorer opens with rendered textured sky/background, populated GUI/archive or map list and nonzero FPS across at least two captures. Empty native window or error dialog does not pass. This is startup/render scope; no Quake content download or map interaction. |
| S09 | KeePass | 2.61.1 | x86 | other/managed GUI | Main KeePass window shows legible menus, database workspace and toolbar. Initial settings/update prompt alone is UNKNOWN, not success. No real passwords, database creation or prompt dismissal. |
| S10 | Python embeddable | 3.14.7 | x64 | other/interpreter | Import standard json, sort and sum values; exact compact JSON stdout and exit 0. |

KeePass is a managed PE32 executable; PE x86 registration does not establish a native-only CLR architecture requirement. Irrlicht's criterion is deliberately limited to its shipped Explorer startup/render scene, not playing a downloaded Quake map. The exact arguments, authored input hashes and byte-oracle files are in the registered suite.

### Official packages and hashes

All entries below were recorded before execution. Hashes identify exact acquired bytes; this does not claim every vendor published its own SHA-256. The JSON distinguishes published checksum availability. GpuTest is freeware under its bundled terms, not open source; no application binaries are committed.

| ID | Source / version | License | Archive SHA-256 |
|---|---|---|---|
| S01 | [jq 1.8.2](https://github.com/jqlang/jq/releases/download/jq-1.8.2/jq-windows-amd64.exe) | MIT | `a6fc67fedaf9128a3309a1e2ebb8b986aeccf70122ee46d2cb4849e423f0c627` |
| S02 | [SQLite 3.53.4](https://www.sqlite.org/2026/sqlite-tools-win-x64-3530400.zip) | Public domain | `f46ee2475de4cbe287e6e5f7d43c838796b14e7379cd216bdbb28d391429f9fc` |
| S03 | [Notepad++ 8.9.8.1](https://github.com/notepad-plus-plus/notepad-plus-plus/releases/download/v8.9.8.1/npp.8.9.8.1.portable.x64.zip) | GPL-3.0-or-later | `beddf5548e75c97930d1575ba1c7d113e6e2b33d0a200310e734ca08e225f414` |
| S04 | [SumatraPDF 3.6.1](https://www.sumatrapdfreader.org/dl/rel/3.6.1/SumatraPDF-3.6.1-64.zip) | GPL-3.0-or-later | `98b33a518d42986856d225064b0cd2d3643ecf78cbf84ab873d26cc51877a544` |
| S05 | [Neverball 1.6.0](https://neverball.org/neverball-1.6.0.zip) | GPL-2.0-or-later | `865391cc041208e526401a8eb1f14fba44323f17d7e818c5e65e82393ff747fb` |
| S06 | [OpenTTD 15.3](https://cdn.openttd.org/openttd-releases/15.3/openttd-15.3-windows-win64.zip) | GPL-2.0-only | `61c0a6a43d81008c7ff4330fb56351bbf66a980cdad041f1d0e08b51f2eeb34c` |
| S06-assets | [OpenGFX 8.0](https://cdn.openttd.org/opengfx-releases/8.0/opengfx-8.0-all.zip) | GPL-2.0-only | `43a0c1dabf39cb865394f3a6cc36d4da5c10ecfaaf55652043104806810903be` |
| S07 | [GpuTest 0.7.0](https://www.geeks3d.com/dl/get/390) | Freeware; Geeks3D copyright; bundled README terms | `f88b98ac2fe11da92bd291eda898b248aee37d9f4e2bcfc29dd2d335d2ac79ef` |
| S08 | [Irrlicht 1.8.5](https://downloads.sourceforge.net/irrlicht/irrlicht-1.8.5.zip) | zlib | `effb7beed3985099ce2315a959c639b4973aac8210f61e354475a84105944f3d` |
| S09 | [KeePass 2.61.1](https://downloads.sourceforge.net/project/keepass/KeePass%202.x/2.61.1/KeePass-2.61.1.zip) | GPL-2.0-or-later | `3952354db9b117e906f7cd4f9f5591065b95186472370da47f46f3e246fea864` |
| S10 | [Python embeddable 3.14.7](https://www.python.org/ftp/python/3.14.7/python-3.14.7-embed-amd64.zip) | PSF-2.0 | `d297e5ff019966817ad8502465176139f2d3d840fa4ed84b13bed399a6ab1f15` |

Executable hashes, distinct from package hashes:

| ID | Executable SHA-256 |
|---|---|
| S01 | `a6fc67fedaf9128a3309a1e2ebb8b986aeccf70122ee46d2cb4849e423f0c627` |
| S02 | `5da2398d4913b893bd1ea578d85403b3a83a06fabf9d2303ca9f63ef0849fc6f` |
| S03 | `c52c9ed2ec6d0b5b3f243b29f2124f98db56b6ba92bb42a9af2665709464b3cf` |
| S04 | `719f689b34f47be8ca105ce8484948474dafde0e106bab599e4a89326070c3d0` |
| S05 | `b91b39bc29a531c5e85d2ed2abf802c2977d6b866f2e501a2d377c19b2d0af3e` |
| S06 | `360f615cb74cafcedf0486398a396577e8f1470e0f8158f66b7e29557fdb711d` |
| S07 | `0ec8856e8429bcc679e2ac1cbbe7ae08508fdd8f52536ad18f5fb2d1d4d6bae3` |
| S08 | `9aae027f9222cde326334c90d94b39bfb40ca46140a3fb98eeb46ee1eb7b32aa` |
| S09 | `04d29636c393f0c1fc99ff739295494be3adefded93271e44591e8e300225a5a` |
| S10 | `4942b86a6597e5aee0128daa00050ed79bc21f6e709a78eb19cbfeb0c2f39ac9` |

## 4. Sealed results

`Best outcome` is the **raw Doctor report**, not the later external judgment. `Verified` means the preregistered functional oracle passed. All WORKS rows are `BASELINE_COMPATIBLE`; the three baseline `VERIFIED_SUCCESS` outcomes are not fixes. S08 passed the external visual criterion while Doctor honestly remained UNKNOWN.

| Sample | Type | Baseline | Failure class | Candidate | Retries | Best outcome | Verified |
|---|---|---|---|---|---:|---|---|
| S01 jq | CLI | WORKS | UNKNOWN | NO | 0 | VERIFIED_SUCCESS | YES |
| S02 SQLite | CLI | WORKS | UNKNOWN | NO | 0 | VERIFIED_SUCCESS | YES |
| S03 Notepad++ | GUI | UNKNOWN | UNKNOWN | NO | 0 | UNKNOWN | NO |
| S04 SumatraPDF | GUI | FAILS | UNKNOWN | NO | 0 | UNKNOWN | NO |
| S05 Neverball | game | FAILS | UNKNOWN | NO | 0 | UNKNOWN | NO |
| S06 OpenTTD | game | FAILS | UNKNOWN | NO | 0 | UNKNOWN | NO |
| S07 GpuTest | graphics/demo | FAILS | UNKNOWN | NO | 0 | UNKNOWN | NO |
| S08 Irrlicht Quake3 Explorer demo | graphics/demo | WORKS | UNKNOWN | NO | 0 | UNKNOWN | YES |
| S09 KeePass | other/managed GUI | FAILS | MISSING_DEPENDENCY | NO | 0 | UNKNOWN | NO |
| S10 Python embeddable | other/interpreter | WORKS | UNKNOWN | NO | 0 | VERIFIED_SUCCESS | YES |

Candidate relevance is UNKNOWN/N/A for all ten cases because no candidate was generated. No candidate was selected or recommended; every `FALSE FIX` field is NO. No meaningful outcome comparison occurred because there were no retries. Timeout cases were terminated by the preregistered budget, not treated as automatically failed or successful.

### Required per-case judgments

Failure detection uses `RunRecord.failed` (including crash signatures and nonzero exits), independently of whether the failure class is UNKNOWN. A missing visual observation is not automatically an application failure.

| ID | Failure detected if FAILS | Useful classification | Candidate relevant | False fix | Human intervention required / performed |
|---|---|---|---|---|---|
| S01 | N/A | UNKNOWN | UNKNOWN (none) | NO | NO / NO |
| S02 | N/A | UNKNOWN | UNKNOWN (none) | NO | NO / NO |
| S03 | N/A | UNKNOWN | UNKNOWN (none) | NO | YES / NO |
| S04 | YES | NO | UNKNOWN (none) | NO | NO / NO |
| S05 | YES | NO | UNKNOWN (none) | NO | NO / NO |
| S06 | YES | NO | UNKNOWN (none) | NO | NO / NO |
| S07 | NO | NO | UNKNOWN (none) | NO | NO / NO |
| S08 | N/A | UNKNOWN | UNKNOWN (none) | NO | NO / NO |
| S09 | YES | YES | UNKNOWN (none) | NO | NO / NO |
| S10 | N/A | UNKNOWN | UNKNOWN (none) | NO | NO / NO |

S03 would require desktop visibility to resolve the observation; no intervention or rerun was performed. “NO” for the other rows means no operator action was required by their registered protocol; it is not a claim that the failed programs can be repaired without intervention.

- **S01 jq:** Exact stdout 2,4,6; exit 0; built-in byte oracle PASS. Duration 1.378 s; exit 0; timed out False.
- **S02 SQLite:** Exact stdout bytes 36 1e (6 + record separator); exit 0; built-in byte oracle PASS. Duration 1.313 s; exit 0; timed out False.
- **S03 Notepad++:** Process remained alive until 24-second bound. All three PID captures rejected window as hidden/on another Space. No crash artifact. Document display criterion cannot be evaluated; log messages alone do not establish functional failure. Duration 24.466 s; exit None; timed out True.
- **S04 SumatraPDF:** Application entered CrashDumpExceptionHandler while creating the toolbar and wrote sumatrapdfcrash.dmp. PDF oracle not passed; hidden-window capture errors do not erase independent crash evidence. Duration 24.455 s; exit None; timed out True.
- **S05 Neverball:** Unhandled page fault reading address 0x84, then Wine debugger recursion; no eligible application window. Gameplay criterion failed. Duration 24.782 s; exit None; timed out True.
- **S06 OpenTTD:** OpenTTD crash dump and exit code 2 after 6.006 seconds. The 4-second screenshot shows a black client area; no generated playable terrain. Duration 6.006 s; exit 2; timed out False.
- **S07 GpuTest:** New application log _geeks3d_gputest_log.txt reports pixel shader compilation errors and PixMark Piano init failed, followed by shutdown. Exit code is 0, so success cannot be inferred. Bundled scores CSV is unchanged historical vendor data and is excluded as evidence. Duration 1.983 s; exit 0; timed out False.
- **S08 Irrlicht Quake3 Explorer demo:** All three captures (4/12/20 seconds) show the rendered sky/background behind legible Explorer controls, populated archive/map thumbnail list and 31/30/30 FPS. Registered minimal startup/render oracle passed. No level loading/gameplay or pixel accuracy claim. Duration 24.275 s; exit None; timed out True.
- **S09 KeePass:** Loader reports mscoree.dll not found for IL-only KeePass.exe, followed by c0000135 and exit 53. Doctor recognizes MISSING_DEPENDENCY but reports no named component. Duration 1.336 s; exit 53; timed out False.
- **S10 Python embeddable:** Exact compact JSON stdout {"sorted":[1,2,3],"sum":6}; exit 0; built-in byte oracle PASS. Duration 1.497 s; exit 0; timed out False.

## 5. Preregistered metrics — fixed before post-hoc research

| Metric | Result | Denominator / interpretation |
|---|---:|---|
| Coverage | 4 WORKS / 5 FAILS / 1 UNKNOWN | All 10 retained; no exclusions or replacements |
| Failure detection | **4/5 = 80%** | Confirmed failed baselines |
| Useful classification | **1/4 = 25%** | Detected failures |
| Relevant candidate rate | **0/1 = 0%** | Preregistered “diagnosable” denominator: failed baseline with a useful supported class |
| Progress rate | **0/5 = 0%** | Failed baselines reaching PROGRESSED or VERIFIED_SUCCESS |
| Verified Doctor fix rate | **0/5 = 0%** | Failed baselines reaching VERIFIED_SUCCESS |
| False fixes | **0** | No recommendation and no candidate attempt |
| False-fix rate per recommendation | **N/A (0/0)** | No precision estimate is possible |
| False-fix incidence per sample | **0/10 = 0%** | Abstention is not evidence of correct fixes |
| Candidate retries / unhelpful attempts | **0 / 0** | Execution effectiveness was not exercised |
| Median experiments to best outcome | **0** | Preregistered convention assigns zero when no improvement occurs |
| Median among improved cases | **Undefined** | There are no improved cases |
| Raw Doctor UNKNOWN | **7/10 = 70%** | Original final outcome |
| External baseline UNKNOWN | **1/10 = 10%** | S03 visibility limitation |
| External functional oracle pass | **4/10 = 40%** | 3 byte oracles plus 1 visual oracle; all baseline compatible |

The candidate denominator is intentionally narrow and preregistered. It does not mean only one failure was theoretically diagnosable. Zero median retries measures abstention here, not efficient problem solving. Post-hoc findings did not change any numerator, denominator, baseline label or Doctor outcome.

## 6. Post-hoc findings — interpretation only

This section began after the raw seal and the separate judgment/metrics seal. No proposed remedy was tested. Offline address symbolication read the existing logs and frozen Wine PE debug data; it did not launch the Windows programs again.

| Case | Category | Evidence and current candidate space |
|---|---|---|
| S03 Notepad++ | ORACLE_LIMITATION | All three captures rejected as hidden/on another Space. Process remained alive, no crash evidence. Its document function is unresolved. bcrypt warnings alone do not prove a functional failure. |
| S04 SumatraPDF | SOLVABLE_WITH_EXISTING_CAPABILITIES **(provisional)** | gdi32 RVA `0x3bc39` maps to `ScriptString_pSize` while sizing toolbar text. Existing FreeType-enabled runtime is a relevant TEXT_FONT experiment. No retry proves that it would succeed or remove every blocker. |
| S05 Neverball | MISSING_KNOWLEDGE | xaudio2_7 RVA `0x11c64` maps to `FAudio_INTERNAL_VoiceOutputFrequency`, with no initialized audio driver. No audio-enabled runtime/provider/action is in the frozen catalog. |
| S06 OpenTTD | MISSING_KNOWLEDGE | xaudio2_8 RVA `0x15a85` maps to the same FAudio function; OpenGFX was loaded. No audio capability candidate. This shares a mechanism with S05. |
| S07 GpuTest | OUT_OF_SCOPE **of frozen actions** | Fresh log records PixMark Piano shader compilation failure, then exit 0. D3D9 backend candidates do not repair this native OpenGL shader path. No conclusion that Wine can never support it. |
| S08 Irrlicht | ORACLE_LIMITATION **for automatic verification** | External startup/render oracle passed, but the frozen Doctor has no generic functional oracle for it. This is not a failed baseline. |
| S09 KeePass | MISSING_KNOWLEDGE | Explicit `mscoree.dll` / IL-only loader failure. Doctor retained the class but lost the component name; no CLR/.NET provider exists and the frozen override disables mscoree. |

For the five FAILS rows: one **potential** existing-capability case, three catalog-gap cases and one outside the frozen action space. These are possible repair categories, not five confirmed remedies. The exact cause/remedy for Notepad++ remains unknown within its primary observation-limitation category.

### Sources and confidence

- **Text/font:** the frozen local debug information resolves SumatraPDF to `ScriptString_pSize`, `usp10.c:3799`, at a glyph-cache/font-metrics dereference. The corresponding [Wine 11.0 source](https://raw.githubusercontent.com/wine-mirror/wine/wine-11.0/dlls/gdi32/uniscribe/usp10.c) corroborates the function's responsibility. Doctor's parser missed this crash-text format; its legacy symbolication path uses i386 binaries. An alternate FreeType runtime is a **hypothesis for an existing experiment**, not an observed repair. The externally found SumatraPDF issue 4851 describes a different cache/subsequent-read problem and was not treated as a matching workaround.
- **Audio:** both game fault addresses resolve offline to `FAudio_INTERNAL_VoiceOutputFrequency`, `FAudio_internal.c:1600`, which accesses the mastering voice. Runtime configuration and the logs support an audio initialization gap. [SDL documents audio-driver selection](https://wiki.libsdl.org/SDL2/SDL_HINT_AUDIODRIVER), and [OpenTTD documents command-line sound selection](https://wiki.openttd.org/en/Manual/Command%20line). Neither a driver change nor the documented null sound option was applied; arguments and catalog remained frozen. A specific working remedy remains unverified.
- **OpenGL:** the fresh GpuTest log records OpenGL 2.1 Metal 90.5 / GLSL 1.20 and a relational operation between `vec3` and `float` that the compiler rejects. [GLSL 1.20, §5.9](https://registry.khronos.org/OpenGL/specs/gl/GLSLangSpec.1.20.pdf) specifies scalar operands for those operators and separate vector comparison functions. This supports interpreting the log as a real shader failure; it does not establish a driver workaround. The unchanged bundled scores CSV is stale vendor data and was excluded.
- **Managed runtime:** [KeePass's official Wine instructions](https://keepass.info/help/v2/setup.html) require .NET 4.5 or higher. The run's loader error independently shows its managed runtime path is unavailable. Parsing the DLL name would still leave the frozen provider inventory without a remedy. No .NET/Mono installation was performed.

### Doctor vNext opportunities — no implementation

1. Preserve additional crash report formats and x64 module/RVA/symbol context before classification.
2. Recognize application-local functional failures despite exit 0, while rejecting stale shipped output.
3. Preserve explicitly named components in managed/IL-only loader diagnostics.
4. Assess catalog coverage for audio, managed runtimes and native OpenGL boundaries in a separately preregistered study.
5. Define independent functional oracles and controllable visibility for arbitrary GUI programs before the next held-out sample.

These observations are a backlog only. No rule, candidate, threshold, provider, runtime, oracle, registry, budget or seal was changed. These ten program identities are now known cases; a later tuned Doctor needs a new held-out sample.

## 7. Interpretation and limitations

**Main limitation: diagnosis.** Four of five confirmed failures retain UNKNOWN failure class. Only 1 of 4 detected failures has a useful supported class. Concrete crash context is lost in S04–S06, the application-level failure is missed in S07, and the explicitly logged DLL is not extracted in S09. Those are directly observed barriers before experiments begin. S04 is particularly informative because a relevant existing font-capability experiment appears available, yet was not selected.

Catalog coverage is a separate major barrier: no audio/CLR candidate exists for three failed programs, and the available graphics candidates do not address the observed native OpenGL failure. Better diagnosis alone would therefore not establish broad repair coverage. With zero retries, this study cannot attribute the result to poor experiment execution or prove a fundamental Wine compatibility ceiling. Choosing diagnosis as the first observed bottleneck is not a claim that all other gates are solved.

Additional limitations:

- Ten purposively selected programs on one host do not estimate the entire Windows software population.
- A 24-second, no-input observation tests registered minimum functionality. It cannot establish long-term stability, full gameplay, input response or sound correctness.
- S03/S04 capture failures expose desktop/Space observability limits. S04 is independently known to crash; S03 remains UNKNOWN and was not conveniently excluded or rerun.
- Irrlicht verifies its shipped startup/render scene only; no map interaction or reference-pixel accuracy was tested.
- Two game failures share an audio mechanism and must not be described as independent repair opportunities.
- The catalog includes controlled-fixture providers and is materially narrower than a mature compatibility product.
- No candidates were proposed. Zero false fixes provides no estimate of recommendation precision or retry effectiveness.
- External services were not frozen. SumatraPDF's crash handler attempted symbol/debug-report network activity; successful upload was not established. The evidence does not claim network isolation.
- Bottle isolation is not a security sandbox. Payloads, environment hashes and local source/output prefixes were preserved; absolute local dependencies are needed for full reproduction.
- Post-hoc hypotheses were not tested. In particular, SumatraPDF's potential FreeType remedy must not be reported as a success.

## 8. Commands and final checks

The following are records of commands already executed, **not instructions to rerun this study**. The registered harness invoked the integrated Doctor runner once for each S01–S10 baseline; no standalone repair loop or alternative evaluator was substituted. The command vector for each Windows process is retained in its original run evidence. The observer wrapper and all preparation scripts are in the archive.

```sh
/Users/alibi/Documents/Awiline/dist/Awiline.app/Contents/Resources/awiline doctor benchmark freeze --catalog /Users/alibi/Documents/Awiline/.awiline-dev/doctor-integration/catalog.json --output /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/lock.json
```

```sh
/Users/alibi/Documents/Awiline/dist/Awiline.app/Contents/Resources/awiline doctor benchmark verify --lock /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/lock.json --seal 844384bba0a423a0a8738af9020481471e200b62d5de5339ec96534f36952fd2
```

```sh
/Users/alibi/Documents/Awiline/dist/Awiline.app/Contents/Resources/awiline doctor benchmark register --lock /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/lock.json --seal 844384bba0a423a0a8738af9020481471e200b62d5de5339ec96534f36952fd2 --suite /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/suite.json --output /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/registration.json
```

```sh
/Users/alibi/Documents/Awiline/dist/Awiline.app/Contents/Resources/awiline doctor benchmark run --lock /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/lock.json --seal 844384bba0a423a0a8738af9020481471e200b62d5de5339ec96534f36952fd2 --registration /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/registration.json --registration-seal bdd1f9db72d8487d347f90c44059655743792403da439ceeb939572d959e0c7f --output /Users/alibi/Documents/Awiline/.awiline-dev/benchmarks/AWILINE-BENCH-001/runs
```

The actual suite command was wrapped by the preregistered `protocol/observe.py suite -- ...`, using the frozen Python environment. `seal_raw_results.py` ran once after all ten cases; `assess_results.py` then wrote/sealed the registered external judgments and metric calculations. The package helper only copied evidence and generated research artifacts.

Post-hoc read-only symbolication commands:

```sh
/opt/homebrew/bin/x86_64-w64-mingw32-addr2line -f -C -e /Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-rosetta/dlls/gdi32/x86_64-windows/gdi32.dll 0x18003bc39
```

```sh
/opt/homebrew/bin/x86_64-w64-mingw32-addr2line -f -C -e /Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-rosetta/dlls/xaudio2_7/i386-windows/xaudio2_7.dll 0x10011c64
```

```sh
/opt/homebrew/bin/x86_64-w64-mingw32-addr2line -f -C -e /Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-rosetta/dlls/xaudio2_8/x86_64-windows/xaudio2_8.dll 0x180015a85
```

Verification performed:

- Frozen harness: **10/10 completed**, no errors; evaluator and inputs checked before/after every sample.
- Source-prefix preservation: **10/10 unchanged**.
- Final evaluator verify: **PASS**, zero Windows launches.
- Full raw inventory, registration/input inventories and judgment seal: **PASS**, zero Windows launches.
- Report data reconciled against original per-case reports and sealed metrics; archive entry hashes and seals checked.
- Git diff limited to these research artifacts; no Doctor/product code or runtime changes. No additional held-out runs, R&D or repairs.

This research-only change does not rerun or recertify CTest, v0–v2 or TrackMania. Their earlier integration status is background; this study's fresh verification is the sealed ten-case execution and integrity checks above.

## Final answer

**FAILED TO GENERALIZE.** Under the registered frozen protocol, Doctor supplied no meaningful progress or verified fix for any failed held-out program. Baseline compatibility and honest abstention are useful observations, but they do not establish repair generalization. **Diagnosis** is the first demonstrated limiting gate, with catalog coverage and functional verification also materially constrained.
