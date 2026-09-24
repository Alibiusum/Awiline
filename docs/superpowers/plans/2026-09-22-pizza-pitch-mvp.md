# Pizza Pitch MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `dist/Awiline.app`, a native SwiftUI launcher that imports a Windows EXE, persists it, and launches it through the existing Awiline CLI and `runtime-promotion-smoke` bottle.

**Architecture:** A small SwiftUI app owns presentation and persisted game metadata. A Foundation `Process` adapter invokes the bundled Awiline CLI directly with an argument array; the C++ backend, runtime selection, and bottle implementation remain unchanged. A shell preflight validates the fixed demo environment before the pitch.

**Tech Stack:** Swift 6.3.2 compiler in Swift 5 language mode, SwiftUI, AppKit `NSOpenPanel`, Foundation `Process`, Bash, existing CMake/CTest backend.

---

### Task 1: Testable game model and launch arguments

**Files:**
- Create: `tests/macos/AwilineModelTests.swift`
- Create: `macos/AwilineModel.swift`

- [x] Write tests that require a persisted `GameEntry`, extension validation, and an exact shell-free CLI argument array.
- [x] Compile the tests without the production file and verify the build fails because the model API is absent.
- [x] Implement the minimal model, UserDefaults-backed store, launch status, and argument builder.
- [x] Compile and run the tests; expect `AwilineModelTests: PASS`.

### Task 2: Native launcher UI and process adapter

**Files:**
- Create: `macos/AwilineCLI.swift`
- Create: `macos/ContentView.swift`
- Create: `macos/AwilineApp.swift`
- Create: `macos/Info.plist`
- Create: `scripts/build-macos-app.sh`

- [x] Add a build smoke test that expects `dist/Awiline.app/Contents/MacOS/Awiline` and the bundled CLI; verify it fails before the script exists.
- [x] Implement a direct Foundation `Process` adapter with stdout/stderr capture and no shell.
- [x] Implement the native library empty state, EXE picker, persisted card, status badge, Launch action, and concise error alert.
- [x] Implement the deterministic `.app` bundle build script, copy the existing CLI as a resource, and ad-hoc sign the result.
- [x] Build the app and verify bundle contents, executable architectures, Info.plist, and signature.

### Task 3: Demo preflight

**Files:**
- Create: `tests/scripts/demo_preflight_test.sh`
- Create: `scripts/demo-preflight.sh`

- [x] Add fake-CLI tests for ready and failure scenarios; verify they fail because the preflight script is absent.
- [x] Implement checks for CLI, doctor, Rosetta, runtime, ready bottle, and demo EXE.
- [x] Run the fake tests and the real preflight; expect `AWILINE DEMO READY`.

### Task 4: Full verification

**Files:**
- No new production files.

- [x] Configure and build the existing C++ backend, then run CTest.
- [x] Run Swift model tests, preflight tests, app build, and real preflight.
- [x] Open `dist/Awiline.app`, select the x86 D3D9 smoke via Add Game, and verify the card.
- [x] Launch, verify the Windows graphical window, send movement keys, exit with ESC, and verify Ready.
- [x] Restart Awiline and verify the persisted card returns.
- [x] Re-check Git status and enumerate every changed file and remaining warning.
