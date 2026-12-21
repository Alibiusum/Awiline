# Standalone build and validation

The standalone target keeps the existing SwiftUI → native helper/Python → Wine
architecture. It requires Apple Silicon and macOS 26 or later. Users do not need
Python, Xcode, Homebrew, or a terminal. Rosetta remains an Apple system component;
when absent, Awiline opens an x86-only helper so macOS can offer its normal
installation dialog.

## Developer build

Build prerequisites are the macOS command-line developer tools, CMake, a developer
Python, and a prepared, receipted dependency tree. These are build-machine
requirements, not user-machine requirements.

```sh
bash scripts/build-macos-app.sh --standalone --local-validation
```

The dependency tree defaults to
`.awiline-dev/standalone/dependencies/Contents`; use
`AWILINE_STANDALONE_DEPENDENCIES` to select another prepared tree. The assembler
refuses an existing output app. Preserve a previous artifact elsewhere before
rebuilding. The ordinary development-app build remains separate.

Inputs and licenses are recorded in `runtime/standalone-inputs.json`, the graphics
provider receipt, and the prepared tree's source/license records. Wine is built
from public Wine sources and the recorded patches. FreeType is built from its
pinned source; the runtime is not extracted from a commercial compatibility
product. Python and its wheels are acquired by pinned hashes and extracted into
the tree without a global pip installation. The assembler currently consumes
this prepared tree; fully automated acquisition and source builds are not yet a
single-command pipeline.

The assembler copies application code using an allowlist, rejects escaping
symlinks and native dependencies, removes obsolete build RPATHs from staged
copies, signs nested native code, writes final runtime receipts, then signs the
outer app. It never copies a Steam installation, account, game, or save from a
development prefix.

The physical runtime directories are `Python.framework` and `Wine.framework`.
Relative compatibility links retain `Frameworks/Python` and `Frameworks/Wine`.
Each framework has a separate Awiline-owned metadata entry point, avoiding the
case-insensitive `Wine`/`wine` filename collision. Runtime executables keep their
normal `bin` locations. Framework resources are sealed by the nested signature.

Outputs are `dist/standalone/Awiline.app` and external inventory/build reports.
`--local-validation` uses ad-hoc signing. It does not produce a notarized public
release. A distribution build needs a Developer ID identity, hardened-runtime
compatibility validation, notarization and stapling. Do not disable Gatekeeper
or other macOS protections to distribute this artifact.

## Data and first run

Mutable state belongs in `~/Library/Application Support/Awiline`. Tests may set
`AWILINE_DATA_ROOT` to a separate owned absolute directory outside the app.
Never use `~/.wine`. Internal `--repository-root` service arguments denote this
data directory in standalone mode.

First run verifies the bundle, checks Rosetta, and requires at least 2 GiB of
available working space for Wine/Steam preparation. Steam separately checks the
game's storage requirement. Steam is downloaded over HTTPS from Valve and opens
its normal installer/login UI; the user completes login and agreements there.
The demo is installed through Steam. No Steam credentials enter Awiline metadata.

Initial game defaults apply only to missing configuration for previously tested
build `26260645` of Find The Needle Demo (AppID `5165210`): 960×540, 60 FPS cap,
minimum quality and shadows, camera smoothing 0.05. Existing user configuration
is preserved. Another build is shown as installed without claiming prior testing.

## Acceptance evidence

Unit tests alone do not establish runtime compatibility. Record separately:

- relocated bundle with source/developer-tool reads denied;
- embedded Python imports and helper manifest validation;
- a fresh explicit Wine prefix, x64 and x86 PE execution;
- the visible GUI, official Steam setup and demo installation;
- rendered game, input, normal exit and second launch;
- a separate clean Mac and public signing/notarization.

Final evidence and remaining failures belong in a dated verification report.
