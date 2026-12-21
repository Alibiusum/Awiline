# Public alpha readiness

Assessment: suitable for supervised technical testing, **not yet verified for an independent public alpha**. No release was published by this review.

## Implemented and recorded

The integrated standalone branch provides embedded Python/Wine assembly, relocatable paths, Application Support state, first-run runtime checks, official Steam setup, and game registration. Historical local reports record relocated execution, PE smoke tests, Find The Needle Demo gameplay/repeated launches, and Steam Dock shutdown fixes. See [standalone build](standalone-build.md), [runtime evidence](verification/2026-12-10-standalone/README.md), and [latest shutdown evidence](verification/2026-12-17-steam-ifrunning/README.md).

The existing local standalone app passed `codesign --verify --deep --strict`; `spctl --assess --type execute` rejected it (exit 3). Signature integrity therefore does not establish Gatekeeper acceptance. The existing tester ZIP is approximately 529 MB. It was not rebuilt or published by this review, and its receipt does not certify the newly integrated source revision.

## Required before independent distribution

1. Produce a fresh artifact from the final main revision and record the source commit, exact inputs, licenses, inventories and checksums. The current assembler consumes a prepared runtime tree; acquisition/build is not one automated clean-machine pipeline.
2. Obtain an appropriate distribution signing identity, validate hardened-runtime requirements, notarize and staple the artifact, then test a quarantined download through normal Finder/Gatekeeper flows. Never require disabling security protections.
3. Test on a second Apple Silicon Mac or fresh independent account with no checkout, developer tools, cached Wine/Python, or existing Awiline state. Cover missing Rosetta, low disk, interrupted downloads, relocation, normal uninstall and retained saves.
4. Verify official Steam download, agreements/login, game install, launch, input, audio, normal exit, repeat launch, Dock Quit and recovery on that machine. The user must complete credentials and agreements normally.
5. Resolve redistribution obligations for every bundled component, including source availability for modified LGPL components. Select a repository-wide license separately with maintainer approval; none was introduced here.
6. Publish precise supported macOS/hardware requirements and a narrow tested-game list, expected storage/network requirements, known issues, and recovery steps. Do not describe the existing local gameplay evidence as universal support.
7. Establish a sanitized support-report export and update/rollback policy. Complete accessible English onboarding or clearly state the current UI language and tester scope.

## Fresh review limits

C++/Python/Swift regression checks validate code, not second-machine installation. No game or Steam session was started in this review. Native UI inspection was attempted but the computer-use service failed to start screen capture; no new GUI verification is claimed. Existing authentic screenshots remain available. Public signing, notarization and independent clean-machine acceptance remain release blockers.
