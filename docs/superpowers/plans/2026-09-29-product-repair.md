# Per-game persistent repair implementation plan

Goal: connect the existing GUI to isolated Doctor repair and persistent, reversible game bottles without changing candidate eligibility.

- [ ] Derive ordinary bottle IDs from the existing saved UUID (`game-<lowercase UUID>`), migrate missing legacy UUIDs once, preserve the official TrackMania route. Verify persistence and distinct same-name executables in Swift tests.
- [ ] Add a `launch` CLI bridge and a small Python product coordinator. Use native bottle creation/run, import a private companion-files copy, skip Doctor on successful launches, and diagnose only compatibility evidence after failure. Keep infrastructure failures separate.
- [ ] Validate the selected Doctor comparison, unchanged source, cleanup, retry evidence and representable repair. For PROGRESSED require no remaining blocker/terminal failure and survival through the observation period. Stage the selected retry and atomically exchange entire bottle directories with macOS rename swap. Retain previous bottle and report/candidate/runtime metadata for rollback.
- [ ] Connect phase events to the existing GUI badge; keep raw reports in developer logs. Exercise orchestration, rejection, source isolation, atomic failure and reuse using synthetic fixtures before real validation.
- [ ] Run focused Swift/Python tests, existing Doctor tests, CTest and app build. Run the exact bundled product launch path against the local Steam validation input, then launch the promoted bottle again. Check TrackMania's existing native path. Record versions, commands, outcomes and limitations, commit, and verify a clean tree.

No dependencies, benchmark reruns, capture work, source-level Wine patches or input mapping changes. Large copies use the existing APFS clone helper; only disposable trees created by this product run may be removed after evidence is retained. The old bottle remains rollback data.
