# User-attributed graphics repair

Verified on 2026-09-30 with One-armed cook on an isolated scratch bottle.
The user reported that the ordinary game process remained open while the 3D
world was black. Doctor's automatic baseline remained `UNKNOWN`: Wine's
`wined3d_select_feature_level` warning is nonterminal because the same warning
also occurs during playable Duck Game sessions.

The product CLI accepts `--report-graphics-output-broken` with the normal
`--repository-root`, `--cli`, `--bottle`, and game executable arguments. This
explicit report is stored in the Doctor registration as
`{"attribution":"USER","kind":"graphics_output_broken"}`. It permits the
validated generic DXVK/MoltenVK provider to be evaluated for an `UNKNOWN`
baseline; it does not change the baseline failure class or create a terminal
incident. Without the report, `UNKNOWN` still yields no automatic graphics
retry. Other terminal failures and incomplete evidence still block this path.

The isolated retry replaces only hash-matched Wine builtins in its own
`system32` and `syswow64` directories, so child game processes can load DXVK.
It supplies MoltenVK through a retry-scoped `DYLD_LIBRARY_PATH`. A retry that
shows D3D11 feature level 11_0 and a sustained launch can receive the
conservative `PROGRESSED` result. The product then returns
`awaiting_visual_confirmation` and retains the retry without promotion.
After the user confirms real 3D gameplay, `--confirm-graphics-run <run-id>`
rechecks the report, source bottle, payload hashes, and cleanup before the
existing atomic bottle exchange. The promoted bottle contains
`awiline-support/graphics/moltenvk/libMoltenVK.dylib`, DXVK DLLs, provider
provenance and licenses, and the user's visual confirmation. Later normal
launches use that bottle-local library only for the game process.

This experiment used DXVK-macOS `1.10.3-20230507-async` and patched MoltenVK
tag `v1.4.2`. The universal MoltenVK library has x86_64 and arm64 slices and
SHA-256 `cd6335d19b54904fefed3ba5f01f68889953dcf9ca9cda803da6233a3b8e6c36`.
The integrated OAC run retained baseline `UNKNOWN`, selected the generic
provider from the user report, observed D3D11 feature level 11_0, and returned
`PROGRESSED`. The user visually confirmed working 3D gameplay before
promotion. A later ordinary launch loaded the library from the promoted
scratch bottle and did not invoke Doctor. That ordinary session was stopped
deliberately after this check; its cancellation status is not a game crash.

The provider manifest currently references local development assets for the
initial repair. Promotion is self-contained, but a clean end-user installation
still needs a distribution mechanism for DXVK and MoltenVK. No graphics binary
is committed to Git, and no shared dependency store is introduced here.
