# Awiline Doctor v1 — missing Windows dependencies

Verified 2026-09-25, MacBook Air M2, macOS 26.6.2 (25G83).
**Result: LEVEL E for the selected real application; PROMISING EVIDENCE of
transfer beyond TrackMania.** This is a local research CLI, not a production
compatibility service or an integration into the ordinary launcher.

Doctor v0 was committed first as `33a5b3d`. Its implementation and frozen
TrackMania runtime/bottle were not modified. The normal GUI/CLI launch code
is unchanged; the existing application tests and TrackMania preflight pass.

## What was tested

| Field | Result |
| --- | --- |
| DOCTOR V1 STATUS | LEVEL E: automatic dependency diagnosis/provider selection/isolated retry plus independent functional verification |
| SECOND FAILURE CLASS | `MISSING_DEPENDENCY` |
| CONTROLLED FIXTURE | PE32 static import; dynamic LoadLibrary; renamed/moved EXE; waiting parent that masks child failure with exit 0 |
| REAL APPLICATION | GNU sed 4.2.1, unmodified GnuWin32 binary ZIP, GPL-3.0-or-later |
| INITIAL FAILURE | Exit 53; Wine loader reports `libintl3.dll` and `regex2.dll` missing |
| NORMALIZED FAILURE | `MISSING_DEPENDENCY`, named components, source lines, importing module, Wine process ID, static-import corroboration |
| REQUIRED COMPONENTS | `libintl3.dll`, `regex2.dll`, and transitive `libiconv2.dll` |
| AVAILABLE PROVIDERS | Eight reviewed local manifests: four controlled providers, iconv, charset, intl, regex; initial catalog had seven and lacked regex |
| WHY SELECTED | Exact DLL names, PE32/x86 architecture, explicit dependency closure, three necessary app-local files; no version requirement inferred |
| APP IDENTITY USED FOR DIAGNOSIS | NO. Identity is present in investigator registration and source logs, but filename/title/hash/arguments do not enter diagnosis or ranking decisions |
| ISOLATED RETRY | Fresh APFS clone from the unchanged seed; candidate copied only into that clone |
| ORIGINAL BLOCKER AFTER RETRY | ABSENT; Wine traces show all three DLLs loaded as native modules |
| FUNCTIONAL PROGRESS | sed performs the specified substitution; exit 0 and exact expected stdout bytes independently checked |
| REPEATED COLD TEST | Repaired-state cold start; second independent fail/fix run; renamed/moved binary; second wineboot-created clean seed all pass |
| PREFIX STATE EFFECT | Same EXE/runtime fails without the libraries, works with them, fails again when any one is removed; environment hashes differ |
| HARDCODE AUDIT | Engine contains none of the tested app names, fixture DLL names or selected library names |
| LLM REQUIRED INSIDE DOCTOR | NO; no network calls or API key in the engine |
| TESTS | 26/26 Python tests, including all 9 v0 tests; CTest 1/1; real Wine experiments below |

## Important limitations of the experiment

The first closed-catalog test **did not solve the real application**. The
initial catalog contained generic internationalization and charset libraries,
but no `regex2.dll`. Doctor extracted both missing imports and returned no
complete plan. This negative result is retained in
`.awiline-dev/doctor-v1/phase-b-initial/report.json`.

After seeing that technical evidence, the investigator acquired the official
standalone Regex 2.7 package and added its generic provider manifest. No
application-specific condition or rule was added to Doctor. With that expanded
catalog, the **same engine bytes** selected intl + iconv + regex and ran sed.
Therefore this establishes transfer of diagnosis/ranking/retry mechanics with
human-curated component coverage. It does **not** establish that the original
catalog autonomously covered a completely unseen program, or that Doctor can
find and safely acquire an arbitrary missing package online.

The first functional oracle also failed: Windows text-mode stdout used CRLF,
where the preregistered expected bytes used LF. The actual substitution was
correct, but the byte assertion remained failed. A separately recorded run
uses sed's documented `-b` option and matches the original LF expectation
exactly. Neither failed attempt was discarded or relabeled as a pass.

The test application was intentionally selected from a distribution with
separately packaged dependencies. This is a dependency-enriched research
sample, not a random benchmark. It is an old console tool, not another 3D game.
The original ZIP was extracted intact; bundled DLLs were not removed to
manufacture the initial failure. The required libraries are separate packages.

## Before Doctor versus after experiment

Before the first program diagnosis, `real-before-doctor.json` recorded:
source/version/license, executable/archive hashes, clean seed/runtime, exact
engine hash, full initial provider-catalog hash, and functional oracle.
Every invocation additionally writes `before-diagnosis.json` **before launching**
the subject, including the actual provider manifests/payload hashes, PE
imports, source EnvironmentFingerprint, runtime/config hashes, arguments,
engine hashes and Git base. Reports from the expanded catalog preserve their
own preregistration; they do not overwrite the initial registration.

The investigator read official package pages, which expose requirements.
Doctor receives no webpage, known workaround, chosen provider, or app-title
field. `diagnose()` accepts loader text, PE imports and crash evidence;
`rank_provider_plans()` accepts normalized components, architecture and the
whole provider catalog. The functional test is in a separate research harness
and runs after selection. Its expected stdout is not a ranking input.

The initial engine SHA-256 was
`24f576c930f33785542514af7cc5b2139320a35d37dfd52209ad85213c921562`.
Later hardening added unnamed-error classification, extra fingerprint fields,
rejection of nested outgoing links, stricter progress gating, and rejection of
unsupported child import locations/architectures. Final source hashes and a
fresh real run are recorded in `phase-b-reviewed/before-diagnosis.json`.
Fingerprint values from different engine revisions should not be compared as
if their schema were identical.

## Engine design and bounds

`scripts/awiline-doctor-v1.py` reuses v0's verified runtime manifest, symbolizer,
APFS cloning and window observation helpers without changing v0.

1. A small bounded PE reader obtains architecture, regular imports, delay
   imports and CLR-directory presence. Static imports corroborate runtime
   evidence; they do not prove absence or enumerate dynamic LoadLibrary calls.
2. Wine `err:module:import_dll` evidence and named error-126 LoadLibrary messages
   become `MISSING_DEPENDENCY`. An unnamed error 126 is classified but produces
   no guessed component or provider. Static imports alone never trigger a fix.
3. Reviewed local JSON providers advertise components, architecture, version,
   dependency closure, source/license and SHA-256 of each file. PE architecture
   and bytes are validated against the manifest before use; hashes are checked
   again at apply time. `trusted` means locally reviewed metadata, not a
   publisher signature or automatic trust assessment.
4. Ranking requires exact component coverage and compatible architecture,
   satisfies explicit transitive requirements, minimizes files changed, and
   prefers already installed sources among equal plans. A known exact version
   constraint is enforced; an unknown version does not mean newest is best.
   Provider IDs only break otherwise equal ties. The research bound is 16
   providers and at most four providers per plan. There is no fuzzy DLL alias,
   implicit ABI guarantee, package installer or automatic download.
5. Apply supports app-local DLL files and refuses overwrites. Importing PEs
   named in loader evidence must map safely to the same directory and have
   the same architecture as the launched EXE. Mixed-architecture or differently
   located children are explicitly rejected instead of receiving the wrong DLL.
   Named dynamic stderr without an importer assumes the launched process;
   it does not establish arbitrary child attribution.
6. Retry always starts from a fresh clone of the source seed. The process gets
   explicit WINEPREFIX, isolated HOME/TMPDIR, a limited inherited environment,
   fixed overrides and captured stdout/stderr. The host-root Z: mapping is
   removed. External user links are copied/redirection checked, and **all**
   copied sandbox trees are checked for outgoing symlinks before execution.
   This is prefix/data isolation, not an OS security sandbox for hostile code.
7. Each record includes executable hash/PE facts, runtime capabilities,
   environment hashes, exit/signal/duration, changed artifacts, missing
   dependencies, crash signatures, window evidence, sampled process tree and
   outcome. Short-lived/detached children can evade process sampling. The
   supported subprocess experiment has a parent waiting for its same-directory
   child; detached children are not supported, and cleanup begins at parent exit.
8. Comparison distinguishes SAME_FAILURE, DIFFERENT_FAILURE, REGRESSED,
   PROGRESSED and SUCCESS_UNKNOWN. A longer runtime or visible window cannot
   promote an unexplained nonzero/signal exit. A new missing component after the
   old blocker disappears is progress but not functional success. A clean exit
   remains functionally UNVERIFIED until the external oracle checks output.

Ontology: `TEXT_FONT`, `MISSING_DEPENDENCY`, `ARCH_EXECUTION`, `GRAPHICS`,
`DOTNET`, `AUDIO`, `UNKNOWN`. Existing runtime capability ranking remains
available with `--runtime-catalog`; the DLL provider path does not substitute
FreeType for an unrelated missing dependency.

### EnvironmentFingerprint

The final fingerprint includes runtime/config identity, exact registry bytes,
content hashes/sizes for drive C, Wine root metadata (including update state),
drive mappings, installed-provider records and launch overrides. Content hashes
avoid mtime-only false differences. The source fingerprint is checked before
and after every experiment and stored in its report.

Exact registry state deliberately changes when Wine updates it. Two separately
initialized prefixes need not have identical hashes; reproducibility here means
that **both independently initialized clean seeds reproduce the same failure
and provider outcome**, not byte equality of generated registries. The final
source/clone-before fingerprints match, while applying the three DLLs changes
the retry fingerprint. The full Wine installation and arbitrary external host
state are not hermetically fingerprinted.

## Runtime results

All paths below are under `.awiline-dev/doctor-v1/`. Full records, Wine traces,
stdout, before/after fingerprints, preregistrations and isolated prefixes remain
locally available. `doctor-v1-evidence.json` alongside this document is a compact
tracked index with record hashes, manifests and observed results.

| Experiment | Baseline | Retry / verification |
| --- | --- | --- |
| `phase-a-static` | Exit 53, arithmetic_core missing | Exit 0, stdout `40`; minimal single-DLL provider |
| `phase-a-dynamic` | Exit 42, late_plugin missing; absent from static imports | Exit 0, stdout `40` |
| `phase-a-renamed` | Same static failure after rename and path change | Same provider, exact result |
| `phase-a-unnamed` | Original v0 negative probe: error 126, exit 42 | MISSING_DEPENDENCY, name unknown, no guessed provider |
| `phase-a-child` | Parent exits 0; child has missing import | Detected failure despite zero; retry computes `40`, child_status=0 |
| `phase-b-initial` | Exit 53, intl + regex missing | No complete plan: catalog lacks regex |
| `phase-b-expanded` | Same failure | Exit 0; substitution correct; strict LF oracle FAIL due CRLF |
| `phase-b-binary-oracle` | Same failure | `-b`, exit 0, exact bytes PASS |
| `phase-b-cold` | Cold clone of repaired prefix | Exit 0, exact bytes PASS |
| `phase-b-independent` | Fresh clone of original clean application seed | Same failure/three-DLL choice, exact bytes PASS |
| `phase-b-renamed` | OpaqueProbe.exe in unrelated-location | Same failure/choice, exact bytes PASS |
| `phase-b-clean-2` | Second independent wineboot seed | Same failure/choice, exact bytes PASS |
| `ablation-libintl3.dll` | Removed just intl from repaired clone | Exit 53, intl missing again |
| `ablation-libiconv2.dll` | Removed just iconv | Exit 53, iconv and dependent intl unavailable |
| `ablation-regex2.dll` | Removed just regex | Exit 53, regex missing again |
| `phase-b-reviewed` | Fresh run of final reviewed engine | Real program functional oracle PASS |
| `phase-a-child-reviewed` | Final importer-validation logic | Same waiting-child scenario rechecked |

This tests both necessity of each selected file and sufficiency of their
combination for the stated text-processing function. It does not verify every
sed feature, localization path or malformed input.

## Sources, versions and licenses

No third-party binary is added to Git or the production application. Archives
and payloads remain under the ignored research directory.

| Component | Version / source | License |
| --- | --- | --- |
| Wine | Local public-source Wine 11.0 + existing Rosetta patch | Existing Wine LGPL-2.1-or-later provenance |
| FreeType | 2.14.3, existing verified runtime dependency | FTL / GPL-2.0-or-later, unchanged |
| GNU sed | [GnuWin32 4.2.1](https://gnuwin32.sourceforge.net/packages/sed.htm) | GPL-3.0-or-later |
| libintl3 | [GnuWin32 0.14.4](https://gnuwin32.sourceforge.net/packages/libintl.htm) | LGPL-2.0-or-later; matching source header verified |
| libiconv2 / libcharset1 | [GnuWin32 1.9.2](https://gnuwin32.sourceforge.net/packages/libiconv.htm), binary package 1.9.2-1 | LGPL-2.0-or-later; GNU 1.9.2 source headers verified |
| regex2 | [GnuWin32 2.7](https://gnuwin32.sourceforge.net/packages/regex.htm) | LGPL-2.1-or-later; archive header verified |
| Controlled providers | Project test C source, GCC 16.1.0 | Project-owned fixture code |

Tools: Python 3.9.6; i686 and x86_64 MinGW GCC 16.1.0; Swift 6.3.2,
Swift driver 1.148.6; Awiline 0.0.3-dev. Wine reports `wine-11.0` with an explicit
version-probe WINEPREFIX. FreeType headers report 2.14.3.

Application EXE SHA-256:
`5c2e7c4e79b2af04f09ddec2b01bc68de99761a149e90a37319f515682843116`.

| Archive | SHA-256 |
| --- | --- |
| sed-4.2.1-bin.zip | `ae1651ffb461d69a7c51c76867a859d8addf802b85678834c0ebb402ef79b3cd` |
| libintl-0.14.4-bin.zip | `4e2e5f2e9becb50ee9d828f2400ca4115a8887d99c3c2b8fb59b1b77e504655b` |
| libiconv-1.9.2-1-bin.zip | `66f494fb37d2ac9367ef8398071f19db4b670a3d2ea2361f970d65195c336bd9` |
| regex-2.7-bin.zip | `64d7c7f2fc9e121d468e676af9fa3b074d552aefb8529221dd4c832baa186767` |

SourceForge project download paths are
`https://downloads.sourceforge.net/project/gnuwin32/<package>/<release>/<archive>`;
libiconv's release directory is `1.9.2-1`. Acquisitions used Python urllib HTTPS,
saved bytes and hashes, then ZIP extraction; no remote script was executed.
The sed SHA matches SourceForge's displayed SHA, and the four used archives'
MD5 values also match their official package pages. SHA-256 pins are used for
repeat verification. Matching libiconv source was read from
`https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.9.2.tar.gz` for license inspection.

## Commands and reproducibility

Existing preserved seed, new output directory:

```sh
python3 -B scripts/awiline-doctor-v1.py \
  --source-prefix "$PWD/.awiline-dev/doctor-v1/seed-real/prefix" \
  --executable "$PWD/.awiline-dev/doctor-v1/seed-real/prefix/drive_c/subject/bin/sed.exe" \
  --baseline-build "$PWD/.awiline-dev/build/wine-11.0-freetype" \
  --providers "$PWD/.awiline-dev/doctor-v1/providers" \
  --output "$PWD/.awiline-dev/doctor-v1/another-run" \
  -- -b -f transform.sed input.txt
```

The engine only reports compatibility progress. Inspect stdout or use the
separate harness for functional verification:

```sh
python3 -B tests/scripts/doctor_v1_experiment.py real --output another-functional-run
```

For a full replay use a **new** scratch root, place the four hash-verified
archives listed above in its `downloads/`, and pass that root on every command.
No command overwrites an existing experiment directory:

```sh
python3 -B tests/scripts/doctor_v1_experiment.py init --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py prepare --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py static --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py dynamic --root .awiline-dev/doctor-v1-replay
# Expected harness failure: missing provider coverage. Report is retained.
python3 -B tests/scripts/doctor_v1_experiment.py real --output phase-b-initial --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py extend-catalog --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py real --output phase-b-binary-oracle --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py repeat --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py clean --root .awiline-dev/doctor-v1-replay
python3 -B tests/scripts/doctor_v1_experiment.py adversarial --root .awiline-dev/doctor-v1-replay
```

The harness records exact compiler argument vectors in `commands.jsonl`.
Initialization executes Wine `wineboot --init`, then prefix-specific wineserver
`-k`/`-w`, with explicit WINEPREFIX/HOME/TMPDIR and `mscoree,mshtml=` overrides.
Every run records program arguments and runtime path. No sudo/security changes,
proprietary components, global Wine prefix, cloud service or API key is used.

Verification commands actually run:

```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_awiline_doctor_v*.py' -v
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
scripts/trackmania-preflight.sh
git diff --check
```

## Warnings, failed attempts and limits

- Initial provider gap and CRLF oracle failure remain recorded, as described above.
- One libiconv download URL used the wrong release directory and returned 404;
  the corrected official `1.9.2-1` path succeeded.
- A prospective zlib archive had a different MD5 from the package page. It was
  excluded from the provider catalog and never executed or used in a fix.
- Native retries still log no Vulkan support, unsupported keyboard-locale
  change, and failure to start Wine's `winebth` service (`c00000e5` / 1359).
  These do not prevent the verified console function; graphics/audio were not
  established by this experiment.
- Exact-name missing DLL detection does not prove ABI/export/version
  compatibility. Local complete plans only; missing catalog coverage remains
  a limitation, and alternative plans are not automatically exhausted.
- Window evidence is unknown for these console runs; functional evidence is
  exact text output, not a screenshot. No claim of generic GUI/child supervision.
- The research directory retains full evidence and cloned prefixes. Pre-existing
  v0 `winedevice.exe` helpers were observed from v0 experiment directories; they
  were not attributed to v1 or stopped as part of this task.

## Comparison and conclusion

### Files changed

- `scripts/awiline-doctor-v1.py`: standalone research engine.
- `tests/scripts/test_awiline_doctor_v1.py`: 17 new tests; original 9 remain unchanged.
- `tests/scripts/doctor_v1_experiment.py`: acquisition-independent experiment/functional-oracle harness.
- `tests/windows/doctor_dependency_library.c`, `doctor_dependency_client.c`,
  `doctor_dependency_parent.c`: controlled static/dynamic/child fixtures.
- `docs/research/AWILINE_DOCTOR_V1.md`: protocol, results and caveats.
- `docs/research/doctor-v1-evidence.json`: compact tracked evidence index.

| | Doctor v0 | Doctor v1 |
| --- | --- | --- |
| Program | TrackMania Nations Forever 2.11.26 | GNU sed 4.2.1 |
| Failure class | TEXT_FONT | MISSING_DEPENDENCY |
| Detection | New crash artifact despite exit 0 | Loader imports, exit 53; zero-exit child control |
| Diagnosis | gdi32 / ScriptString → text/font | Named DLLs + PE architecture/imports |
| Fix source | Runtime capability manifest, FreeType | Component provider manifests and dependency closure |
| Retry | Isolated clone | Isolated clone + three app-local libraries |
| Result | PROGRESSED; later UI state | PROGRESSED + independent exact functional output |
| Hardcode | No game-specific diagnosis rule | No app-specific diagnosis rule; curated generic library metadata |

**PROMISING EVIDENCE.** One crash/capability case and one loader/component case
now use the same detect–hypothesize–isolate–retry–compare pattern, with identity
controls and causal ablation in the second case. The initial catalog miss,
human curation, small selected sample and narrow functional coverage prevent
a strong generalization claim.

### One next testcase, not implemented

**GRAPHICS: Microsoft's BasicHLSL11 sample, with shader-rendered output checked
against a fixed reference frame.** The [official sample archive](https://github.com/microsoft/DirectX-SDK-Samples)
provides a specific Direct3D 11 target. First establish that dependencies load;
then assess device creation, frame production and image correctness under
available backends. A clean exit or visible window must not satisfy the oracle.

This is more informative than another missing DLL: it challenges observability
of wrong-but-noncrashing output, capability choice across graphics backends,
and regression detection with a visual/structured rendering oracle. A failure
on this Mac has **not** been established; the next experiment must record a
clean negative result if rendering already works. No third case was implemented.
