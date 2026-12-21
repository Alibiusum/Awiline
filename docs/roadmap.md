# Roadmap

This is a technical direction, without release dates or compatibility promises.

## Completed implementation

- C++ bottle lifecycle, runtime selection, controlled Wine execution, and process regression tests.
- SwiftUI library, game details, and environment views.
- Doctor baseline/retry contracts, isolated candidates, retained evidence, managed and graphics providers.
- Persistent repair/promotion flow and dependency-cache validation.
- One exact built-in stdout fixture profile and a signed development app builder.
- Recorded PE/D3D9 smoke results, TrackMania gameplay, and user-confirmed One-armed cook repair. See [scope](compatibility.md).

## In progress

Existing experimental areas requiring further verification:

- Official Steam session orchestration and reliable game/client lifecycle behavior.
- Graphics provider behavior across actual games and different runtime variants.
- Baseline-only launch UX and conservative compatibility reporting.

“In progress” describes incomplete implemented areas, not a release commitment.

## Planned

- Publish a reproducible runtime acquisition/build path with complete source and license receipts.
- Make distribution independent of the development checkout; validate signing/notarization and clean-machine installation.
- Reproduce Duck Game's current configuration and reconcile historical results.
- Revalidate complete gameplay, input, audio, shutdown, and repeat launches for documented titles.
- Expand compatibility profiles only with scoped correctness evidence.
- English UI/localization, actionable diagnostics, and easier sanitized report export.
- Add CI coverage incrementally as environment-independent regression suites stabilize.

## Long-term research and development

- Profile launch latency, diagnostic overhead, frame pacing, and runtime resource use under a documented methodology.
- Evaluate additional graphics APIs and runtime configurations with fixed-scene regression evidence.
- Broaden hardware/macOS coverage and investigate remaining translation failures.

ARM64EC/FEX documents in the research archive describe investigations, not a shipping execution backend. No FPS targets, universal game support, or research outcome is promised.
