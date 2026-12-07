# Built-in exact profiles: approved trust boundary and implementation plan

The user selected an immutable built-in catalog, updated with the application,
on 2026-11-06. This extends the approved one-baseline slice; no online catalog,
personal profile import, arbitrary recipe command or repair action is introduced.

## Concrete design and decisions

Use a versioned, strict data-only JSON resource with a digest pinned in the
resolver code. Package the same resource before app signing. The packaged CLI
selects the adjacent resource; the development CLI uses its code-owned resource.
There is no runtime path override for user/community profiles. This pins data
within the existing code-integrity boundary; it is not an independent signature
system. The development app still loads checkout-owned code/runtime, so this
does not establish a self-contained publisher-trusted shipping product.

The only initial recipe kind is `baseline_stdout`: one fresh Doctor baseline,
fixed runtime ID, exact relative entrypoint and arguments, bounded timeout and
a data-only stdout oracle. No commands, shell, downloads, installers, registry
edits, DLL overrides or promotion fields are legal. Inputs match the entire
admitted application folder. Runtime identity covers the full build tree and
resolved file-link payloads; directory links are rejected and non-system native
dependencies outside the build make this initial profile unavailable. Host scope
is exact architecture, macOS version and OS build. Profiles retain source,
verification timestamp, evidence digest, oracle scope and limitations. Age is
reported; no arbitrary expiry interval or latest-revocation claim is invented.

Match original inputs for candidate retrieval, then guard the actual prepared
seed immediately before execution, with runtime and host checks. Recheck after
execution before reporting verified readiness. A mismatch must not attach the
profile's oracle or trigger a second execution. It runs the same single baseline
as unknown (or invalidates the observed result if drift occurs after execution).
Process exit/window appearance alone never yields verified readiness.

The first catalog entry will be generated only after a new exact stdout-oracle
run of the repository-owned harmless hello fixture with stable before/after
input/runtime fingerprints. No third-party dependency is added. Fixture license
is not declared in this repository and will be recorded as such, not invented.

## Steps and acceptance checks

- [x] Snapshot the current dirty state and preserve previous stage evidence.
- [x] Write and observe failing resolver tests: strict schema/pinned resource,
  whole-folder identity, runtime and host mismatch, arguments/entrypoint,
  clock/age, links, budgets, ambiguous matches and command-field rejection.
- [x] Implement `launcher/profiles.py` and the initial empty resource. Reuse
  existing evidence readers and runtime dependency inspection, no new package.
- [x] Add failing integration tests, then guard matching in `doctor/engine.py`
  and `launcher/baseline.py`. Confirm no provider/retry/promotion path appears.
- [x] Add `verified_launch` to the CLI/UI protocol. Preserve it through exit-zero
  completion/history; distinguish failed and unavailable oracles.
- [x] Include the catalog in `scripts/build-macos-app.sh` before signing. Test
  resource loading without overwriting the user's existing installed app.
- [x] Run a fresh harmless oracle verification, retain identities and evidence,
  then add the exact entry and pin the catalog digest.
- [x] Exercise actual CLI match, mismatched files/arguments/runtime/host guards,
  missing/tampered catalog, repeat/cancel invariants as applicable, and record
  versions, commands, source hashes, warnings and remaining failures.
- [x] Run Python, C++/CTest, Swift model/application and bundle-safety checks.
  Preserve the previously observed Steam full-suite failure in all reporting.

Alternatives rejected for this stage: Python-only profile literals are harder
to inspect/package independently; editable local JSON weakens the selected
publisher boundary; a signed online update protocol adds unapproved distribution
and revocation policy. No evidence claim is broader than the fixture oracle.

All implementation and check commands executed. Final runtime six-case smoke passed; profile tests21/21, baseline10/10, CTest1/1, Swift model/application and build-safety2/2 passed. Full Python suite343/344 retains the original Steam failure. No shipping/GUI/game readiness claim. See the catalog report and checks.json for evidence.
