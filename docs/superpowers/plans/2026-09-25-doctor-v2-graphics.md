# Awiline Doctor v2 Graphics Implementation Plan

> Execute the user-approved research protocol inline; do not change v0/v1 or the production launch path.

**Goal:** Determine whether objective render comparison can diagnose and causally improve noncrashing Direct3D output without application identity in candidate selection.

**Architecture:** Separate native window capture, deterministic image metrics, graphics catalog/ranking and isolated runner. Reuse v1 prefix isolation/fingerprinting without modifying it. References are explicit external inputs, never selected by executable name/hash.

**Tech stack:** Python 3.9.6 stdlib plus existing Pillow 11.3.0/numpy 2.0.2; macOS ScreenCaptureKit/CoreGraphics in a small Swift helper; MinGW GCC 16.1.0; existing Wine 11.0 and locally verified D9VK/MoltenVK files. Record dependency sources/licenses in the research report before execution.

## Frozen baseline

- [x] Clean Git state verified, v0 `33a5b3d` and v1 `3a7ede0` preserved.
- [x] Dedicated branch `codex/doctor-v2-graphics` created.
- [x] Save baseline preflight and immutable runtime/bottle identity.

## Task 1 — Availability and oracle design

- [x] Inventory/hash actual WineD3D/D9VK/MoltenVK files and licenses. Probe them in isolated prefixes; file presence is not runtime availability.
- [x] Inspect Microsoft BasicHLSL11 and smaller D3D9 tutorial suitability. Prefer deterministic scene without DXUT/D3DX dependencies when only D3D9 has an alternative.
- [x] Probe capture permission and PID-specific window capture. Missing permission or capture failure is UNKNOWN/UNMEASURABLE, never bad rendering.
- [x] Freeze reference metadata, normalization and thresholds before scored candidate trials. Reference provenance must be mathematical or independently known-correct, not simply whichever backend looks best.

## Task 2 — Measurement and decision functions

Files: `scripts/awiline_doctor_graphics.py`, `scripts/doctor-capture-window.swift`, `tests/scripts/test_awiline_doctor_v2.py`.

- [x] Write and run failing tests for image normalization, deterministic metrics, thresholds, harmless variation, unsupported/missing capture, ranking/API/architecture filtering, candidate ordering/identity independence, progress and repeat variance.
- [x] Implement sRGB/opaque normalization, fixed client crop and deterministic dimensions. No aesthetic enhancement, alignment to a winning frame, or post-result threshold tuning.
- [x] Implement a color-error metric plus signed luminance-gradient comparison. Store raw component metrics as well as a score. Fixed success and variance policies live in oracle metadata.
- [x] Implement GRAPHICS_INIT versus GRAPHICS_OUTPUT; require actual rendering/window evidence for output classification, and keep capture failures separate.
- [x] Run all v0/v1/v2 tests.

## Task 3 — Isolated graphics experiment runner

Files: `scripts/awiline-doctor-v2.py`, research-only fixture/harness under `tests/windows/` and `tests/scripts/` if needed.

- [x] Freeze executable/runtime/backend/seed/reference/code/catalog hashes before launch.
- [x] Clone the same seed for baseline and each API/architecture-compatible candidate; apply one declared backend/configuration change only.
- [x] Capture a specific PID-owned window repeatedly at a fixed stable trigger. Record dimensions/crop/scale, scores, process/window/frame evidence and limits.
- [x] Baseline-good short-circuits with NO_GRAPHICS_FAILURE. Otherwise score all eligible candidates and select measurable best independent of catalog order. Never infer rendering health from exit 0 or window creation alone.
- [x] Retain all failed and successful trials. Do not modify Wine source to manufacture a failure.

## Task 4 — Evidence and adversarial validation

- [x] Attempt natural A/B rendering differences in a bounded set of small legal samples/configurations. If none are found, report the negative result; a mathematical fixture is allowed only with explicit synthetic provenance.
- [x] For a winner: two cold runs, fresh seed where feasible, rename/move, reversed catalog order, fixed reference and variance check.
- [x] Required baseline-good negative control and harmless image perturbation control.
- [x] Apply identical measurement layer to a second graphics executable without adding logic.
- [x] Independent code review; fix substantive findings with regression tests.

## Task 5 — Report and commit

Files: `docs/research/AWILINE_DOCTOR_V2_GRAPHICS.md`, compact machine-readable evidence and image references.

- [x] Report G0–G5 precisely, distinguishing natural from synthetic evidence and listing all rejections/blockers.
- [x] Include sources/licenses, hashes, configs, reference/captures, scores/thresholds, commands, environment fingerprints, known limits, comparison with v0/v1 and one research verdict.
- [x] If G4+, recommend either another class or subsystem integration; implement neither.
- [x] Verify all tests, frozen TrackMania preflight, expected files, unchanged v0/v1/production paths, clean experiment processes. Commit v2 separately.
