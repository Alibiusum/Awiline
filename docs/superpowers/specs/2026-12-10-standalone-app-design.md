# Awiline standalone application

## Approved product scope

User decision: include Python, Wine and required runtime libraries inside the application. Target the first standalone build at Apple Silicon and macOS 26.0 or newer. Existing Wine artifacts advertise minimum macOS 26.0; this is not a claim that every newer macOS has been tested. First verified-game workflow: Find The Needle Demo, official Steam AppID 5165210. Existing evidence covers game build 26260645 on Apple M2/16 GB, macOS 26.6.2.

The user installs Awiline, completes normal first-time Apple/Steam authentication or installation steps when required, then presses Play for an installed supported game. No user-installed Python, Xcode, command-line tools, Homebrew, terminal commands or manual Wine/DLL configuration may be required. Steam authentication/licensing is not bypassed.

## Chosen approach and alternatives

Chosen: a larger self-contained application, preserving the existing SwiftUI frontend, native CLI and Python launch/Doctor implementation. This minimizes architecture changes and permits offline runtime preparation; official Steam/game acquisition still needs a network connection.

Rejected for this milestone: a small network bootstrapper that fetches the compatibility runtime at first launch (more moving parts and first-run network failures), or rewriting all Python services in Swift/C++ (unnecessary architecture change). No AI functionality is added.

## Application resources and user data

Immutable `.app` resources contain the native CLI, a pinned relocatable arm64 CPython installation, launcher/Doctor code and data, runtime-only installed Wine x86_64 payload, required native libraries, graphics provider payload, precompiled observation helpers, precompiled Steam bridge/wrapper executables, dependency manifests and license/source notices. Python bytecode/user-site writes and imports are disabled at launch.

Writable state lives under the current user's Application Support/Awiline and Caches/Awiline locations: fresh explicit Wine prefixes, official Steam installation, game downloads, saves, logs, locks, reports and shader caches. The bundle is never a mutable prefix or working-data directory. Existing development data is not silently migrated, copied or deleted.

Introduce explicit resource/runtime and mutable-data locations through the existing path abstractions. Retain development-mode behavior for existing repository workflows. Standalone mode discovers bundle-relative resources and fails with a clear error if its manifest is invalid; it must never fall back to developer paths or system Python. Existing containment checks must distinguish the precise bundled runtime root from the precise managed writable root, not accept arbitrary paths.

## Runtime closure

Use Wine's runtime installation rules rather than copying its 3.2 GB build tree. Preserve the separately verified CoreAudio overlay and pointer-related modules. Include Wine fonts/NLS, registry templates, PE modules and Unix modules required by the selected runtime.

Relocate non-system Mach-O install names/rpaths and audit the complete dynamic-library closure. Remove absolute paths into the repository, old experiments and reference runtimes. Independently build the pinned FreeType source instead of transplanting the reference-runtime binary. Recover corresponding source archives and notices for the existing crypto components before preparing distribution.

Known component versions: Wine 11.0; GnuTLS 3.8.13; nettle 3.10.2; GMP 6.3.0; FreeType 2.14.3; MoltenVK 1.4.2; DXVK 1.10.3-20230507-async. Use the already hash-verified non-prefix MoltenVK artifact. No proprietary CrossOver source or components from installed CrossOver, Porting Kit or Wineskin may be used.

Embedded Python candidate is CPython 3.13.18, python-build-standalone release 20261208, aarch64-apple-darwin install-only stripped archive, SHA-256 `84822e190b61355cb221ae0f376a29e386f0017e908876914c6bc0a15886b45a`. Preserve CPython and bundled third-party licenses. Existing graphics diagnostics additionally require pinned arm64 Pillow/NumPy wheels, with source URLs, exact versions, hashes and notices recorded before packaging. Do not install any dependency globally.

Replace end-user `swift` compilation with precompiled bundle helpers. Move `otool` dependency-closure checks into packaging and use final bundle manifests for runtime identity; end-user runtime checks must not require developer tools. Do not remove build-time compiler use from developer build scripts.

## First-run and game launch

1. Check architecture, OS, bundled manifest, disk capacity and Rosetta availability. Explain unsupported conditions without disabling macOS protections. If Rosetta is absent, guide the standard Apple installation interaction without terminal instructions or automatically accepting its license.
2. Create a new Awiline-owned explicit prefix and initialize it using bundled Wine. Keep its host mappings consistent with the existing isolated-prefix policy. Never use `~/.wine`.
3. Fetch the official Windows Steam installer over HTTPS into managed data, then run the official installer UI and client. Preserve official update/verification and existing narrowly receipted webhelper handling. Steam login and any binding terms remain user actions.
4. A supported-game card initiates official demo installation, displays installation/preparation progress, and detects the official installed manifest. Resolve the managed Windows Steam library as well as existing supported native-library routes without trusting SDK DLL presence alone.
5. Register the verified title through the existing launch architecture. For the scoped known game build, apply the tested initial graphics/camera profile only to fresh game configuration, preserving subsequent user settings. Retain original Godot threading/default synchronous MoltenVK submission; previous experiments did not prove improvement.
6. Play starts the game, reports initialization and errors truthfully, and preserves saves across exit and restart. Merely surviving a process timeout must not become a verified gameplay-success label. Changed game builds retain explicit verification scope.

Steam account state, authentication tokens, prefixes, game files and saves from the developer machine must never enter the distributed bundle. Do not redistribute Steam/game payloads or silently acquire user account data.

## Build, signing and output

Create the standalone artifact separately from the existing running development application. Generate the distributable from a packaging allowlist and pinned input manifest; include sources/license notices needed for distributed components. Record final sizes and checksums after staging.

Perform install-name transformations before signing; sign native code inside-out and regenerate runtime receipts after final transformations. Verify nested signatures and bundle integrity. Do not use security-disable commands or `sudo`.

No Developer ID Application certificate is currently available on this Mac. Local signed/ad-hoc runtime validation may proceed, but a public Gatekeeper-ready/notarized release must be reported as blocked until the appropriate signing identity and notarization access are supplied. Do not call a local test build a notarized release.

## Acceptance and verification

- Existing path/CLI/library/Steam/Doctor tests remain valid in development mode. Add focused tests for standalone path resolution, rejection of escapes/developer fallback, setup states, managed-library discovery and packaged resource selection.
- Build in the isolated checkout and preserve the pre-existing PCK fix and unrelated user files.
- Verify a moved bundle under a path with spaces, fresh managed state and no access to repository/developer directories. Verify that system Python, Swift compilation, Xcode/SDK tools, Homebrew and old runtime locations are not used.
- Inspect all bundled Mach-O load commands, symlinks and recorded license/source manifests. Compare bundle hashes before/after first run and enumerate expected writable files.
- Initialize a fresh explicit prefix and exercise bundled Python imports, native CLI, Wine x64/x86 smoke programs, graphics/audio prerequisites and official Steam bootstrap. Do not copy existing credentials or game data to simulate a first install.
- Test the GUI first-run flow, official Steam login/demo acquisition, rendered game/input, normal exit and second Play using the produced bundle. Record actual versions, commands, output, remaining warnings and failures.
- A relocated-bundle/fresh-state test on this development Mac is not a physical clean-Mac verification. Report those separately. A real clean Mac remains a required release check; unavailable signing or test hardware does not justify a false completion claim.

## Review

The design retains existing process ownership, per-game graphics composition and conservative verification gates. It changes deployment paths and packaging, not Wine source behavior. It has no unresolved product alternatives or proposed transfers of existing user data. Distribution signing and physical clean-Mac verification are explicit external prerequisites, not hidden success assumptions.
