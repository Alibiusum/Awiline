# Awiline Doctor v2 — graphics output

Verified 2026-09-25 on MacBook Air M2, macOS 26.6.2 (25G83).
**DOCTOR V2 STATUS: G5 for a deterministic, instrumented D3D9 tutorial.**
**Architecture verdict: PROMISING EVIDENCE.**

This is an isolated research implementation. Branch `codex/doctor-v2-graphics`
starts at v1 `3a7ede0`; v0 `33a5b3d` and the TrackMania MVP `96af20b` are
preserved. Ordinary GUI/CLI launch behavior and the working game/runtime
were not changed. No Wine source patch or backend corruption was introduced.

Machine-readable results: [doctor-v2-evidence.json](doctor-v2-evidence.json).
Portable captures, source adaptations, preregistration, compressed raw run
records/logs and full environment inventories are in
[doctor-v2-artifacts](doctor-v2-artifacts/). The archive retains 36 run records,
including unsuccessful and explicitly invalid exploratory measurements.

## Required result fields

| Field | Result |
| --- | --- |
| TEST APPLICATION | Microsoft Direct3D Tutorial02: Vertices, instrumented PE32/x86 |
| WHY THIS TESTCASE | Three fixed vertices, known colors, no mesh/assets/camera/DXUT dependencies, independent mathematical reference, three locally executable graphics configurations |
| GRAPHICS API | Direct3D 9; static PE import corroborates sample telemetry |
| BASELINE BACKEND | WineD3D/OpenGL in the existing Wine 11.0 FreeType+Vulkan build |
| ALTERNATIVES | WineD3D/Vulkan and native D9VK/Vulkan, using the same Wine build and MoltenVK 1.4.2 |
| REFERENCE ORACLE | CPU barycentric interpolation from original source vertex coordinates/colors; independently generated before scored backend execution |
| PREDEFINED SUCCESS THRESHOLD | **0.98**, fixed at 2026-09-25T02:31:59.877836Z |
| BASELINE SCORE | **0.92974031** |
| CANDIDATE SCORES | WineD3D/Vulkan **0.99677084**; D9VK/Vulkan **0.99766381** |
| GRAPHICS FAILURE DETECTED | **YES**: stable color deviations, with functioning geometry/window/Present and exit 0 |
| CLASSIFICATION | `GRAPHICS_OUTPUT`; distinct from `GRAPHICS_INIT`, missing imports, crashes and unavailable measurement |
| WINNER | D9VK/Vulkan has the highest measured minimum score across three captures; both alternatives satisfy the oracle |
| APP IDENTITY USED | **NO** in diagnosis, ranking, capture selection or score calculation |
| LLM/VISION INSIDE DOCTOR | **NO**; no model, semantic embedding, network call or API key |
| REPEATED COLD RUNS | Original seed, renamed/moved EXE with reversed catalog, independently wineboot-created seed with backend aliases: same scores, spread **0.0** |
| NEGATIVE CONTROL | D9VK baseline scores 0.99766381: `NO_GRAPHICS_FAILURE`, no candidates launched, no replacement selected |
| FALSE POSITIVE CONTROL | +2 RGB levels: 0.99651560; one antialiased edge row: 0.99895616; static timing control: 1.0; all pass 0.98 |
| GENERALIZATION | Microsoft Tutorial01 CreateDevice, separately compiled EXE: score **1.0**, no new measurement/selection logic, no backend switch |
| NATIVE CALIBRATION | Explicitly sRGB-tagged native AppKit reference window: three captures at **0.99497462** |
| HARDCODE AUDIT | No sample names, executable name, sample hash, selected backend ID or winning alias in the three v2 engine files; identity-free ranking signature and score/order tests |
| TESTS | **39/39** Python tests (9 v0, 17 v1, 13 v2); CTest **1/1**; actual Wine experiments and TrackMania preflight pass |

The defect is a color-output difference. The application draws a recognizable
triangle; it does not produce a catastrophic blank scene in the valid baseline.
An interior expected pixel `(242,13,6)` is captured as `(255,0,0)` under OpenGL;
at another coordinate `(64,191,96)` becomes `(0,194,83)`. These are source-based
RGB comparisons, not a visual judgement. Color presentation/management is a
plausible cause, but no source-level root cause was established. This report
does not claim a specific OpenGL shader defect or explain the driver internals.

## Testcase and provenance

[BasicHLSL11](https://github.com/microsoft/DirectX-SDK-Samples/tree/main/C%2B%2B/Direct3D11/BasicHLSL11)
was inspected first. It brings DXUT, mesh/camera/UI state and legacy D3DX
dependencies. No second D3D11 configuration was verified during this research.
It was rejected for the bounded initial experiment, not declared incompatible
or universally working. It was not compiled or scored.

[Tutorial02 source](https://raw.githubusercontent.com/microsoft/DirectX-SDK-Samples/main/C%2B%2B/Direct3D/Tutorials/Tut02_Vertices/Vertices.cpp)
provides a smaller lawful test under the Microsoft MIT license. Its original
rendering uses transformed vertices `(150,50)` red, `(250,250)` green,
`(50,250)` cyan and a blue clear color. The source adaptation preserves this
rendering. It adds a fixed 300×300 borderless client, DPI awareness, successful
Present counters, 16 ms pacing, and a bounded 16-second lifetime.

[Tutorial01 source](https://raw.githubusercontent.com/microsoft/DirectX-SDK-Samples/main/C%2B%2B/Direct3D/Tutorials/Tut01_CreateDevice/CreateDevice.cpp)
clears to blue. It receives the same observation protocol and bounded render
loop. Both binaries are research adaptations, not unmodified Microsoft
release executables. The main failure is naturally observed between existing
backends; there is no deliberately incompatible synthetic backend fixture.
The independent oracle is mathematical (permitted category D/C), rather than
a screenshot from native Windows. The native macOS control validates capture
of the reference image; it is not a native Windows D3D reference execution.

| Artifact | SHA-256 |
| --- | --- |
| BasicHLSL11.cpp inspected | `30737f278d9ef8dbaab57338f4e274fe7f65d29c3a778127f421581b74260dea` |
| Original Vertices.cpp | `eafd032bbe86e1269b7756341998438badf56aeeca10fad190cbf48f2ff67731` |
| Adapted Vertices source | `3ae8dacfd12b05820c86e073c4a0ae6ef97372d69a276da46bc615498c53e870` |
| Main EXE, including renamed copy | `ae07dffb54ab3e0f2b0f65dac5a70d2357ad223d347982f2df9dfb08fff87f51` |
| Original CreateDevice.cpp | `98f4342fd0668f5671df05b4c3be9e69da53addb5d301b53c4b4a1ccf221af0f` |
| Second EXE | `ddbcdbad6582407efeb16e6d7c4d747f69f27a5ab5a5223608a265fe1514a7d1` |
| Triangle reference PNG | `87b6a8ff832daf92944d95a6b2fc0b5b307d98796a325ee4948d3ba1e71ced73` |
| Frozen oracle JSON | `b5dfb8f32bcb735c5881788600571f0d36cff49eae9569d02e04c95fb5a8de7c` |

## Runtime capabilities and controlled mutation

All scored profiles use `.awiline-dev/build/wine-11.0-ft-vulkan`, Wine 11.0,
FreeType 2.14.3, x86 WoW64 on Rosetta. Wine executable SHA-256 is
`9ad2e48e91ccf19b51205efff923975cc5d15470caafcd23ab1b74310f0600f6`;
config.log SHA-256 is
`b34754a694e3b82655e5c4decf203c4f2901053dd74d1c2a482ce550f6dd470c`.
The build's actual runtime probes, rather than a build-directory name, establish
availability. Its `--without-opengl` configure argument alone did not establish
absence of the macOS OpenGL path: actual Wine logs and rendered output verify it.

| Profile | Graphics-only configuration | Runtime evidence |
| --- | --- | --- |
| WineD3D/OpenGL | `HKCU\Software\Wine\Direct3D: renderer=gl`, `d3d9=b` | Wine log selects OpenGL, actual window/captures and hundreds of Presents |
| WineD3D/Vulkan | `renderer=vulkan`, `d3d9=b` | Wine log selects Vulkan; MoltenVK creates device on Apple M2 |
| D9VK/Vulkan | app-local reviewed `d3d9.dll`, `d3d9=n` | native DLL load, `DXVK: v1.10.3-20230507-async (macOS)`, MoltenVK and actual captures |

Common overrides disable `mscoree,mshtml` as in the v1 isolated environment.
Every source directory has the same minimal `dxvk.conf` containing only
`dxvk.enableAsync = False`; no game-specific reference configuration was copied.
A profile change is one logical graphics-backend change, including its required
DLL/override or renderer registry setting. Wine version, subject bytes, reference
and unrelated runtime features remain constant within comparisons.

Catalog graphics metadata records availability, D3D9 API support, x86 guest,
arm64 host, mutation description, source/license, exact payload hashes and a
successful local probe. The initial discovery catalog marked availability as
provisional; final selection uses the subsequently verified catalog. Unverified
D3D11/D3DMetal coverage is not advertised. No proprietary CrossOver, Porting Kit
or Wineskin installation components were used.

### Dependency provenance

- Wine 11.0: existing public-source local build, LGPL-2.1-or-later.
- D9VK: public [Sikarugir-App/d9vk](https://github.com/Sikarugir-App/d9vk),
  revision `f229921c1b7f14edeadeccff04a9e65d0a016148`, zlib license; existing
  public TrackMania-MacOS runtime bundle 0.3.0 with its two recorded public
  volume-stride/texm3x3vspec patches. No patches were made for Doctor v2.
  DLL SHA-256: `6e6231f605bf651bba3c7a145af2e9f1719bffa49b6924ec3c504de12e737128`.
- MoltenVK 1.4.2: Khronos public source, Apache-2.0; dylib SHA-256
  `38090584b3021d098212d9ca95268dbc05292943ed63ad4be198962b644556c5`.
  Local `sources.json`, `build-info.json` and `licenses/` are in
  `.awiline-dev/reference-tmnf/support/runtime/0.3.0/`. These are bundle build
  provenance, not the host's compiler/OS versions. The bundle's full Wine runtime
  was not used; the three profiles use Awiline's existing Wine build.
- Pillow **11.3.0**, [public source](https://github.com/python-pillow/Pillow),
  installed distribution declares **MIT-CMU**; numpy **2.0.2**,
  [public source](https://github.com/numpy/numpy), BSD-3-Clause with bundled
  component notices in its installed LICENSE.txt. Both already existed locally;
  no package was installed. Only image/color conversion and numeric arrays are used.
- Python **3.9.6**, Apple Swift **6.3.2** (`swiftlang-6.3.2.1.108`), MinGW
  GCC **16.1.0**, Apple system AppKit/ScreenCaptureKit/CoreGraphics/ImageIO.

## Oracle and capture contract

At integer D3D9 pixel coordinates `(x,y)`, barycentric weights are
`a=(250-y)/200`, `b=(x-50-0.5*(250-y))/200`, `c=1-a-b`.
Inside the triangle, expected RGB is rounded `(255a,255(b+c),255c)`; outside
is `(0,0,255)`. Inclusive edge coverage differs slightly from GPU fill rules;
the preregistered tolerance accommodates this without backend-specific masks.

Reference/threshold registration preceded candidate execution. Resolution is
300×300, color space sRGB, no crop, alpha composited over black. Captures are
usually 600×600 at Retina scale 2, then reduced with fixed BOX resampling.
Aspect-ratio mismatches are measurement errors. ICC conversion preserves alpha;
there is no per-backend contrast, gamma correction, image alignment or edge crop.

The native helper uses PID-scoped ScreenCaptureKit desktop-independent window
capture, omits shadows/cursor, and converts through an sRGB CoreGraphics context.
It chooses visible windows before area and rejects a hidden window. It never
matches titles, application names, screenshot content or a winning backend.
The system may supply a calibrated source profile without a named color space;
records truthfully retain `source_colorspace: unknown` in that case. The output
conversion target is explicitly sRGB and the independent native calibration
passes the same fixed oracle. This does not establish portable color behavior
on every display profile or macOS version.

After at least 60 successful Presents and a four-second lower delay, three
captures are taken one second apart. Transient capture attempts are retained
and can be retried within a 60-second process bound. The sample is static: no
camera animation or arbitrary time-frame matching is involved. Actual valid
runs recorded 690–840 successful Presents, visible windows, and exit **0**.

This observation protocol requires instrumented programs writing
`graphics-signals.json`. It is not an automatic frame-count probe for arbitrary
unmodified games. Missing telemetry, unavailable capture, hidden windows or a
geometry mismatch remain `UNMEASURABLE`; they do not establish bad rendering.
The helper assumes the largest visible window of the launched PID is relevant.
Multi-window apps, detached launchers and semantic scene selection remain outside
the validated scope.

## Deterministic metric and decisions

Let MAE be mean absolute channel error divided by 255, F the fraction of pixels
whose maximum channel error is at most 8/255, and E the mean absolute difference
of signed horizontal/vertical luminance gradients divided by two. Luminance
weights are `(0.2126,0.7152,0.0722)`.

`RenderScore = 0.6*(1-MAE) + 0.3*F + 0.1*(1-E)`

The score is bounded to 0..1. Degenerate dimensions, nonfinite values and
invalid RGB ranges are rejected before calculation. Threshold **0.98**,
significant progress **0.02**, and maximum within/between-run spread **0.01**
were set before results. The minimum of three capture scores is the run score.
All component metrics and image hashes remain in the evidence.

| Profile | MAE | F | E | Score |
| --- | ---: | ---: | ---: | ---: |
| OpenGL | 0.01550245 | 0.79722222 | 0.00124881 | 0.92974031 |
| WineD3D/Vulkan | 0.00297550 | 0.99576667 | 0.00173866 | 0.99677084 |
| D9VK/Vulkan | 0.00212870 | 0.99687778 | 0.00122307 | 0.99766381 |

This metric is a declared engineering tolerance, not a universal perceptual
quality measure. Both alternatives pass. Their small score difference does not
establish a generally superior backend; the selection simply maximizes the
measured objective in this experiment.

| Mathematical reference | OpenGL baseline | D9VK candidate |
| --- | --- | --- |
| ![Reference](doctor-v2-artifacts/reference.png) | ![OpenGL output](doctor-v2-artifacts/baseline-opengl.png) | ![D9VK output](doctor-v2-artifacts/candidate-d9vk.png) |

These are the archived normalized frames. Scores above are calculated from pixels,
not from a human or model inspecting this comparison.

Explicit device/window/zero-frame failure is `GRAPHICS_INIT`. Positive creation
and Present evidence plus a valid below-threshold frame is `GRAPHICS_OUTPUT`.
Missing-import evidence, nonzero/crashing processes and timeouts are separately
gated. Excessive capture variance is `UNRELIABLE_CAPTURE` and cannot win.

Candidates require advertised API, guest/host architecture and verified
availability, then rank by declared mutation count with stable identifier ties.
Each starts from another clean clone. All eligible candidates are measured;
selection includes the baseline and will not select a worse or insignificantly
better retry. Per-candidate outcomes distinguish `SAME_FAILURE`, `REGRESSED`,
`DIFFERENT_FAILURE`, `PROGRESSED` and `FUNCTIONAL_SUCCESS`. A baseline already
passing returns `NO_GRAPHICS_FAILURE` without candidate execution.

## Repeatability, isolation and adversarial evidence

| Run | OpenGL | WineD3D/Vulkan | D9VK/Vulkan | Selected |
| --- | ---: | ---: | ---: | --- |
| final-cold-1 | 0.92974031 | 0.99677084 | 0.99766381 | D9VK |
| final-cold-2-renamed | 0.92974031 | 0.99677084 | 0.99766381 | D9VK |
| confirmed-fresh | 0.92974031 | 0.99677084 | 0.99766381 | z-path = D9VK |

Within every row, all three captures have identical scores. Across rows each
profile's score spread is **0.0**. Run two changes EXE filename to
`unlabelled.exe`, moves it under `varied path/nested`, and reverses the catalog.
The same EXE hash persists. The fresh run uses a new `wineboot --init` seed and
opaque backend IDs: WineD3D/Vulkan `a-path` executes first; D9VK `z-path`
executes last and wins. Backend identity is absent from the reference.

Every invocation records executable imports/hash, complete catalog/payload
hashes, oracle and code hashes, native helper hash, host and source path before
diagnosis. Engine files/helper binaries are snapshotted locally per invocation.
Each run saves a full before-execution environment inventory and verifies the
source prefix remained unchanged. Fingerprints cover registry bytes, drive C
contents, prefix metadata, drive mappings, runtime and overrides. Exact registry
hashes differ between independently created prefixes; reproducibility concerns
the repeated outcomes, not equality of registry timestamps/content.

Each Wine command, including version probes, has explicit WINEPREFIX. HOME and
TMPDIR are isolated; host Z: mapping is removed and outgoing copied symlinks are
checked by the unchanged v1 implementation. Catalog environment settings cannot
override isolation variables. No sudo, security disablement, remote-script
execution, package installation or proprietary compatibility source was used.
Prefix isolation is not a security sandbox for hostile executables.

## Failed attempts and corrections

These failures were retained and are not counted as successful controls:

1. First capture helper asserted in WindowServer initialization. Explicit AppKit
   initialization fixed this. `wineserver -k` returning 1 without a server also
   stopped initial preparation; shutdown now permits that result and verifies `-w`.
2. A D9VK first run had slower initialization. Early failed captures consumed
   the capture quota and a 25-second bound expired. Frame-triggered retries and
   a 60-second bound fixed observation; the original failed attempt remains.
3. A discovery run overlapped helper metadata recompilation. It establishes
   availability, not final frozen-code efficacy evidence. Final run registrations
   identify their exact code/helper revisions.
4. Fullscreen/other-Space visibility initially prevented captures. The user
   switched to the test desktop. A proposed all-window fallback then selected a
   **hidden 500×500 Wine service window**, larger than the real 300×300 sample.
   Black captures caused false `GRAPHICS_OUTPUT` labels, including false negative
   control failures. Native calibration alone did not reveal that window-selection
   bug. PID-scoped native window inventory established the cause. The final helper
   ranks visibility before area, rejects hidden windows, and the classifier has a
   visibility regression check. Old false labels are explicitly marked invalid in
   the evidence, not silently rewritten as success. Final valid frames match the
   earlier successful captures exactly. This is a material limit of naive capture.
5. Independent code review found isolation environment overrides, selection of a
   worse retry, capture timeout losing evidence, and 1×1/NaN false perfect scores.
   All were fixed with regression tests. Re-review found no blocking issue in the
   bounded research code. These are not production-readiness claims.

The remaining Wine logs contain Bluetooth/driver setup diagnostics, unsupported
state fixmes, an initial OpenGL framebuffer error and shader/DXVK cache notices.
They are archived. No remaining loader failure, crash or timeout occurs in the
valid final trials. Audio is not available in this runtime and was not tested.
The working TrackMania path still uses its separate Wine/FreeType runtime.

Disposable failed/discovery prefix copies were pruned after retaining reports,
content inventories, logs, captures and observed telemetry. Source seeds and
successful final prefixes remain under `.awiline-dev/doctor-v2/`; pruning lists
are retained there. No unrelated or user-game data was removed.

## Commands and reproducibility

Commands below ran from `/Users/alibi/Documents/Awiline`. Output directories
must be new; the scripts refuse to overwrite a trial. Source downloads were
explicit HTTPS file downloads from Microsoft's official repository, never
executed remote scripts. Exact compiler argument arrays are in the two setup
registrations. The recorded compiler invocation was:

```sh
i686-w64-mingw32-g++ -O2 -DUNICODE -D_UNICODE -municode \
  -static-libgcc -static-libstdc++ <adapted-source.cpp> -ld3d9 -lgdi32 -o <subject.exe>
swiftc -parse-as-library scripts/doctor-capture-window.swift -o .awiline-dev/doctor-v2/capture-window
swiftc tests/scripts/doctor_v2_reference_window.swift -o .awiline-dev/doctor-v2/reference-window
python3 -B tests/scripts/doctor_v2_experiment.py
python3 -B tests/scripts/doctor_v2_experiment.py clear
```

The first final cold invocation was:

```sh
python3 -u -B scripts/awiline-doctor-v2.py \
  --source-prefix "$PWD/.awiline-dev/doctor-v2/seed/prefix" \
  --executable "$PWD/.awiline-dev/doctor-v2/seed/prefix/drive_c/subject/subject.exe" \
  --catalog .awiline-dev/doctor-v2/catalog.json \
  --oracle .awiline-dev/doctor-v2/oracle-triangle.json \
  --baseline wined3d-opengl \
  --output .awiline-dev/doctor-v2/final-cold-1 \
  --capture-tool "$PWD/.awiline-dev/doctor-v2/capture-window"
python3 -u -B tests/scripts/doctor_v2_validate.py
python3 -u -B tests/scripts/doctor_v2_validate.py resume-controls
```

The final corrected control sequence used the same `experiment()` and
`native_calibration()` calls now exposed as `doctor_v2_validate.py
confirmed-controls`. It was executed through a Python `runpy` invocation
before that convenience CLI branch was added. It created `confirmed-fresh`,
`confirmed-negative`, `confirmed-second`, and `confirmed-native`; no new
measurement or ranking code was added for those applications.

```sh
python3 -B tests/scripts/doctor_v2_report.py
python3 -B -m unittest discover -s tests/scripts -p 'test_awiline_doctor_v*.py' -v
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
WINEPREFIX="$PWD/.awiline-dev/doctor-v2/version-preflight" scripts/trackmania-preflight.sh
git diff 3a7ede0 -- scripts/awiline-doctor-v0.py scripts/awiline-doctor-v1.py src app CMakeLists.txt
```

The export asserts repeated threshold crossings, visibility/capture availability,
unchanged sources, last-candidate selection, baseline-good short circuit, second
executable success, native calibration and harmless variation before emitting
G5. Full environment inventories and logs accompany the summary. The final
production-path diff is empty; TrackMania preflight verifies runtime/game hashes,
Rosetta and bottle readiness. These checks did not launch another race.

## Comparison and research judgement

| | v0 | v1 | v2 |
| --- | --- | --- | --- |
| Failure class | TEXT_FONT | MISSING_DEPENDENCY | GRAPHICS_OUTPUT |
| Program | TrackMania | GNU sed 4.2.1 | Microsoft D3D9 Tutorial02 |
| Crash required | Yes, controlled artifact | No; loader failure | No; exit 0 |
| Diagnostic signal | Symbolized crash artifact | Loader/import evidence | Objective output quality + window/Present evidence |
| Candidate source | Runtime capability | Provider manifest | Graphics capability catalog |
| Retry | Isolated | Isolated | Isolated |
| Oracle | Fatal signature disappeared | Exact functional bytes | Preregistered render correctness |
| Result | LEVEL 4 / PROGRESSED, race separately confirmed by user | LEVEL E | G5 in this bounded experiment |

**PROMISING EVIDENCE.** There are now three distinct observed mechanisms:
font-path failure, missing import providers, and noncrashing color-output
deviation. Diagnosis and candidate selection do not branch on application
identity; isolated changes and independent checks establish causal progress.
v2 adds measured output correctness and a successful baseline-good control.

The evidence remains curated: a reconstructed v0 state, a v1 catalog expanded
by the investigator, and instrumented v2 tutorials with externally supplied
mathematical references. v0's automated oracle established crash removal rather
than autonomous gameplay correctness. Capture required repair and user desktop
visibility. This does not yet establish a general unattended compatibility
search service for unseen commercial games, so the verdict is not promoted to
STRONG solely because there are three classes.

**Recommended next step: a narrow integrated Doctor subsystem, before a fourth
failure class.** The highest product value is consolidating run records,
capability catalogs, isolated retries, capture readiness and explicit
verified/unknown outcomes into a reviewable user flow. The discovered wrong-window
false positives show why those foundations matter. v2 render verification must
remain opt-in for workloads with valid deterministic references; it must not
grade arbitrary gameplay screenshots or silently change working game settings.
Neither subsystem integration nor a fourth class was implemented in this task.
