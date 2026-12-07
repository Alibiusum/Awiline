# Awiline Brand and Library Implementation Plan

**Goal:** Integrate the supplied Awiline brand and native dark interface while recovering real earlier games and preserving their launch environments.
**Architecture:** SwiftUI remains the UI; a read-only Python catalog bridges existing product metadata. All launch and Steam actions reuse existing product/Steam modules. Existing prefixes and unrelated in-progress changes remain intact.
**Tech Stack:** SwiftUI/AppKit, Swift 5 mode with Swift 6.3.2, Python 3.9.6, existing C++ CLI, macOS ICNS.

- [ ] Add `launcher/library.py` and `scripts/awiline-library.py` with bounded metadata discovery and JSON output, accompanied by temporary-directory fixture tests. Support inventory and explicit managed Steam control, without changing the existing output-reader fix.
- [ ] Extend `macos/AwilineModel.swift` with multi-game persistence, legacy migration, catalog decoding and original launch routes. Add regression assertions to `tests/macos/AwilineModelTests.swift`; compile and run the failing assertions before implementing.
- [ ] Extend `macos/AwilineCLI.swift` with background catalog/control execution and async registration; preserve the bounded launch event stream and ensure each active operation is guarded.
- [ ] Extract design tokens and game view model, then implement the five SwiftUI destinations, game detail, event-driven launch sheet, adaptive cards and local artwork. Build after each coherent UI increment.
- [ ] Prepare brand assets from supplied reference, create iconset/ICNS, update `macos/Info.plist` and `scripts/build-macos-app.sh`, and verify signed resources.
- [ ] Run Swift model tests, Python catalog and Steam/product regression suites, app build/safety checks, signature verification and runtime UI checks. Record exact commands, versions, limitations and changed files in a report.

Execution: current session with a scoped backend subagent and main-agent SwiftUI work. Review catalog output and integration before completion. No commit, push or external publication requested.
