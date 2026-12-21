# Architecture

Awiline's original engineering is the interface, orchestration, bottle lifecycle, diagnostic contract, and repair policy. Wine implements Windows APIs; Rosetta translates the macOS x86_64 runtime; graphics libraries provide rendering translation. Awiline does not implement its own Windows kernel or CPU translator.

```mermaid
flowchart TD
    View[SwiftUI ContentView and GameDetailView] --> Model[LibraryViewModel and AwilineCLI]
    Model --> CLI[C++ CLI and ProcessRunner]
    CLI --> BM[BottleManager and RuntimeCatalog]
    CLI --> Product[awiline-launch.py and launcher.product]
    CLI --> Diag[awiline-doctor.py and doctor.engine]
    Product --> Library[Library registration and receipts]
    Product --> Diag
    Product --> Steam[Official Steam environment manager]
    Diag --> Evidence[JSON reports and environment inventories]
    Diag --> Providers[Managed and graphics providers]
    Providers --> Cache[Validated dependency cache]
    Diag --> Copies[Disposable prefix copies]
    Copies --> Confirm[Validation and visual confirmation]
    Confirm --> Promote[Persistent bottle promotion]
    BM --> Prefix[Explicit bottle WINEPREFIX]
    Promote --> Prefix
    Steam --> Prefix
    Prefix --> Runtime[Selected Wine 11.0 runtime]
    Runtime --> Rosetta[Apple Rosetta 2]
    Runtime --> Game[Windows PE x86 or x64]
    Game --> GL[WineD3D to OpenGL]
    Game --> VK[DXVK to MoltenVK to Metal]
```

The graph shows control and rendering relationships, not independent services. Baseline launches, registered game launches, Steam launches, and explicit diagnostic requests follow different routes.

## Application to process boundary

[AwilineCLI.swift](../macos/AwilineCLI.swift) invokes the CLI and consumes launch events; [AwilineModel.swift](../macos/AwilineModel.swift) models saved library state. The C++ [CLI](../src/cli/cli.cpp) handles commands, structured errors, and script forwarding through the [process runner](../src/process/process_runner.cpp). Literal arguments and bounded cleanup matter because a Windows launcher can leave descendants alive after its parent exits.

The [bottle manager](../src/bottle/bottle_manager.cpp) and [runtime controller](../src/runtime/runtime_controller.cpp) manage bootstrap and readiness. [Paths](../src/core/paths.cpp) deliberately use the checkout's `.awiline-dev` tree. Each Wine environment has an explicit prefix; never use `~/.wine` for development.

## Diagnosis and recovery

[Doctor's engine](../doctor/engine.py) coordinates common [records and outcomes](../doctor/models.py), validated [manifests](../doctor/manifests.py), and [isolated copies](../doctor/isolation.py). A baseline with no correctness oracle remains `UNKNOWN` even if a process runs. Registered graphics experiments require controlled visual evidence; generic game graphics repairs may require explicit user attribution and visual confirmation.

[Product orchestration](../launcher/product.py) owns persistent repair policy and [promotion](../launcher/promotion.py). A successful bounded retry is not automatically a playable game. Source integrity, payload receipts, and cleanup checks protect the original environment before replacement. See [Doctor](DOCTOR.md) for phase budgets, retained reports, and route-specific exit semantics.

The [built-in catalog](../launcher/builtin-profiles.json) contains one exact stdout fixture profile. [Profile resolution](../launcher/profiles.py) checks its applicability against input, runtime, and host identities. It is not a catalog of supported games.

## Graphics, dependencies, and difficult failures

The recorded TrackMania fix enabled FreeType in a separate runtime after investigation of text initialization. It did not require a patch to Wine's GDI implementation. [Evidence](compatibility/TRACKMANIA_NATIONS_FOREVER.md)

For user-reported broken graphics, [provider acquisition](../doctor/graphics_dependencies.py) verifies pinned downloads and publishes a reusable cache. [Provider application](../doctor/graphics_provider.py) operates in a disposable retry; approved promotion retains bottle-local dependencies and provenance. This addresses both reproducibility and subsequent offline launches. [Graphics repair evidence](research/doctor-user-attributed-graphics-repair.md)

Two patch files are tracked: public Rosetta thunk integration under [patches/wine](../patches/wine/11.0/20760-wow64cpu-rosetta2-thunks.patch), and a [pointer API compatibility patch](../runtime/patches/wine-11-enable-mouse-in-pointer.patch). A separate manual CI workflow applies an experimental MoltenVK shader workaround. These have distinct provenance and are not three original Wine patches.

## Signing and distribution boundary

[The app builder](../scripts/build-macos-app.sh) requires an explicitly selected persistent signing identity, stages a replacement, verifies signatures, and refuses to replace a running application. It embeds a repository path and copies the CLI/catalog into Resources. Signing verifies bundle integrity; it does not establish notarization or independence from the checkout. [Official Steam architecture](architecture/OFFICIAL_STEAM.md) documents its separate session lifecycle.

## Performance scope

Caching verified dependency payloads avoids repeated downloads. This is an implemented operational optimization, not measured game performance. No general FPS, latency, or native-speed claim is supported by the current review.

## Standalone layout

The integrated standalone implementation adds `launcher/layout.py`, `launcher/setup.py`, relocatable C++ paths, embedded runtime assembly, and Swift first-run setup. Mutable state lives under Application Support. The checkout-path discussion above applies to development mode. See [standalone build details](standalone-build.md).
