# Benchmark control-window preflight

2026-09-28. Doctor core is unchanged from `f25c8ac`.

## Scope

A benchmark-only gate checks capture infrastructure before each registered visual case. `graphics` and `window_image` oracles imply a visual case; other cases can explicitly preregister `"visual": true`. Visual registration requires a frozen preflight tool. No held-out application is inspected or launched by preflight or freeze.

The existing `scripts/doctor-capture-window.swift` and its binary are unchanged. A small native `scripts/benchmark-control-window.swift` helper reports Screen Recording permission and ScreenCaptureKit availability, then displays a borderless 320×240-point sRGB red/green/blue/white control on the active Space. Its PID and geometry are recorded. It exits automatically within 20 seconds and is terminated/reaped by the harness after capture.

`doctor/benchmark_capture.py` verifies the capture helper's exact PID, visible-Space status, point and pixel geometry, alpha, nonblack pixels and expected quadrant colors. Central patches must match at least 95%, within 24 RGB levels; geometry tolerance is two points/pixels. These infrastructure thresholds are code, included in the freeze; Doctor thresholds and budgets are untouched.

## Failure and accounting

- Preflight FAIL stops the suite with `INFRASTRUCTURE_FAILURE` before `run_program`. The target result directory is not created, `sample_launch_attempts` remains zero, and the compact preflight result is retained under `preflight-<case>/result.json`.
- Preserve a failed preflight output. An infrastructure retry uses a new output directory; existing evidence cannot be overwritten. A zero-attempt failure does not consume a held-out sample.
- After dispatch, the sample is conservatively considered used. Any unavailable target capture adds `CAPTURE_INFRASTRUCTURE_LIMITATION` to the benchmark summary. Doctor diagnosis, outcome and raw report are not rewritten; a capture limitation is not a root-cause diagnosis and does not refund the sample.
- The control proves infrastructure at that moment. It cannot guarantee that a future application creates a capturable window or remains on the same Space.

## Validation

Full Python suite: **118 tests PASS**, including the unchanged 113 Doctor tests. CTest: **1/1 PASS**. New negative tests cover permission/framework unavailable, missing control, missing/empty image, black/transparent image, unexpected content, wrong PID, hidden Space and geometry mismatch. Harness tests prove no target dispatch on failed preflight and used-sample accounting without diagnosis mutation after target capture failure.

Real native-only positive control: **PASS**, PID 12759, one visible 320×240-point window, scale 2, captured PNG 640×480. Opaque, nonblack and expected-content fractions were all **1.0**. Screen Recording and ScreenCaptureKit checks were true. Control cleanup exit `-15` is the expected harness termination. No Wine or held-out executable was launched.

Validation evidence: `.awiline-dev/benchmark-preflight/positive-1/`, `python-tests.txt`, `ctest.txt`. Source byte comparisons against `f25c8ac` confirm unchanged diagnosis, capability inference, candidate selection, providers/catalog, runtime execution and ordinary C++/GUI paths. Existing Wine loader hashes also match the prior final regression registrations. Expensive v0/v1/v2 runs were not repeated for this harness-only change.

## Build and freeze

```sh
swiftc scripts/benchmark-control-window.swift \
  -o .awiline-dev/benchmark-preflight/bin/benchmark-control \
  -framework AppKit -framework ScreenCaptureKit
python3 -B -m unittest discover -s tests/scripts -p 'test_*.py'
ctest --test-dir .awiline-dev/application-evidence/build --output-on-failure
```

After committing the harness, create the BENCH-003 environment lock using the existing freeze command with `--preflight-tool .awiline-dev/benchmark-preflight/bin/benchmark-control`. The lock includes HEAD, Doctor/harness source hashes, native helper source and binary, existing capture tool, complete runtime/provider/catalog inventories and host/interpreter metadata. `held_out_launches` is zero at freeze. No suite or application selection is created by this command. The lock seal is retained separately and verified against the complete inventory before handoff.

Screen Recording permission and visible Space are dynamic, so every visual case repeats preflight even after a successful environment freeze. No security setting is disabled or changed.
