# Standalone Awiline implementation plan

> Execute in the isolated checkout. Preserve the existing PCK fix. Use focused test-first changes and independent review before integration.

**Goal:** a relocatable application containing its runtime dependencies, with first-run provisioning and a supported-game Play action; no developer tools on the user's Mac.

**Architecture:** keep SwiftUI -> native CLI/Python -> Wine. Add a shared deployment layout instead of replacing existing launch architecture. Separate immutable bundle code from writable application data.

**Stack:** Swift/AppKit/SwiftUI, C++20, embedded arm64 CPython3.13.18, existing Wine11 x86_64, pinned native dependency closure and existing graphics providers.

## Fixed cross-component contract

```text
Awiline.app/Contents/
  MacOS/Awiline
  Helpers/awiline
  Helpers/doctor-window-probe
  Helpers/doctor-capture-window
  Frameworks/Python/bin/python3
  Frameworks/Wine/wine -> bin/wine
  Frameworks/Wine/server/wineserver -> ../bin/wineserver
  Frameworks/Wine/bin/{wine,wineserver}
  Frameworks/Wine/lib/...
  Frameworks/Wine/share/...
  Resources/standalone-layout       # exact bytes awiline-standalone-v1\n
  Resources/app/{launcher,doctor,scripts}/...
  Resources/support/{steam-status.exe,steamwebhelper-wrapper.exe}
  Resources/runtime-manifest.json
  Resources/graphics/...
  Resources/licenses/...
  Resources/sources/...
```

Bundle identity for standalone is `dev.awiline.app`; preserve existing development build identity. Standalone Info.plist minimum macOS26.0; do not change the development deployment claim implicitly.

Default mutable root is `~/Library/Application Support/Awiline`; cache root `~/Library/Caches/Awiline`. `AWILINE_DATA_ROOT` may select a separate owned absolute test-state root; never repurpose the real HOME or default Wine prefix. Existing internal `--repository-root` argument remains a compatibility name: in standalone it denotes the mutable application data root. The legacy `.awiline-dev` path derivation becomes a layout helper; do not physically copy the developer tree into the app.

Standalone `DevRoot()` / Python `layout.dev_root` = data root; development = repository/.awiline-dev. Source/app-code root is bundle Resources/app or developer repository. Wine executable is Frameworks/Wine/wine in standalone, existing dev runtime otherwise. Discover bundle Contents from the helper/module's actual resolved location and exact marker. Missing or malformed marker in a standalone build must never trigger development fallback. Resource paths and symlinks must remain inside their allowed bundle roots.

`Resources/runtime-manifest.json` schema1 contains `runtime_id`, `versions`, relative-to-Contents `files` (path/sha256), and `capabilities` groups (`steam_crypto`, `coreaudio`, `mouse_in_pointer`, `vulkan`, `wow64`) with verified existing-source provenance and relative file receipts. Expand paths only under the actual bundle Contents. Generate final receipts after install-name/signing transformations. Include support and graphics payload identities and source/license metadata; do not mark a game successful from module hashes alone.

Backend service additions: `prepare-steam`, `install-verified-game`, `launch-verified-game`. Keep snapshot/steam-start/steam-stop behavior for development. Snapshot includes a bounded `setup` object for mode/status/reason and the known title's install/verification scope. Initial supported AppID is5165210, prior verified build26260645; installed metadata determines actual scope. No credentials/SteamIDs enter Awiline metadata.

## Task1 — native paths and helper invocation

Files: `src/core/paths.{h,cpp}`, `src/main.cpp`, `src/cli/cli.cpp`, `src/runtime/runtime_catalog.cpp`, `CMakeLists.txt`; corresponding native path/CLI/catalog tests.

- [x] Add failing tests for injected standalone Contents/data roots, bundled Python/app-script/runtime selection, moved paths with spaces and unchanged developer paths.
- [x] Add `AWILINE_STANDALONE` CMake option. Standalone compilation must not embed the developer repository as a runtime fallback.
- [x] Extend Paths with explicit standalone mode and resource/Python/application-code/runtime/support locations; retain constructor behavior used by old tests.
- [x] In native main resolve the running helper and user data root; report unsupported/missing bundle layout clearly.
- [x] RunDoctorCommand uses the selected Python/script, isolated Python flags in standalone, and passes the selected mutable root. Preserve cancellation/process ownership and development flags.
- [x] Standalone runtime catalog exposes only actually bundled runtime IDs; do not invent old runtime aliases or silently substitute them.
- [x] Build and run native tests in a task-specific directory. Verify standalone CLI resolution using a synthetic moved bundle before real packaging.

Commands:
```sh
cmake -S . -B .awiline-dev/build/standalone-native -DCMAKE_BUILD_TYPE=Release
cmake --build .awiline-dev/build/standalone-native -j2
ctest --test-dir .awiline-dev/build/standalone-native --output-on-failure
```

## Task2 — Python deployment layout and clean first run

Files: new `launcher/layout.py` and setup/catalog helper, existing launcher/library/product/baseline/profiles/steam_environment/discovery modules; Doctor resource references/legacy adapters; focused Python tests. Do not modify runtime packager or Swift files in this task.

- [x] Add failing tests for standalone/dev path resolution, bundle escaping/malformed manifests, bounded setup states and no system-interpreter fallback.
- [x] Implement shared layout using the fixed contract; replace duplicated developer-root assumptions in active code paths while retaining development tests.
- [x] Resolve resource catalogs/licenses/helpers separately from mutable prefixes/reports/cache/locks. Use bundled compiled observation helpers; move end-user otool-based identity checks to packaged manifests.
- [x] Seed a fresh Steam environment from bundled manifest with explicit WINEPREFIX, managed HOME/temp, exact bundled runtime and receipts. Never copy current prefixes/auth/game data. Allow only that runtime root and managed writable roots through containment checks.
- [x] Add official HTTPS Steam-installer acquisition with bounded size/time, atomic download and recorded hash. Use macOS system trust or an explicitly bundled CA source; never disable TLS validation or execute a downloaded script. Run normal official installation/login UI; do not silently accept binding agreements.
- [x] Remove fresh-setup dependency on an already installed game's Steam API DLL. Preserve update verification and wrapper receipt behavior. Surface login/install requirements truthfully.
- [x] Discover official managed Windows Steam manifests in addition to existing native-library routes. Bound parsing and preserve ambiguity/escape rejection.
- [x] Implement the three service actions and snapshot setup object. Official demo installation uses Steam, then the known-game launch uses existing isolation/ownership machinery. Installed build changes must not be labeled previously verified.
- [x] Apply the known initial game profile only when creating fresh game config. Do not rewrite existing user controls/progress or apply unproven threading/async changes.
- [x] Exercise normal first launch, offline/unknown auth, missing runtime/helper, failed installer/network and repeated setup with mocks; no real account state in tests.

Commands:
```sh
python3 -B -m unittest discover -s tests/scripts -p 'test_*layout*.py'
python3 -B -m unittest discover -s tests/scripts -p 'test_*setup*.py'
python3 -B -m unittest discover -s tests/scripts -p 'test_steam*.py'
python3 -B -m unittest discover -s tests/scripts -p 'test_product_launch.py'
```

## Task3 — reproducible dependency packaging

Files: new standalone dependency manifest/lock, packaging script and focused packaging tests. Stage only under `.awiline-dev/standalone/dependencies/Contents`; do not mutate existing Wine sources/build/prefixes or user application data.

- [ ] Add meaningful tests for archive path traversal/escaping symlinks, closure validation, source/license receipts and refusal to overwrite inputs.
- [x] Record source/license/hash before fetching each required input. CPython3.13.18 publisher20261208 hash is in the design. Publisher build-system license MPL2; CPython/contained components retain their own licenses.
- [x] Pin Pillow13.0.0 cp313 arm64 wheel SHA`f11a3c1358bb3c68012a7b1f41b223c3db9f7bfde90b481df028cfe1c3363313` (MIT-CMU). Pin NumPy2.5.5 macOS14 cp313 arm64 SHA`e0cf407a83118faf0463ade48a4533982f1737c7c58aac29e08855f7d9ad2977` (BSD3 and contained-component notices). Include wheel license trees and native library closure. No global pip installation.
- [x] Stage Wine runtime-only installation from the existing verified build, then overlay the attested CoreAudio modules and verify pointer modules. Add internal compatibility links from the fixed contract.
- [x] Build existing pinned upstream FreeType2.14.3 for x86_64; do not copy the reference-runtime binary. Relocate the existing own-built crypto dylibs and include exact sources/licenses, including included dependencies.
- [x] Include the hash-verified non-prefix MoltenVK artifact and DXVK payload; never extract them from user prefixes. Include bridge/wrapper binaries with their existing source/license records.
- [x] Rewrite developer absolute install IDs/rpaths to bundle-relative ones. Audit all Mach-O load commands and symlinks. Apple system dependencies remain system dependencies; Xcode/Homebrew/old experiment paths are forbidden.
- [x] Generate a staging manifest and an inventory of remaining signing/verification requirements. Do not claim pre-sign hashes are final signatures or clean-Mac validation.
- [x] Run embedded Python imports, Wine version and controlled fresh-prefix probes only after the staged closure passes inspection; every Wine invocation has an explicit new WINEPREFIX.


## Task4 — app UI, build and integration

Files: `macos/AwilineCLI.swift`, setup/status model/views and existing model/view files only as needed; `scripts/build-macos-app.sh`; compiled helper build entries; focused Swift/build tests.

- [x] Test standalone helper/Python/code-path selection and setup status decoding before implementation.
- [x] Add a first-run supported-title card and actions through the existing service interface; show preparation/download/login/game-install states and errors without exposing implementation commands.
- [x] Standalone builds use Contents/Helpers/awiline and bundled Python. Create only selected user-state directories; use a distinct bundle identity to preserve development preferences.
- [x] Add `--standalone` build mode while preserving the existing development build. Copy the staged Contents closure, current app code/data and precompiled native observation helpers. Output `dist/standalone/Awiline.app`; do not replace the running dev app.
- [x] Sign native components inside-out after all transformations. Local-validation signing is explicitly distinct from DeveloperID/notarization. Do not disable library validation or other global macOS security mechanisms to make a test pass.
- [x] Regenerate final runtime receipts, verify signatures, immutable bundle contents and closure. Produce a relocatable archive/installer artifact and exact checksums/sizes.

## Task5 — integrated verification and handoff

- [x] Run focused tests and integration checks after assembling the full change; review requirements first, code quality second and fix material issues.
- [x] Move the app outside both source checkouts to a path containing spaces. Use a fresh owned test data root and deny access to source/developer tools during the relocated test; never hide/delete the user's original directories.
- [x] Verify bundled interpreter imports, native CLI, Wine version, x64/x86 smoke and first prefix initialization without system Python/Xcode/terminal requirements.
- [ ] Exercise GUI setup and official Steam/demo workflow. Any user authentication/terms/system permission must remain an explicit normal user step.
- [ ] Verify rendered title/input, normal exit and second Play; record whether this was a local fresh-state test or an actual separate clean Mac.
- [x] Report exact component/build versions, executed commands, expected created files, unchanged prior user files, remaining errors and warnings. Public distribution remains blocked without DeveloperID/notarization; do not mislabel a local-validation build.
