# A3 Runtime Core

## Objective

Provide a small C++20 command-line foundation that persists isolated Awiline bottles, selects a logical Wine runtime, launches processes without a shell, and verifies both x64 and x86 Windows PE execution.

## Implemented scope

### Core and process boundary

- `Status`, `StatusOr<T>`, and deterministic error categories provide non-exceptional normal error flow.
- `Paths` centralizes the injected repository root and `.awiline-dev` layout.
- `Environment` represents the complete child environment.
- `PosixProcessRunner` uses `posix_spawn()` without a shell and preserves the executable, argument boundaries, child environment, normal exit code, and termination signal.
- Each managed run starts in a new process group. `SIGINT` is recorded by a minimal signal handler; cleanup and waiting happen afterward in normal control flow.
- Optional child working directories use a spawn file action; the parent process working directory never changes.

### Bottle persistence and orchestration

- `BottleId` rejects traversal and unsafe persisted identifiers.
- `BottleMetadata` stores only the logical `runtime_id`, prefix mode, and bootstrap add-on policy. It does not store Rosetta or executable paths.
- `BottleStore` publishes new bottles by same-filesystem staging rename, atomically replaces state files, rejects symlink bottle roots, and lists bottles deterministically.
- Persisted states are `creating`, `ready`, and `broken`.
- `BottleManager` creates the skeleton, bootstraps Wine, performs a filesystem health check, and transitions to `ready`. A failed published bottle is retained as `broken` for diagnosis.

Development bottles use:

```text
.awiline-dev/state/bottles/<id>/
    metadata.conf
    state
    prefix/
```

### Runtime and Wine policy

The default development descriptor is:

```text
id: wine-11.0-rosetta
host: arm64
Wine host: x86_64
guest x64: supported
guest x86: supported
CPU translation: Rosetta
Wine: .awiline-dev/build/wine-11.0-rosetta/wine
```

This runtime includes the validated Gcenx/CrossOver Wine change 20760,
`wow64cpu: rosetta2 thunks`. The unpatched `wine-11.0-rosetta-baseline`
descriptor remains available at `.awiline-dev/build/wine-11.0-minimal/wine`
only for legacy bottles and reference. The reproducible build record is in
`docs/WINE_RUNTIME.md`.

`RuntimeController` constructs a controlled allowlisted macOS environment. It never inherits parent `WINEPREFIX`, `WINEARCH`, `WINEDLLOVERRIDES`, or `WINEDEBUG`.

Bottle bootstrap invokes the selected Wine loader with:

```text
wineboot --init
```

and explicitly sets:

```text
WINEPREFIX=<bottle prefix>
WINEARCH=wow64
WINEDLLOVERRIDES=mscoree,mshtml=
```

The override is the proven A2 add-on bootstrap workaround and is applied only during bootstrap. Normal Windows application execution sets the bottle `WINEPREFIX` but does not retain `WINEARCH` or `WINEDLLOVERRIDES`.

On cancellation, `RuntimeController` invokes the selected runtime's `wineserver -k` directly, without a shell, using the exact managed bottle `WINEPREFIX`. This requests shutdown only for that bottle's Wine server before the owned process group receives `SIGTERM` and, after a bounded grace period, `SIGKILL`. No process-name-wide kill is used.

This path was verified on 2026-07-27 with the `trackmania-test` bottle while `TmForeverLauncher.exe`, that bottle's source-built wineserver, and its `winedevice.exe` processes were alive. `Ctrl+C` returned 130, the launcher and all processes with open files under the exact bottle prefix were gone, and the pre-recorded Gamesss/Wineskin process set remained alive. This verifies cancellation cleanup only; it does not change or resolve TrackMania's WineD3D framebuffer behavior.

Readiness additionally requires real `system32` and `syswow64` directories, non-empty PE core files with `MZ` signatures, and the x86 `ntdll.dll`, `kernel32.dll`, and `kernelbase.dll` set under `syswow64`. A zero Wineboot exit alone is not sufficient.

### CLI

Implemented commands:

```text
awiline --version
awiline doctor
awiline bottle create <id>
awiline bottle list
awiline bottle inspect <id>
awiline run --bottle <id> [--cwd <path>] <windows-executable> [-- args...]
```

`awiline run` uses the Windows executable's parent directory by default. An explicit absolute `--cwd` overrides that behavior. Normal child exit codes are returned unchanged. A run cancelled with `Ctrl+C` is reported as cancellation by `SIGINT` and returns 130 rather than a spawn failure.

`doctor` is read-only. Its Wine version query uses loader-level `--version` with an explicit absent sentinel `WINEPREFIX`, and verifies that the sentinel remains absent.

## Build and test

```sh
cmake -S /Users/alibi/Documents/Awiline \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp \
  -G "Unix Makefiles"
cmake --build /Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp
ctest \
  --test-dir /Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp \
  --output-on-failure
```

The unit-test executable also passes when started from `/private/tmp`, confirming that repository and child working-directory behavior does not depend on the caller's current directory.

## Verified Wine end to end

Verification date: 2026-07-27.

The CLI created the managed `mvp-e2e` bottle with the current runtime and persisted it as `ready`. Its `syswow64` directory contained 854 regular files. The three inspected `system32` core DLLs were PE32+ x86-64, and the corresponding `syswow64` DLLs were PE32 Intel 80386.

From `/private/tmp`, the x64 smoke executable returned:

```text
Hello from Awiline Windows PE!
Compile-time target: x86_64 / PE32+
```

The x86 smoke executable returned:

```text
Hello from Awiline Windows PE!
Compile-time target: i386 / PE32
```

Both were launched through `awiline run --bottle mvp-e2e` and exited successfully.

Within the restricted Codex sandbox, Wine server creation still reports `wineserver: bind: Operation not permitted`. The same CLI command completed outside that sandbox; this is the previously documented sandbox-local binding limitation.

## Verified D3D9 graphical smoke

The test-only source is:

```text
tests/windows/awiline_game_smoke.cpp
```

It creates a visible Win32 window and D3D9 HAL device, draws an animated background, movable player rectangle, moving object, and progress bar, and processes arrow/WASD and ESC input. Its bounded `--auto-test` returns 0 only after 120 successful render and `Present` iterations.

Build both Windows architectures with the existing MinGW 16.1.0 compilers:

```sh
cd /Users/alibi/Documents/Awiline
./scripts/build-game-smoke.sh
```

The ignored outputs verified on 2026-07-27 were:

| Artifact | PE architecture | SHA-256 |
| --- | --- | --- |
| `.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x86.exe` | PE32 Intel 80386 | `a5a017f5a370034539722e941e5ad553dc158683f41378b09d53c25ae3d1eaab` |
| `.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x64.exe` | PE32+ x86-64 | `7110158cdf3cff59193c94d4b1d6996c8dbf629d2fc4b6425b03a8f6415400b7` |

Both automated tests were launched from `/private/tmp` through `awiline run --bottle mvp-e2e`. The x86 result was:

```text
PASS: D3D9 device rendered and presented 120 frames (i386 / PE32)
```

The x64 result was:

```text
PASS: D3D9 device rendered and presented 120 frames (x86_64 / PE32+)
```

Wine logs identified WineD3D's OpenGL path with Apple's GL vendor. Vulkan was not used. The existing `wine-11.0-minimal` runtime was sufficient, so Wine was not rebuilt.

Observed non-fatal warnings included disabled Vulkan, Apple GL vendor fallback identification, an x86 mapped-buffer copy performance warning, an unsupported line-pattern state, and a fixed-function GLSL varying warning.

## Intentionally not implemented in this checkpoint

- Wine Mono, Wine Gecko, or offline/cached add-on package handling
- Runtime download, update, or automatic migration
- Production `~/Library/Application Support` paths
- Standard-output or standard-error capture and log routing
- Asynchronous process control beyond synchronous `SIGINT` cancellation, or timeouts
- Steam or Duck Game integration
