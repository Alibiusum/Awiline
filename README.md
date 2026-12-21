<p align="center"><img src="macos/Resources/AwilineIcon.png" width="96" alt="Awiline logo"></p>

# Awiline

**Windows game environments for Apple Silicon, with a native launcher and evidence-driven diagnostics.**

![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Apple%20Silicon-333333)
![Status](https://img.shields.io/badge/status-experimental-orange)
![Stack](https://img.shields.io/badge/stack-Swift%20%7C%20C%2B%2B20%20%7C%20Python-555555)

Awiline is an experimental compatibility platform that manages Wine environments, launches Windows executables, and investigates compatibility failures. The project combines a SwiftUI application, a C++ CLI, and Python diagnostic and repair pipelines. It includes a checkout-based development app and an experimental standalone packaging path. Public distribution is not yet certified.

**Evidence so far:** recorded x86 and x64 PE execution, synthetic D3D9 rendering, a playable TrackMania race, and visually confirmed One-armed cook graphics repair. These are scoped results on specific local runtimes, not a general compatibility guarantee. See [compatibility](docs/compatibility.md) and [validation](docs/testing.md).

![The running Awiline application](docs/assets/screenshots/home.jpg)

*Actual development application, captured on macOS. The interface currently contains Russian text; library artwork and “installed” labels do not certify compatibility.*

[Installation](docs/installation.md) · [Architecture](docs/architecture.md) · [Compatibility](docs/compatibility.md) · [Development](docs/development.md) · [Roadmap](docs/roadmap.md)

## Overview and motivation

Running a Windows game on macOS often involves more than starting an executable: runtime selection, missing dependencies, graphics translation, and persistent configuration can each determine the outcome. Awiline makes those decisions explicit and keeps diagnostic evidence alongside the environment that produced it.

## Key features

- **Native library and environment views:** SwiftUI game discovery, saved entries, launch status, and game details. [UI source](macos/ContentView.swift)
- **Managed Wine bottles:** explicit per-bottle prefixes, runtime identities, bootstrap states, and controlled process execution. [Bottle manager](src/bottle/bottle_manager.cpp)
- **Bounded diagnostics:** Doctor records baseline and retry evidence, checks candidate manifests, and retains uncertainty when no oracle establishes success. [Doctor guide](docs/DOCTOR.md)
- **Persistent repairs:** disposable retries, integrity checks, user confirmation for graphics output, and promotion into a persistent game environment. [Product orchestration](launcher/product.py)
- **Experimental Steam sessions:** official client environment management and game registration. Authentication and per-game readiness still require validation. [Steam architecture](docs/architecture/OFFICIAL_STEAM.md)

## How it works

Wine implements the Windows API; Rosetta 2 translates the x86_64 macOS runtime on Apple Silicon. Awiline orchestrates those technologies. Graphics depend on the selected runtime: the documented TrackMania path uses WineD3D/OpenGL; eligible graphics repairs use DXVK and MoltenVK.

```mermaid
flowchart TD
    UI[SwiftUI application] --> CLI[C++ CLI]
    CLI --> Launch[Python launch orchestration]
    CLI --> Doctor[Python Doctor]
    CLI --> Bottles[Bottle and runtime manager]
    Launch --> Doctor
    Launch --> Bottles
    Doctor --> Retry[Disposable diagnostic prefixes]
    Bottles --> Wine[Wine 11.0 via Rosetta 2]
    Retry --> Wine
    Wine --> PE[Windows x86 or x64 executable]
    PE --> Graphics[WineD3D OpenGL or DXVK MoltenVK]
```

[Architecture and engineering decisions](docs/architecture.md) explains process boundaries, reports, recovery, signing, and third-party responsibilities.

## Game compatibility

| Game | Recorded status | Qualification |
| --- | --- | --- |
| TrackMania Nations Forever | Playable | Official 2.11.26; race and keyboard input confirmed; audio unavailable on that runtime |
| One-armed cook | Playable | User-confirmed 3D gameplay in a repaired scratch bottle; no broad session certification |
| Duck Game | Untested on current configuration | Earlier runtime failure; later indirect playable-session reference lacks a complete reproduction record |
| PEAK | Not working in the documented integration test | Steam readiness unresolved in the recorded test; current behavior needs retesting |

The [full table](docs/compatibility.md) gives architectures, graphics APIs, fixes, dates, evidence, and status definitions. Games were not replayed during this repository presentation review.

## Installation and quick start

For contributors on macOS with Command Line Tools, CMake 3.20+, and Python 3:

```sh
git clone https://github.com/Alibiusum/Awiline.git
cd Awiline
cmake -S . -B .awiline-dev/build/awiline-mvp -DCMAKE_BUILD_TYPE=Debug
cmake --build .awiline-dev/build/awiline-mvp -j 4
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
.awiline-dev/build/awiline-mvp/awiline --version
.awiline-dev/build/awiline-mvp/awiline doctor
```

These commands build and check the CLI; they do not install Wine or game assets. The environment doctor may report missing local runtime files on a fresh clone. [Installation](docs/installation.md) covers runtime prerequisites, Rosetta, signing, and the native application.

## Technical stack

| Layer | Technology and ownership |
| --- | --- |
| Application | Original SwiftUI/AppKit interface and Foundation models |
| CLI and runtime control | Original C++20 code, CMake, CTest |
| Diagnostics and launch policy | Original Python modules, JSON manifests and regression fixtures |
| Windows APIs | Wine 11.0, upstream third-party implementation with tracked public patches |
| CPU translation | Apple Rosetta 2 |
| Graphics | WineD3D/OpenGL; experimental DXVK-macOS and MoltenVK provider |

## Testing and validation

[C++ tests](tests/unit/test_main.cpp), [Python regression tests](tests/scripts), and [Swift model checks](tests/macos/AwilineModelTests.swift) exercise process control, environment isolation, launch decisions, diagnostics, and library behavior. Synthetic graphics fixtures measure a bounded rendering task and cannot establish game compatibility. [Testing](docs/testing.md) records reproducible commands, exact review results, and environment details.

## Known limitations

- The development app depends on its checkout. The standalone builder bundles runtimes and uses Application Support for state; clean-machine distribution remains unverified.
- Compatibility is specific to the game, runtime, prefix, host, and dependencies. Audio and graphics capabilities differ between builds.
- A running process, exit code zero, or a successful dependency installation does not prove gameplay.
- Wine prefixes separate configuration; they are not a security sandbox for untrusted software.
- No verified general performance uplift, broad game catalog, notarized distribution, or complete English UI is claimed.

## Roadmap

Current priorities are reproducible runtime packaging, repeated game validation, diagnostics coverage, and distribution readiness. See the [completed, active, planned, and research work](docs/roadmap.md).

## Contributing

Start with [CONTRIBUTING.md](CONTRIBUTING.md), [development setup](docs/development.md), and the [security policy](SECURITY.md). Contributions should preserve diagnostic evidence and keep claims narrower than their tests.

## Acknowledgments and licensing

Awiline builds on Wine, Apple Rosetta 2, DXVK-macOS, MoltenVK, FreeType, Wine Mono, and the Swift/Python/C++ ecosystems. Existing [runtime provenance](runtime/patches/README.md), [Wine patch attribution](docs/WINE_RUNTIME.md), and [provider licenses](doctor/licenses) remain authoritative for their components.

No repository-wide license is currently declared. Public source availability does not grant a general reuse license. Third-party components retain their own licenses; this documentation does not relicense any code or asset.

## Standalone alpha work

The integrated standalone branch adds bundled Python/Wine runtime layout, first-run setup, official Steam installation, and relocation checks. Historical local testing includes repeated Find The Needle Demo launches and Steam shutdown fixes. See [standalone build instructions](docs/standalone-build.md) and the [public alpha readiness assessment](docs/alpha-readiness.md). No release has been published by this review.
