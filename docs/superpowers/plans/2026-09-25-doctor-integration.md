# Bounded Doctor subsystem integration plan

**Goal:** Expose `awiline doctor <exe>` with a common evidence/outcome contract,
reuse the preserved v0–v2 implementations, repeat their runtime regressions,
and prepare (without running) a frozen held-out benchmark harness.

**Architecture:** A small `doctor/` Python package owns dataclasses, manifest
validation, orchestration, outcomes and benchmark locking. Adapters import
the preserved research implementations. A thin C++ CLI bridge uses the existing
process runner to launch Python without a shell. Bare `awiline doctor` and
the existing `run` implementation retain their behavior.

**Tech stack:** Existing C++20/PosixProcessRunner; Python 3.9 stdlib, existing
v2 Pillow/numpy and native capture only when a graphics oracle is supplied.
No new runtime dependencies. Work on the current branch as explicitly requested.

The user has approved immediate implementation of this scope. Implement inline,
with a bounded CLI subtask using subagent-driven-development and independent
spec/code review before completion; no further design permission gate.

## Contract

`awiline doctor <exe> [--source-prefix PATH | --bottle ID] [--catalog PATH]
[--baseline ID] [--oracle PATH] [--output PATH] [--timeout SECONDS] [-- args...]`

- Infer an enclosing Wine prefix or managed bottle where possible. Otherwise
  initialize a temporary seed and stage the standalone EXE; companion folders
  require explicit `--app-root`. Every baseline and retry runs in its own clone.
- Catalog is explicit and local, with runtime, provider and graphics manifests.
  Default configuration contains public existing runtime entries, no app recipes.
- `RunRecord`, `FailureEvidence`, `EnvironmentFingerprint`, `Candidate`,
  `ExperimentResult`, `Outcome` serialize to versioned JSON.
- Outcomes: SAME_FAILURE, DIFFERENT_FAILURE, REGRESSED, PROGRESSED,
  VERIFIED_SUCCESS, UNKNOWN. Exit 0 alone is UNKNOWN. Verification requires
  a declared byte-output or deterministic graphics oracle plus process health.
- Unknown failures never produce speculative candidates. Missing capture/oracle
  never counts as a graphics failure. No automatic changes to an original bottle.
- Frozen benchmark seals code, manifests/payloads/runtime trees, policy/thresholds
  and interpreter/dependency identities. Dataset/expectations are registered
  before any run. Any drift aborts; per-program outcomes and failures are retained.
  Prepare and test integrity with controlled unit fixtures; do not run held-out programs.

## Tasks

- [x] Add common-model/outcome tests first (unknown, regression, oracle gating,
  graphics progress, identical failures, JSON round trip), then dataclasses/comparator.
- [x] Add manifest/adapter tests for capability-only selection, declared runtime
  identity, unsupported architecture, source isolation and unknown no-retry.
  Reuse v0 symbolization/ranking, v1 PE/provider/isolation and v2 metrics/capture.
- [x] Add isolated experiment orchestration, input staging, persistent source/run
  fingerprints and error/cancellation reports. No direct launch in user prefix.
- [x] Add C++ argument/exit propagation tests with fake process runner; implement
  bridge and preserve old health-check/run tests and paths.
- [x] Add JSON-only oracle support for exact stdout and v2 graphics references;
  no arbitrary oracle scripts or executable-name-derived expectations.
- [x] Add benchmark freeze/verify/register/run commands and drift/refusal tests.
  Freeze a candidate configuration after regressions; do not execute held-out suite.
- [x] Run all Python tests and CTest. Repeat actual baseline/retry for TrackMania
  TEXT_FONT, GNU sed dependencies and D3D9 output via the integrated CLI, plus
  preserved research regression entry points and TrackMania preflight.
- [x] Independent review, fix substantive findings, repeat affected checks only.
- [x] Write integration guide/report, exact commands/versions/limits, artifact
  hashes and freeze checklist. Verify only intended changes, commit on current branch.

Verification commands: `python3 -B -m unittest discover -s tests/scripts -p
'test_*doctor*.py' -v`, `cmake --build .awiline-dev/build/awiline-mvp`,
`ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure`, and
explicit-prefix `scripts/trackmania-preflight.sh`. Runtime regression commands
are recorded as argument arrays in the integration evidence. The final lock and
registration smoke are generated after the integration commit; no held-out suite runs.
