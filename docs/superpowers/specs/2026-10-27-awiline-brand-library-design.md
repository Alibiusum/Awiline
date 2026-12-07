# Awiline brand and library design

Approved in chat on 2026-10-27: retain SwiftUI and the current launch coordinator; update Home, Games, Steam, Environments and Settings using the supplied references; recover actual previously launched games.

## Existing structure
- `macos/ContentView.swift`: single-game view and main-actor view model.
- `macos/AwilineModel.swift`: selected-game preferences, launch arguments and product events.
- `macos/AwilineCLI.swift`: background launch runner and bounded event/output capture.
- `launcher/product.py`, `launcher/steam_environment.py`: product launches, persistent bottles, shared Windows Steam, diagnostics and graphics receipts.
- `scripts/build-macos-app.sh`, `macos/Info.plist`: Swift compilation and signed app bundle. No app icon currently configured.

## Approved behavior
Use a dark navy SwiftUI shell with five sidebar destinations, restrained blue/purple accents, adaptive game cards, game detail and event-driven launch sheet. Use actual local Steam artwork or neutral placeholders. Never infer compatibility from installation alone. Display missing source files honestly.

Recover entries from selected-game preferences, bottle product registrations, shared Steam launch-view markers and local manifests. Merge duplicate paths, retain the original bottle route, prefer existing repaired/external routes and retain missing entries. Recover Fart Together Demo, PEAK, Duck Game, One-armed cook and TrackMania Nations Forever only where local evidence exists. Keep launch history and status per game. Do not modify existing prefixes during discovery.

Use the large primary icon from the supplied brand board as the macOS icon and sidebar brand. Build a 1024-pixel source, standard iconset and ICNS, bind CFBundleIconFile and copy resources before signing. Source resolution of the supplied icon is limited; report this honestly.

Keep process work off the main actor, preserve bounded output parsing and the existing asynchronous health writer. Native Steam remains separate from managed Windows Steam. Expose actual Steam start/stop, environment inventory, diagnostic folders and appearance preferences. Do not invent unsupported graphics settings or environment operations.

## Validation
Regression tests for migration, recovery, deduplication, launch routing and Steam control; existing Swift model tests and Python launcher tests; build with the existing persistent signing identity; strict bundle signature and icon validation; runtime UI capture and one bounded existing-game launch if practical. Preserve all pre-existing source changes.
