# Validated Wine Mono candidate implementation plan

**Goal:** Supply a generic, isolated CLR bootstrap candidate after controlled causal evidence.

**Architecture:** One managed-provider module validates a pinned local MSI manifest against runtime identity, x86 IL-only metadata, direct required CLR evidence and effective state. The existing candidate gate and retry clone remain authoritative. Only that retry enables builtin mscoree; ordinary execution defaults remain unchanged. No application identity enters eligibility.

**Tech Stack:** Existing Python Doctor, Wine msiexec, unittest, CTest.

- [x] Reproduce current Doctor baseline; run same-runtime no-Mono/Mono causal pair with identical builtin CLR override.
- [x] Write and observe failing managed gate test.
- [ ] Add pinned manifest, conservative validation, clone-only install and per-retry builtin CLR override.
- [ ] Test renaming invariance, wrong architecture/runtime, UNKNOWN/SUSPECTED, corrupt/missing payload, existing/conflicting CLR, install failure, isolation and no false success.
- [ ] Run full Python tests, CTest and real v0/v1/v2 regressions in new temporary output directories.
- [ ] Run integrated Doctor on real post-hoc input; preserve reports and distinguish progress from functional success.
- [ ] Verify Steam input and BENCH-003 protected records unchanged; document shared-bottle and P2 mapping issues separately; commit this change.

Causal evidence: `.awiline-dev/posthoc/mono-causal-001/`. No changes to BENCH-003 evidence or seals. No GUI, ordinary run, Wine source or historical product-bottle changes.
