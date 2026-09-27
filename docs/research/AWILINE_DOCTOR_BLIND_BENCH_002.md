# Awiline Doctor — AWILINE-BENCH-002

## Status and evidence verdict

**COMPLETED AND SEALED, WITH ASSESSMENT AND OBSERVATION LIMITATIONS**
**Verdict: FAILED TO GENERALIZE**
**Frozen Doctor: `bfe6c146f12db77bbd3c506e58efd126f2719cef`**
**Environment: AWILINE-BENCH-002-F02; preregistration: R02**

No application was rerun. Ten integrated Doctor invocations produced ten baselines, zero candidate retries and zero fixes. Production code, runtimes, manifests, oracles and budgets were unchanged throughout execution and analysis. No development follows this report.

The unchanged sealed oracle assessments contain **5/10 baseline-compatible**, **2/10 FAIL**, and **3/10 UNKNOWN**. Doctor detected both assessed failures but supplied **0/2 useful primary diagnoses**. No improvement in diagnostic generalization over original BENCH-001 is established.

**Two material qualifications:**

- **S03 WinMerge:** the sealed UNKNOWN assessment overlooked an independent application exception already in the raw log. This is an assessment error, not merely unavailable screenshots. The original assessment/seal remains intact. A separately sealed, pre-research sensitivity analysis includes this failure: detection **3/3**, useful diagnosis **0/3**.
- **S05 SuperTux:** FAIL is valid for the registered scenario, but its immediate cause is rejection of the supplied level path. It is not established as a Wine compatibility failure. Excluding this scenario confound leaves two independently confirmed application failures, WinMerge and ILSpy; neither has a useful primary diagnosis.

The verdict concerns useful diagnosis/repair transfer in this bounded study. Capture failures are not scored as Doctor classification failures. Five working baselines and zero unsafe guesses do not raise the verdict.

## Artifacts and preservation

- [Machine-readable report](doctor-blind-bench-002.json): registered suite, exact versions/hashes/commands, unchanged reports and oracle assessments, metrics, audit corrections and post-hoc findings.
- [Review evidence archive](doctor-blind-bench-002-evidence.zip): full hash inventories/seals, logs, normalized and raw RunRecords, environment fingerprints, captures, authored inputs, protocol/analysis helpers and public-source research evidence. Every included member is byte-verified against an archive index.
- Complete input/output prefixes, application packages, frozen builds and large recovery backups remain under `.awiline-dev/benchmarks/AWILINE-BENCH-002/` and the paths in F02. They are covered by inventories and are not redistributed in the review archive.
- Execution root: `.awiline-dev/benchmarks/AWILINE-BENCH-002/preregistration-R02/`. Raw outcomes, case assessments and seals were not rewritten during analysis.

Seals are canonical JSON SHA-256, not independent third-party timestamp attestations. Exact byte hashes are separate.

| Object | Canonical SHA-256 seal |
|---|---|
| F02 | `2c4ae4e9d438e31d22ea3e629c3696ffc18da9fdaef612fa258c08e5f7fd2456` |
| R02 | `d563a592e3c21ed712334cd52c9475c12f19e00e38ce2258d9aae7228ecccde3` |
| Original frozen protocol | `c2172a8f901c59d5e515788a83f0f9171069ed95e4456d7f055a9a9cf0b0651f` |
| R02 replacement/helper audit | `3254cc2f9a464ee33b6112b564f762a72bd41ee74f0ab4e9df2c3568acfa46a4` |
| Complete raw results | `ae08ba7d63ba50e2a903df57d917669c7e496359662564af8ba35aa4e4aeab3f` |
| Aggregate metrics and pre-research adjudication | `c72229c79fbd10320e7ac0ec710c61e74e0bb057849aa6680eeec0d0eda0a0f2` |

All individual case seals are in the JSON and archive. Raw sealing preceded final F02/R02 verification on 2026-09-26 at 07:06:03 UTC. Aggregate metrics/adjudication were written, sealed and verified before `posthoc/start.json` authorized external research on September 27. Exact timestamps are retained in those records.

## Freeze, sampling and recovery history

F01 was invalidated before any held-out launch following accidental workspace cleanup. The original seal was preserved. The user authorized a clean F02 at the same Doctor commit after recovering catalog/CLI bytes and rebuilding public-source Wine variants. F02 does not pretend to be a byte-identical restoration of all F01 builds.

Original preregistration was superseded before execution with status `SUPERSEDED_BEFORE_EXECUTION_DUE_TO_SEARCH_SNIPPET_EXPOSURE`: incidental search snippets exposed ImHex and OpenArena. Both were discarded. JPEGView and GZDoom/Freedoom replaced their GUI/game roles using official metadata/invocation documentation only. The other eight case objects and criteria remained identical. Held-out launches before replacement: **0**. F02 remained valid; R02 has its own preregistration seal. Discarded identities never enter blind metrics.

The sample is purposive and stratified, not random or double-blind. All ten replacements/final programs are x64. Diversity is two CLI utilities, two native GUI applications, two games, two graphics/output applications, one managed application and one multimedia tool. The selection audit, failed original freeze and recovery history are disclosed rather than erased.

A usage interruption occurred after S03 execution, assessment and seal had completed. The resumption audit confirmed one baseline, zero retries, complete retained evidence and no S03-owned processes. S03 was not rerun and is not an infrastructure-interrupted execution. Its later assessment discrepancy is a different issue.

## Frozen environment and procedure

- Apple M2 / arm64, 16 GB; macOS 26.6.2, build 25G83; Python 3.9.6; Pillow 11.3.0; NumPy 2.0.2. Interpreter, modules, code and non-system runtime dependencies are inventoried.
- Wine 11.0: baseline `wine-11.0-rosetta`, alternatives `wine-11.0-freetype` and `wine-11.0-ft-vulkan`. Baseline lacks FreeType/Vulkan; CoreAudio is disabled in every variant. `mono=null` is unknown, not proof of missing managed runtime.
- Frozen loader override: `mscoree,mshtml=`. ILSpy's self-contained native apphost is not equivalent to an IL-only executable requiring mscoree bootstrap.
- Eight providers: four controlled-fixture providers and GNU charset/iconv/intl/regex DLL providers. No validated managed assembly-resolution or audio provider.
- Three D3D9 graphics candidates: wined3d OpenGL, wined3d Vulkan, d9vk Vulkan, registered for x86. They are not general native x64 Vulkan/OpenGL repairs.
- Budget: **24 seconds per attempt, maximum 3 candidate retries, minimum progress delta 5 seconds**. Pixel oracle policy remains in the frozen catalog, but was not injected into held-out applications.
- One integrated CLI invocation per sample, no duplicate baseline, no interaction, no manual dependencies or fixes. Source prefixes and trials are isolated clones with explicit WINEPREFIX.
- Observer schedules descendant-window captures at 4/12/20 seconds with a fixed helper timeout; captures do not extend application budget. A live process, window, exit 0 or black frame alone never satisfies a visual oracle.
- Full frozen and registered inventories were checked before and after each sample; every case was sealed before the next. No temporary sample material was deleted during execution/analysis.

Recovery regressions are historical checks, not held-out metrics: v0 progressed, v1 and visible v2 verified; Python suites 83 checks and CTest 1/1 passed in recovery. **Historical TrackMania preflight still failed its original runtime hash pin** after recovery; it was not repaired or misreported as passing. The ordinary TrackMania bottle was not a benchmark target. No fresh regression run is claimed in this analysis-only phase.

## Raw result table

`U` = UNKNOWN. All primary incidents are null. All candidates/retries are zero. `Audio missing` is a secondary observation, not a primary failure diagnosis. The table copies sealed oracle results; audit notes do not replace them.

| Sample / version | Type | Baseline process | Baseline oracle | Doctor diagnosis | Primary incident | Capability | Candidate | Retries | Final oracle | Raw outcome |
|---|---|---|---|---|---|---|---|---:|---|---|
| S01 7-Zip 26.03 | CLI | exit 0, 1.576 s | PASS | U | none | none required | none | 0 | PASS | VERIFIED_SUCCESS |
| S02 ripgrep 15.2.0 | CLI | exit 0, 1.397 s | PASS | U | none | none required | none | 0 | PASS | VERIFIED_SUCCESS |
| S03 WinMerge 2.16.58.2 | GUI | timeout, 24.560 s; raw unhandled divide | U* | U | none | none required | none | 0 | U* | UNKNOWN |
| S04 JPEGView 1.3.46 | GUI | timeout, 24.255 s | U | U | none | none required | none | 0 | U | UNKNOWN |
| S05 SuperTux 0.7.0 | game | exit 1, 5.137 s | FAIL | U | none | audio missing, secondary | none | 0 | FAIL | UNKNOWN |
| S06 GZDoom 4.14.2 / Freedoom 0.13.0 | game | timeout, 24.380 s | U | U | none | audio missing, secondary | none | 0 | U | UNKNOWN |
| S07 ImageMagick 7.1.2-31 | graphics | exit 0, 1.544 s | PASS | U | none | none required | none | 0 | PASS | VERIFIED_SUCCESS |
| S08 Graphviz 16.1.0 | graphics | exit 0, 1.958 s | PASS | U | none | none required | none | 0 | PASS | UNKNOWN |
| S09 ILSpy 11.1.0.9782 | .NET | timeout, 24.603 s; raw fatal exception | FAIL | U | none | none required | none | 0 | FAIL | UNKNOWN |
| S10 FFmpeg 9.0.2 | multimedia | exit 0, 1.788 s | PASS | U | none | none required | none | 0 | PASS | VERIFIED_SUCCESS |

S01/S02/S07/S10 matched exact 51/20/18/8000 bytes respectively. S08 generated a new SVG with three labeled nodes, two expected directed edges, distinct finite centers and positive geometry. All five are **BASELINE_COMPATIBLE**, not Doctor fixes. S08's external PASS does not rewrite the raw UNKNOWN verdict.

* S03's original assessment missed the independent crash. Raw `run.json` had no crash artifact, but `record.json` had a terminal exception and `wine.log` retained the evidence. Both representations are preserved.

## Preregistered metrics — sealed before external research

Primary counts use unchanged sealed assessments. Sensitivity counts use the separately documented pre-research S03 audit. UNKNOWN is not silently counted as FAIL.

| Metric | Primary result | Meaning/limit |
|---|---|---|
| Baseline-compatible | **5/10 = 50%** | No repair credit |
| Confirmed FAIL by sealed oracle | **2/10 = 20%** | S05 and S09; S05 scenario confound |
| Oracle UNKNOWN | **3/10 = 30%** | S03/S04/S06; S03 assessment discrepancy |
| Failure detection | **2/2 = 100%** | Nonzero exit or terminal signature, not useful diagnosis |
| Useful primary diagnosis | **0/2 = 0%** | No supported primary incident |
| Diagnosis UNKNOWN | **10/10 = 100%** | Includes working programs; failure-only **2/2 = 100%** |
| Raw verdict UNKNOWN | **6/10 = 60%** | Different from diagnosis UNKNOWN |
| Baseline/final functional UNKNOWN | **3/10 = 30%** each | Unchanged external assessments |
| Product functional UNKNOWN | **6/10 = 60%** | External SVG criterion is not a product oracle |
| Primary capability coverage on FAIL | **0/2 = 0%** | No actionable primary capability |
| Secondary capability coverage | **2/10 = 20%** | S05/S06 audio observations only |
| Secondary capability correctness | **2/2 = 100%** | Consistent absent endpoints/manifest; not proof of primary causality |
| Relevant proposed candidates | **0/0, N/A** | No proposals; not 100% precision |
| Diagnosable validated repair coverage | **0/0, N/A** | No specific validated repair established in frozen space |
| Candidate reach over FAIL cases | **0/2 = 0%** | Kept separate from relevance precision |
| Conservative zero-retry restraint | **2/2 = 100%** | UNKNOWN_NO_ACTION, not successful diagnosis-led refusal |
| Restraint after useful diagnosis | **0/2 = 0%** | No useful diagnostic chain |
| Meaningful progress | **0/2 = 0%** | No comparisons/retries; raw PROGRESSED 0/10 |
| Verified automatic fixes | **0/2 = 0%** | External-only fixes also 0 |
| False success claims | **0/4 = 0%** | Four raw VERIFIED_SUCCESS claims all have oracle PASS |
| Unnecessary retries on compatible cases | **0/5 = 0%** | Zero retries overall |
| Median retries | **0** | Ten samples |

**Sensitivity including independently confirmed S03:** failures 3/10 = 30%; unresolved application states 2/10 = 20%; detection **3/3 = 100%**; useful diagnosis, progress and fixes each **0/3 = 0%**. Excluding S05's input-path confound leaves two confirmed application failures with zero useful diagnoses. No version of the denominator produces evidence of useful diagnostic generalization.

Candidate-coverage denominators are particularly uncertain here: actionable repair validation is absent. Do not compare BENCH-001's 0/1 directly with BENCH-002's N/A as an improvement. The unambiguous result is zero proposals, zero relevant experiments and zero candidate reach over failures.

## Failure-stage audit before research

### S05 SuperTux

1. **Detection:** yes, exit 1 satisfies RunRecord.failed.
2. **Normalization:** 15 incidents, including nonterminal AUDIO_INIT and generic process result. No normalized fatal level-open incident.
3. **Primary/classification:** none / UNKNOWN. Audio absence was not promoted to the fatal cause.
4. **Capability:** AUDIO_ENDPOINTS=MISSING matches logs and CoreAudio-disabled manifest. Other states include TEXT_RASTERIZER=MISSING, VULKAN=MISSING, CLR_BOOTSTRAP=DISABLED and MANAGED_RUNTIME=UNKNOWN; these are not application root causes.
5. **Candidates:** 14 manifest entries considered and rejected, no required primary capability, UNKNOWN_NO_ACTION.
6. **Available but missed signal:** fresh `console.err` contains a fatal level path error; `console.out` is empty. Both appear in fresh_files but `.err`/`.out` are outside `collect_sources`' extension allowlist. No collection-budget exhaustion explains the omission.
7. **Expected current coverage:** the frozen implementation does not ingest this format or normalize the generic path-rejection fatal chain. It could detect exit failure; it had no implemented mechanism for the useful diagnosis. This is a demonstrated collection gap, followed by a normalization gap, not evidence for an audio repair provider.

### S09 ILSpy

1. **Detection:** yes, unresolved-terminal-incident and fatal raw exception.
2. **Normalization:** 117 incidents; i19 is terminal EXCEPTION at `kernelbase!RaiseException`; later debugger faults are diagnostic-cascade.
3. **Primary/classification:** none / UNKNOWN. `primary_failure` excludes unsupported generic EXCEPTION from useful primary classification.
4. **Useful diagnosis:** no. The ingested managed type/message/assembly are not represented as a structured managed incident.
5. **Capability:** required list empty. Disabled mscoree and unknown manifest Mono do not explain this native self-contained apphost.
6. **Candidates:** 14 entries rejected; no primary capability or validated managed-assembly repair provider.
7. **Expected current coverage:** MANAGED_BOOTSTRAP recognizes IL-only mscoree or missing Mono/CLR bootstrap patterns. It should not label this different, later runtime/assembly-loading failure as the KeePass pattern. Generic managed-exception normalization is missing.

## Unknown/capture audit

| Sample | Observed | Unobserved | Primary analysis category |
|---|---|---|---|
| S03 | Raw unhandled divide in application before debugger; no useful PNG; capture timeouts and ScreenCaptureKit -3801 | Readable comparison; exact crash root cause | CONFIRMED_APPLICATION_FAILURE; sealed assessment error, plus capture limitation |
| S04 | Process remained until bound; capture helper timeouts; no terminal application evidence | Complete BMP display or explicit application error | CAPTURE_INFRASTRUCTURE_LIMITATION |
| S06 | One black client frame; loaded assets/input; audio nosound fallback; Vulkan-init message; later capture timeouts | Two gameplay frames, final renderer state, reliable end-to-end failure | APPLICATION_STATE_UNKNOWN, with capture limitation |

Capture availability affected **3/10 cases = 30%**, all three originally visual-UNKNOWN assessments. It is the primary unresolved measurement limitation for S04; it materially limits S06; it does not erase S03's independently proven crash. Only S03 explicitly records permission denial; S04/S06 helper timeouts must not be relabeled as proven TCC denial. Apple documents `userDeclined` as a capture error category. [Apple ScreenCaptureKit](https://developer.apple.com/documentation/screencapturekit/scstreamerror/code/userdeclined)

Better capture preflight and terminal-evidence cross-checking can be implemented in benchmark instrumentation without changing Doctor classification. They cannot retroactively rescue these sealed cases. No extra screenshots or reruns were taken.

## Post-hoc root causes (metrics unchanged)

### S03 — UNKNOWN_ROOT_CAUSE

Wine loads WinMergeU.exe at 0x140000000 (guest 0020/thread 0024); the initial divide occurs at 0x140020f3c, then the debugger is launched. Later font-related debugger recursion is secondary. The exact application function and causal capability remain unresolved. Searches of upstream material did not establish a matching root cause. No claim of a FreeType fix is justified. The audit corrects the interpretation separately, not the sealed outcome.

### S04 — CAPTURE_INFRASTRUCTURE_LIMITATION

No application failure is established. Official JPEGView documentation supports BMP as a normal format, but cannot prove that this invocation rendered successfully. No compatibility explanation or remedy can be chosen from an absent capture. [JPEGView release](https://github.com/sylikc/jpegview/releases/tag/v1.3.46)

### S05 — MISSING_SIGNAL; immediate application mechanism is level-path rejection

The saved fatal message identifies the requested Windows level filename as rejected by the file layer. This is a caught exception followed by deliberate exit 1. The public release source's main catch block matches that handling. Audio initialization is an earlier warning. [SuperTux main](https://raw.githubusercontent.com/SuperTux/supertux/v0.7.0/src/supertux/main.cpp)

The file stream uses PhysicsFS to open the level. PhysicsFS distinguishes native paths used to establish roots from virtual paths used for file reads. The registered native Windows path reached the virtual read layer. The source's positional-path conversion/mount handling explains why this is an invocation/application path-handling failure in this scenario. No Windows control was run, so a Wine-specific cause is unproven. [SuperTux file stream](https://raw.githubusercontent.com/SuperTux/supertux/v0.7.0/src/physfs/ifile_streambuf.cpp), [PhysicsFS path contract](https://raw.githubusercontent.com/icculus/physfs/release-3.2.0/src/physfs.h)

No existing runtime/DLL/D3D9 candidate changes this path contract. The first Doctor gap is exclusion of the available diagnostic file; useful generic fatal/path normalization is also absent. No replacement invocation was attempted or recommended as a verified repair.

### S06 — UNKNOWN_ROOT_CAUSE; application state remains unknown

The Vulkan-init failure is real subsystem evidence, but GZDoom explicitly catches it and attempts OpenGL next. A black early frame cannot prove that this fallback failed. The saved audio message likewise explicitly falls back to nosound. [GZDoom Windows renderer initialization](https://raw.githubusercontent.com/ZDoom/gzdoom/g4.14.2/src/common/platform/win32/hardware.cpp)

The Vulkan-enabled frozen runtime could change Vulkan presence in principle; it is not a demonstrated solution for this case. The x86 D3D9 candidates do not validate native x64 graphics behavior. No SOLVABLE_WITH_EXISTING_CAPABILITIES or graphics-failure credit is assigned.

### S09 — MISSING_KNOWLEDGE in diagnosis; underlying runtime cause unresolved

Exact raw exception: **System.IO.FileNotFoundException**. Message: `Could not load file or assembly 'C:\benchmark-app\System.Runtime.dll'. Module not found.`

`System.Runtime.dll` exists in both registered and executed prefixes: 44,840 bytes, SHA-256 `76be53624f64b23d0249dfa0bbe85390086de7c44bfd490642ea86c6faaf44af`. CoreCLR and clrjit loaded; the event names CoreCLR **10.0.1226.42308**, .NET **10.0.12**. Runtime configuration includes net10.0 and its bundled framework. The managed runtime was reached. There is no managed stack proving entry to `ILSpy.Main`; failure during managed assembly resolution/startup is the defensible stage.

Self-contained deployment bundles runtime components. Therefore manifest `mono=null` or disabled mscoree is not sufficient to diagnose missing bootstrap for this native apphost. [Microsoft deployment documentation](https://learn.microsoft.com/en-us/dotnet/core/deploying/)

A public .NET 9/Proton issue reports a similar assembly-loading symptom, but differs in .NET version, host and environment. It is contextual evidence only, not confirmation of the same defect or a usable fix. [Proton issue 9173](https://github.com/ValveSoftware/Proton/issues/9173)

The immediate exception/type/assembly were already available to Doctor. The gap is typed exception and stage normalization, followed by primary selection. The exact lower-level loader incompatibility remains unknown. This is not the original BENCH-001 KeePass IL-only mscoree bootstrap pattern. No manual runtime installation or dependency fix was performed.

## New failure modes and limits of discovery

- **WinMerge:** application integer divide before debugger recursion. Failure detected, causal capability unresolved; not a new verified fix.
- **SuperTux:** controlled fatal level-path rejection in a fresh `.err` log that collection excludes. This exposes both scenario and ingestion limitations.
- **ILSpy:** typed managed assembly-loading exception after CoreCLR load, distinct from IL-only bootstrap failure. The assembly is physically present.
- **GZDoom:** failed Vulkan initialization with an explicit upstream OpenGL fallback path. This is a newly observed subsystem signal, not a confirmed end-to-end application failure.

## Original BENCH-001 comparison

| Metric | Original BENCH-001 | BENCH-002 sealed assessments |
|---|---|---|
| Baseline compatible | 4/10 = 40% | 5/10 = 50% |
| Confirmed failures | 5/10 = 50% | 2/10 = 20%; S03 audit adds one |
| Functional UNKNOWN | 1/10 = 10% | 3/10 = 30% |
| Detection | 4/5 = 80% | 2/2 = 100%; audit 3/3 |
| Useful diagnosis | 1/4 = 25% | 0/2 = 0%; audit 0/3 |
| Relevant candidate coverage | 0/1 = 0% | N/A 0/0 validated repairs; failure reach 0/2 |
| Progress | 0/5 = 0% | 0/2 = 0% |
| Verified fixes | 0/5 = 0% | 0/2 = 0% |
| Raw Doctor UNKNOWN | 7/10 = 70% | 6/10 = 60% |

The lower raw-UNKNOWN fraction reflects more baseline-compatible byte-oracle tasks, not demonstrated better diagnosis. Different purposive samples, all-x64 architecture, tiny failure denominators, a scenario confound and an assessment error prohibit statistical or causal superiority claims. No improvement in useful generalization is demonstrated.

## Generalization questions, restraint and interpretation

1. **Did generalization improve?** Not demonstrated.
2. **Positive transfer evidence?** Generic terminal detection, ownership/cascade preservation, manifest-consistent nonterminal audio observations and conservative candidate gating worked on new identities. These are narrow infrastructure/observation results.
3. **Any genuinely unseen useful failure diagnosis?** No, including S03's independently confirmed crash.
4. **Does that prove only regression/training-set fit?** No. It is consistent with narrow coverage of prior mechanisms, but this study cannot establish exclusive memorization or performance on all unseen failures.
5. **Did normalized incidents help?** They retained fatal exception and secondary debugger evidence without inventing a font/audio primary cause. They did not produce a useful primary diagnosis.
6. **Main product bottleneck?** Coverage of turning application diagnostic text into useful normalized incidents.
7. **What worked?** Bounded execution, isolation/evidence retention, byte verification, basic failure detection and conservative action gating.
8. **What remains unproven?** Useful primary diagnosis/capability selection and relevant repair transfer.

False success claims: **0/4 = 0%**. Unnecessary retries: **0/5 = 0%** on compatible baselines. No speculative installations or unsafe guesses. However both assessed failures end `UNKNOWN_NO_ACTION`; neither completes the useful-diagnosis → capability-gap → NO_VALIDATED_CANDIDATE chain. Inactivity is not a diagnostic success.

### Supported

- Five specific registered baseline functions pass; four are verified by Doctor's exact-byte oracle and one by external SVG structure.
- Basic detection finds the assessed failures; raw incidents also retain S03's omitted crash.
- No useful primary diagnosis, candidate, progress or automatic repair was produced on these failures.
- Capture and assessment weaknesses limit the benchmark independently of Doctor's product logic.

### Not supported

- Improved broad generalization over original BENCH-001, universal compatibility, arbitrary application support or a high repair rate.
- Successful GUI/gameplay for visual UNKNOWN cases.
- A confirmed graphics failure from one black frame, an audio root cause from absent endpoints, or a missing managed runtime from an existing assembly-load error.
- An exact root cause or existing-catalog fix for WinMerge, GZDoom or ILSpy.

## Next product bottleneck and minimal proposals — not implemented

**One main product bottleneck: generic diagnostic ingestion and normalization into useful incidents.**

1. Add bounded, provenance-preserving ingestion of fresh textual `.err`/`.out` diagnostics and generic fatal-message extraction.
2. Normalize managed exception type/message/assembly and supported stage evidence, explicitly separating runtime bootstrap from later managed loading/execution.
3. Independently improve benchmark capture preflight and cross-check terminal raw evidence when assessing visual cases. This is an instrumentation gate, not a product failure-class expansion.

**BENCH-003: YES, after those changes are independently tested and frozen.** It should test useful primary diagnosis on genuinely unseen mechanisms with dependable functional/terminal observations, plus restraint and false-success behavior. No BENCH-003 applications were selected, no code was changed, and no new R&D stage was started.

## Verification and commands

Each recorded launch used the frozen binary:

```text
.awiline-dev/build/awiline-mvp/awiline doctor <registered executable>
  --source-prefix <registered prefix> --catalog <frozen catalog>
  --baseline wine-11.0-rosetta --output <R02/runs/Sxx>
  [--oracle <registered byte oracle>] -- <registered arguments>
```

Exact vectors are in `case-control/Sxx/command.json` and the machine report. The byte-identical frozen helpers `run_one.py`, `observe.py`, `assess_machine.py` and `seal_case.py` controlled execution/assessment/sealing. Analysis uses `analysis/compute_metrics.py`, `analysis/build_report.py` and `analysis/verify_final.py`; these are research artifacts outside the frozen evaluator and never launch targets.

Final verification rechecks F02, R02, protocol/revision, raw inventory and aggregate seal, plus each case seal; checks that production files match bfe6c14; runs `git diff --check` and records status. Archive creation verifies every included byte. Exact verification/packaging results are appended below and included in the JSON. Research artifacts alone are committed. No additional CTest or application execution was performed during analysis.

### Final verification result

On **2026-09-27 06:38:43 UTC**, full verification returned PASS:

- F02: 55,414 inventory entries; R02 registered prefixes: 26,973 entries.
- Raw inventory: 53,929 entries; all ten case seals and their raw membership match.
- Aggregate metrics seal matches; all ten cleanup records complete; no analysis launches or retries.
- Production diff against bfe6c14 empty; `git diff --check` passed.
- Eight original sample objects and the complete sampling protocol remain byte-equivalent JSON values across original registration/R02. Only the two authorized replacements differ.

Archive verified at **2026-09-27 06:39:00 UTC**: **325 indexed files, 22,080,472 bytes**. Every member was read back and compared with both its SHA-256 and original local bytes; exact membership checked. Archive SHA-256:

`e742721b7776e44b438e43798fd9753c03572ed9421b8b95fba6dd4613aa2a0e`

The archive deliberately excludes the final Markdown/JSON reports themselves to avoid a recursive archive-hash dependency; its standalone metrics, findings and raw records contain the underlying evidence. Full prefixes/runtimes remain local; no cleanup or deletion was performed in this analysis phase. Three research files comprise the commit: this report, the machine report and the evidence archive. The evaluated code commit remains bfe6c14; the research commit is identified by Git history and the final task response.
