# Installation

## End users

The checkout-based app and the experimental standalone app are separate build modes. See [standalone packaging](standalone-build.md) for the bundled runtime path and its recorded relocation tests. No clean-second-Mac installation has been verified in this review. The checkout-based development `Awiline.app` still references this repository and external runtime/bottle data; the standalone mode bundles runtimes separately. Do not move the bundle to another Mac and assume those assets are included. No notarization claim is made.

## Developer prerequisites

Use an Apple Silicon Mac and Xcode Command Line Tools, CMake 3.20 or newer, a C++20 compiler, Swift, and Python 3. The bundle declares macOS 13 as its minimum; the current review ran on macOS 26.6.2, not every supported SDK/runtime combination. Rosetta 2 is required for the x86_64 Wine host. Install it through Apple's normal macOS flow if needed. Never disable SIP or Gatekeeper.

## Build the CLI without Wine

```sh
cmake -S . -B .awiline-dev/build/awiline-mvp -DCMAKE_BUILD_TYPE=Debug
cmake --build .awiline-dev/build/awiline-mvp -j 4
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
.awiline-dev/build/awiline-mvp/awiline --version
.awiline-dev/build/awiline-mvp/awiline doctor
```

These commands run from the repository root. Compilation and unit tests do not require a populated Wine prefix. Environment health checks can report missing runtimes on a fresh clone.

## Runtime setup is a separate step

Read [the runtime recipe and provenance](WINE_RUNTIME.md) before building Wine. `scripts/build-wine-runtime.sh` requires an existing verified `.awiline-dev/cache/wine-11.0.tar.xz`, local build tools, and MinGW/bison/pkgconf paths; it downloads nothing and refuses to overwrite output directories. Its minimal configuration disables optional subsystems including OpenGL, FreeType, CoreAudio, and Vulkan. It is not the same build as every successful graphics experiment.

There is no single public bootstrap command for all currently documented experimental runtime variants. Inspect the [runtime catalog](../doctor/catalog.json) and [runtime controller](../src/runtime/runtime_controller.cpp); provision the intended variant before claiming game readiness. Never borrow installed CrossOver, Porting Kit, or Wineskin components.

Once the selected runtime exists:

```sh
.awiline-dev/build/awiline-mvp/awiline bottle create example-game
.awiline-dev/build/awiline-mvp/awiline bottle inspect example-game
.awiline-dev/build/awiline-mvp/awiline run --bottle example-game /absolute/path/program.exe
```

Run only software you trust and own. Awiline supplies an explicit prefix; a Wine prefix does not sandbox access to host files or the network. The default `~/.wine` prefix must never be used for development.

## Native application

The current app builder requires the CLI at the `awiline-mvp` path above and a persistent signing identity already available in the keychain. Quit Awiline before rebuilding. Select your identity explicitly:

```sh
security find-identity -v -p codesigning
AWILINE_SIGNING_IDENTITY="Your existing signing identity" bash scripts/build-macos-app.sh
open dist/Awiline.app
```

The builder stages and verifies the bundle before replacement. Do not paste the example identity literally. The review typechecked the current Swift sources and observed the existing running app; it did not replace that running bundle. If macOS requests access to a game/check-out folder, grant only the access needed through normal system controls.
