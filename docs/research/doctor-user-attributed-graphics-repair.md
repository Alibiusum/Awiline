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

The subsequent dependency acquisition change pins the same DXVK-macOS
`1.10.3-20230507-async` DLLs and patched MoltenVK `1.4.2` library in
`doctor/graphics-provider.json`. The DXVK release archive has SHA-256
`acd1520ad105d8ef124a09c8e11a259a5dc8bdc565ad18e0e52693f9807b2477`;
the four extracted DLL hashes remain individually pinned in the manifest.
The MoltenVK dylib retains the SHA-256 above and both host architectures.
Its patch provenance is the public `build-moltenvk-ue4.yml` workflow, which
checks out the Khronos `v1.4.2` tag and inserts the historical UE4 shader
workaround before the macOS build. Awiline does not build it on the user's Mac.

After an eligible graphics baseline or an explicit user-attributed graphics
report, Doctor downloads the two pinned artifacts over HTTPS into a temporary directory
under `~/Library/Application Support/Awiline/dependencies`, verifies the archive,
the individual DLLs, the dylib and its architectures, then atomically publishes
one versioned cache entry. It revalidates cached files on each use. A failed
download leaves no published entry. The cache can serve later game repairs
offline. The existing provider copies the validated payloads into a disposable
retry; promotion copies the dylib into the bottle and retains DXVK DLLs in the
prefix. The bottle also receives the upstream DXVK and MoltenVK license texts,
source URLs, download URLs, hashes and patch provenance. Ordinary launches use
only the bottle-local runtime dependency.

DXVK-macOS is a public fork of DXVK under the zlib/libpng license. MoltenVK
`v1.4.2` is Apache-2.0; the pinned license texts are in `doctor/licenses/`.
The patched dylib is hosted as a versioned asset in the public
[Awiline graphics dependencies repository](https://github.com/Alibiusum/awiline-graphics-dependencies/releases/tag/graphics-deps-1.4.2-1).
That repository also retains the build workflow, upstream license texts, and
source links. The short-lived GitHub Actions artifact is not the production
download URL.
