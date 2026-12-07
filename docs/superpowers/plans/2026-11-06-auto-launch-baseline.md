# One-baseline Auto-Launch implementation plan

Approved scope and acceptance criteria:
`docs/research/AWILINE_AUTO_LAUNCH_AUDIT_2026-11-06.md`.
The user selected one baseline without automatic fixes on 2026-11-06.

**Goal:** A newly selected, unregistered self-contained EXE gets one bounded
Doctor run and an honest result, preserving inputs and previous reports.

**Architecture:** Add an opt-in `baseline_only` argument to the existing Doctor
and CLI. Route only unregistered product launches through a small baseline
adapter. Keep existing registered/Steam paths and ordinary Doctor defaults.
No new dependency or production profile/trust schema.

**Stack:** Existing Python, C++ bridge, SwiftUI model and views.

- [x] Add failing tests in `tests/scripts/test_baseline_launch.py` for bounded
  input validation, one Doctor call, no persistent registration/promotion,
  UNKNOWN, terminal failure, cancellation, failure and immutable output paths.
- [x] Add failing Doctor tests for `baseline_only=True`: no candidate selection,
  no provider loading, one execution, explicit mode in evidence. Add Swift
  assertions that `launch_unverified` survives event and exit-status mapping.
- [x] Implement `doctor/engine.py` and `doctor/cli.py` mode; preserve default
  behavior. In baseline-only mode filter runtime probes to the selected runtime
  and skip provider/backend loading and candidate discovery.
- [x] Implement `launcher/baseline.py` and narrow `launcher/product.py:main`
  dispatch for a new unregistered selection. Validate a dedicated local folder
  with entry/byte/time budgets and no links/special files before Wine execution.
- [x] Update `AwilineModel.swift`, `LibraryViewModel.swift`, `AwilineTheme.swift`
  and `GameDetailView.swift`: retain uncertainty in the completion callback,
  history and detail text; give one next step and a report location.
- [x] Run `python3 -m unittest discover -s tests/scripts -p 'test_*.py'`, CMake
  build/CTest and Swift model/application compilation. Preserve baseline failure
  evidence even if subsequent runs pass.
- [x] Execute source-built harmless fixtures through the actual CLI: UNKNOWN,
  exact stdout oracle PASS via Doctor, timeout, cancellation and repeat. Check
  expected files, owned-process cleanup, unchanged inputs, prior evidence and
  original user diff. Record commands, hashes, warnings and remaining limits.

Review: mode defaults preserve existing callers; only unregistered selection is
changed. No new compatibility proof is inferred from registration, static hints
or process lifetime. GUI interaction and a shipping bundle need separate runtime
verification and cannot be claimed from compilation/model tests.

Execution result: all listed implementation/check commands executed. Runtime fixture cases passed; full Python suite remains 322/323 with the same pre-existing Steam failure. The complete product and live GUI path are not verified. See the audit for evidence and remaining blockers.
