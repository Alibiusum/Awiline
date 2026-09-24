# Awiline Doctor v0: controlled compatibility experiment

Verified 2026-09-24 on macOS 26.6.2 / Apple M2. This is a separate research CLI;
the normal Awiline GUI and `awiline run` paths are unchanged.

## Design

`scripts/awiline-doctor-v0.py` takes an executable inside a source Wine prefix,
an explicitly selected baseline build, a directory of locally available Wine
builds, and a fresh output directory. It reads each build's `config.log` and
actual `wine --version`, then records a machine-readable capability manifest.
Unobserved properties remain `null`. Runtime names are identifiers, never a
source of capability truth.

For each launch the runner clones the prefix with APFS `clonefile` copies,
redirects external absolute user-directory symlinks into the experiment
directory, removes Wine's `Z:` mapping to the host root, and sets explicit
`WINEPREFIX`, `HOME`, and `TMPDIR`. It captures Wine output and snapshots
crash/log artifacts before and after. A new or changed fatal artifact marks a
run failed even when Wine returns zero. Address symbolization uses the crash
log's module range and the matching Wine PE debug image. Ranking uses a small
general capability-domain map and prefers the fewest capability changes in
the same Wine version. It does not inspect executable name or game title.

`PROGRESSED` means the old fatal signature disappeared and the candidate
survived at least five seconds longer. It does **not** mean gameplay was
verified. A timed-out candidate may be waiting at a dialog. The optional
macOS window probe is best effort; `null` means no reliable window evidence.
The generated `better-configuration.json` is a recommendation with status
`progressed_unverified`, not a promotion into the ordinary runtime catalog.

## Reproduce

The source prefix must be a disposable seed. The first attempt cloned the
current working `trackmania-official` prefix and did **not** reproduce the
historic crash on the old Wine in 15 seconds. Its report is at
`.awiline-dev/doctor-v0/controlled-1/report.json`. This is an important
state-dependence limitation, not a Doctor success.

For the controlled case, a seed was made by cloning the older, pre-FreeType
`trackmania-demo` prefix and cloning the official 2.11.26 game directory into
its `C:` drive. The official EXE hash is
`3847cf9f20bfc63914450060ed528c12104f743d96ad23d6e76abd178de8c84f`,
matching the working installation. This setup is a reconstructed test fixture,
not the original untouched official prefix. The runner then received only
prefix/executable paths, baseline build, and the runtime catalog root:

```sh
python3 scripts/awiline-doctor-v0.py \
  --source-prefix "$PWD/.awiline-dev/doctor-v0/seed-official/prefix" \
  --executable "$PWD/.awiline-dev/doctor-v0/seed-official/prefix/drive_c/Program Files (x86)/TmNationsForever/TmForever.exe" \
  --baseline-build "$PWD/.awiline-dev/build/wine-11.0-rosetta" \
  --catalog-root "$PWD/.awiline-dev/build" \
  --output "$PWD/.awiline-dev/doctor-v0/controlled-final" \
  --baseline-timeout 18 --retry-timeout 24
```

The output path must be new. Reports and isolated prefixes remain there for
inspection. No game install, Wine source, or working bottle was modified.

## Observed result

| Run | Exit | Duration | New crash | Classification | Result |
| --- | ---: | ---: | --- | --- | --- |
| Old Wine 11.0 without FreeType | 0 | 2.506 s | `gdi32.dll!ScriptString_pSize:access_violation` | `TEXT_FONT` | Failure |
| Wine 11.0 with FreeType 2.14.3 | timeout | 24.036 s | none | visible `TmForever Network check` | `PROGRESSED` |

The final report is `.awiline-dev/doctor-v0/controlled-final/report.json`.
Intermediate run prefixes and the renamed/negative seed prefixes were removed
after saving their reports, Wine logs, and crash artifacts. The final run
prefixes and the official seed remain for inspection and repeatability.
The candidate with FreeType changed one recorded capability relative to the
baseline. The FreeType+Vulkan build changed two and ranked second. The same
old fatal signature was absent after retry. The original source artifacts
were unchanged. The framebuffer warning survived in the successful retry;
audio still has no working driver. The retry was stopped at its bounded
timeout; this experiment alone does not claim a playable race.

The adversarial run copied the same official EXE to `OpaqueProbe.exe`. It
produced the same baseline signature and selected the same candidate, with
`PROGRESSED` after retry. Its report is
`.awiline-dev/doctor-v0/renamed-1/report.json`. This checks filename
independence for this case; the game still reported its own identity in logs.

The negative control compiled `tests/windows/missing_dll_probe.c` as a PE32
executable. It deliberately attempted to load a nonexistent DLL and exited
42 (`ERROR_MOD_NOT_FOUND` 126). Doctor marked failure, classified the
unresolved failure as `UNKNOWN`, and proposed **no** FreeType candidate.
The report is `.awiline-dev/doctor-v0/negative-1/report.json`. Doctor v0 does
not yet parse this missing-DLL output into a dependency hypothesis.

## Current limits

- Capability detection covers local Wine build flags and a few directly
  inspected binaries. Mono and Gecko remain unknown. A runtime's actual
  per-prefix DLL overrides are outside this v0 manifest.
- Crash discovery is bounded to cloned user and temp directories plus Wine
  output. Programs writing elsewhere may escape detection.
- Symbolization requires a matching local Wine PE debug image and
  `i686-w64-mingw32-addr2line`.
- A stale/advanced prefix can suppress the original failure. Doctor does not
  reconstruct history automatically; the first attempt demonstrated this.
- Window visibility is best effort. Gameplay, input, and image quality need
  separate verification.
- A different candidate crash is reported separately; the runner does not
  iterate through the entire catalog or mutate the ordinary launch profile.

## Verification commands

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/scripts -p 'test_awiline_doctor_v0.py' -v
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
git diff --check
```
