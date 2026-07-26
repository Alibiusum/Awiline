# Awiline CLI MVP

Verification date: 2026-07-27.

## Verified scope

The current Awiline MVP provides:

- persistent isolated development bottles;
- logical runtime selection through `runtime_id`;
- shell-free child process execution with a controlled environment;
- Wine Wow64 bootstrap and filesystem health checks;
- CLI creation, listing, inspection, diagnosis, and execution;
- x64 and x86 Windows PE console execution; and
- test-only x64 and x86 Win32/Direct3D 9 graphical execution.

The strongest graphical result is:

```text
PASS: D3D9 device rendered and presented 120 frames (i386 / PE32)
```

This was produced by the x86 smoke executable launched through the Awiline CLI. It is a bounded compatibility proof, not a claim that arbitrary Windows games work.

## Architecture

```text
CLI
 |
 v
BottleManager
 |             \
 v              v
BottleStore   RuntimeController
                  |          \
                  v           v
             RuntimeCatalog  ProcessRunner
                                  |
                                  v
                         source-built Wine 11.0
```

- `BottleStore` owns persistent metadata, state, and prefix layout.
- `BottleManager` owns the `creating` → `ready` / `broken` workflow.
- `RuntimeCatalog` maps a logical runtime ID to runtime implementation facts.
- `RuntimeController` owns Wine environment, bootstrap, health, and normal-run policy.
- `ProcessRunner` is Wine-agnostic and invokes `posix_spawn()` without a shell.

Bottle metadata does not contain Rosetta, Mach-O architecture, or a Wine executable path. Replacing the runtime implementation is isolated behind `RuntimeId` and `RuntimeCatalog`.

## Current runtime

```text
runtime_id: wine-11.0-rosetta-baseline
host architecture: arm64
Wine host architecture: x86_64
guest x64: supported
guest x86: supported
CPU translation: Rosetta
Wine version: wine-11.0
Wine path: /Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-minimal/wine
```

This is an intentionally prototype/legacy runtime. It depends on Rosetta 2. A2.5 research concluded that independently porting the required FEX Darwin memory architecture is currently NO-GO; no FEX implementation is part of this MVP.

## Bottle schema

The verified `mvp-e2e` metadata is:

```text
schema_version=1
id=mvp-e2e
runtime_id=wine-11.0-rosetta-baseline
prefix_mode=wow64
bootstrap_addons=disabled_during_bootstrap
```

Its development layout is:

```text
/Users/alibi/Documents/Awiline/.awiline-dev/state/bottles/mvp-e2e/
    metadata.conf
    state
    prefix/
```

New bottles are published by a same-filesystem staging rename. State changes use same-directory temporary-file replacement. Symlink bottle roots and unsafe IDs are rejected.

## Bootstrap policy

Bootstrap explicitly sets:

```text
WINEPREFIX=<managed bottle prefix>
WINEARCH=wow64
WINEDLLOVERRIDES=mscoree,mshtml=
```

The override avoids the A2 Wine Mono/Gecko bootstrap stall long enough for Wine 11's i386 `Wow64Install` pass to populate SysWOW64. It is only a proven bootstrap workaround. Normal application execution does not retain `WINEARCH` or `WINEDLLOVERRIDES`.

Production Wine Mono, Wine Gecko, online add-on installation, and offline/cached add-on handling remain unresolved.

## Build and test Awiline

```sh
cd /Users/alibi/Documents/Awiline

cmake -S . \
  -B .awiline-dev/build/awiline-mvp \
  -G "Unix Makefiles"

cmake --build .awiline-dev/build/awiline-mvp

ctest \
  --test-dir .awiline-dev/build/awiline-mvp \
  --output-on-failure
```

The implementation uses C++20 and no third-party C++ library.

## CLI commands

```sh
awiline=/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline

"${awiline}" --version
"${awiline}" doctor
"${awiline}" bottle create game-test
"${awiline}" bottle list
"${awiline}" bottle inspect game-test
```

`doctor` is read-only. Its loader-level Wine version check uses an explicit absent sentinel `WINEPREFIX` and verifies that the sentinel remains absent.

Create defaults are:

```text
runtime: wine-11.0-rosetta-baseline
prefix mode: wow64
bootstrap add-ons: disabled_during_bootstrap
```

## Run the verified PE programs

The already-built A2 fixtures can be launched through the verified `mvp-e2e` bottle:

```sh
awiline=/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline

"${awiline}" run \
  --bottle mvp-e2e \
  /Users/alibi/Documents/Awiline/.awiline-dev/build/pe-smoke/hello-x64.exe

"${awiline}" run \
  --bottle mvp-e2e \
  /Users/alibi/Documents/Awiline/.awiline-dev/build/pe-smoke/hello-x86.exe
```

Verified outputs:

```text
Hello from Awiline Windows PE!
Compile-time target: x86_64 / PE32+
```

```text
Hello from Awiline Windows PE!
Compile-time target: i386 / PE32
```

## Build and run the graphical smoke program

Build both Windows architectures using the existing MinGW GCC 16.1.0 toolchains:

```sh
cd /Users/alibi/Documents/Awiline
./scripts/build-game-smoke.sh
```

Verified outputs:

| Artifact | Architecture | SHA-256 |
| --- | --- | --- |
| `.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x86.exe` | PE32 Intel 80386 | `1e3a41f94aa98d8de411a2f198d613f3d3d5ef9fce796136ae7727da6df84950` |
| `.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x64.exe` | PE32+ x86-64 | `beab4efade11ae817dd8f45200d1b79335fff65d4bf5cfa3fbe9c997fe7559a3` |

Run the bounded automated x86 graphics test:

```sh
/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline run \
  --bottle mvp-e2e \
  /Users/alibi/Documents/Awiline/.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x86.exe \
  -- --auto-test
```

Run interactive mode:

```sh
/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline run \
  --bottle mvp-e2e \
  /Users/alibi/Documents/Awiline/.awiline-dev/build/windows-game-smoke/awiline_game_smoke-x86.exe
```

Arrow keys or WASD move the player rectangle; ESC exits.

The observed backend was WineD3D using Apple's OpenGL implementation through winemac. Vulkan was not used. The original `wine-11.0-minimal` build was sufficient; no Wine rebuild was performed.

## Run another Windows EXE

Create a dedicated bottle, then use an absolute executable path:

```sh
awiline=/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline

"${awiline}" bottle create my-game

"${awiline}" run \
  --bottle my-game \
  --cwd "/absolute/path/to/game-directory" \
  "/absolute/path/to/game-directory/game.exe" \
  -- "optional argument"
```

Without `--cwd`, Awiline uses the executable's parent directory. A normal child exit code is returned unchanged.

## Duck Game status

Status: `FILES_NOT_AVAILABLE`.

The normal Steam library metadata contained App ID 105600 only. There was no App ID 312530 manifest, no `steamapps/common/Duck Game` directory, and no `DuckGame.exe`. Awiline did not authenticate to Steam, download game content, create a Duck Game bottle, or attempt a launch.

If a legitimate installation later appears at the normal path, the intended command shape is:

```sh
/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline run \
  --bottle duck-game-test \
  --cwd "/Users/alibi/Library/Application Support/Steam/steamapps/common/Duck Game" \
  "/Users/alibi/Library/Application Support/Steam/steamapps/common/Duck Game/DuckGame.exe"
```

Create `duck-game-test` first, and run this only after confirming the legitimate executable exists. Managed-runtime requirements such as XNA, .NET, Steam API, and audio have not been tested.

## Known limitations

- The current runtime requires Rosetta 2.
- Wine Mono/Gecko production handling is unresolved.
- Wine was built without Vulkan support.
- WineD3D identified Apple's GL vendor through a fallback and reported an x86 mapped-buffer copy performance warning.
- Wine reported non-fatal keyboard locale, Bluetooth driver, line-pattern, and GLSL varying warnings.
- Process execution is synchronous and has no cancellation or timeout support.
- Awiline does not yet capture or route child stdout/stderr into managed log files.
- Development state remains under `.awiline-dev`; production Application Support paths are not implemented.
- Wine server startup is blocked by the restricted Codex sandbox, so real Wine tests were run with the same Awiline commands outside that sandbox.
