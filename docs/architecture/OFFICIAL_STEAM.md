# Official Windows Steam (signed DEV integration)

Ordinary registered games keep their existing isolated bottles and Doctor repairs.
A newly imported Steam installation is identified by a read-only local appmanifest
and real library path. DLL-only or incomplete evidence is unresolved; an AppID is
never guessed. Re-adding a previously isolated title preserves its existing route.
Explicit migration is available with the DEV CLI:

    awiline launch --bottle game-<uuid> --register --migrate-steam /absolute/game.exe

The shared manager uses `.awiline-dev/state/steam/environment.json`, with stable
`prefix`, `runtime/wine-11.0-steam`, `libraries`, `support`, and `games` directories.
This DEV state is ignored by Git. Clean-machine acquisition is not included yet.
The generic adoption script verifies a supplied frozen manifest checksum, renames
attested directories on the same volume and retains old aliases for rollback.
Valve authentication remains opaque inside its original prefix; it is never copied
into per-game metadata or parsed to infer login.

Steam-dependent games share the official Steam wineserver. Cross-prefix IPC was
previously disproven for this verified Wine 11 setup after satisfying discovery.
Public ISteamClient/ISteamUser calls observe only interface/pipe/logged-on booleans.
The own status helper is cloned into `drive_c/awiline-support` and executed by
its C: path; this prefix does not require a host-wide Z: mapping. Only tagged
helper output enters the boolean allowlist.
The current bridge requires the game's official x64 Steamworks redistributable;
unsupported/missing versions fail safely. No ticket or SteamID query is performed.
AppID environment values provide context, not evidence of ownership.

Launch views live at `prefix/drive_c/awiline-games/game-<uuid>`. Immutable Unity
asset/runtime trees are reused through links; mutable files and unknown small
folders are local APFS clones (bounded fallback). Whole-view allocation is checked
before copying. EXE/DLL hashes are checked before publication and on reuse.
Validated Doctor graphics receipts provide app-local DXVK DLLs and process-local
MoltenVK/DLL overrides. No game name or AppID selects graphics or input behavior.

The manager owns official Steam, WebHelper and its server. An active game holds a
reservation acquired under the shared session lock. Normal exit waits for live
game children; cancellation targets its process group and unique launch directory.
It never shuts down the shared wineserver. Explicit DEV shutdown:

    awiline launch --bottle game-<uuid> --stop-steam

Shutdown holds the same session lock and refuses active games, then requests
`steam.exe -shutdown` and cleans only the managed Windows Wine server. Native Mac
Steam and unrelated prefixes are not targeted. Application exit does not silently
stop the shared client.
Game cancellation waits for its parent and takes bounded fresh ownership snapshots
to catch crash handlers created during shutdown. Repeated Steam shutdown does not
start an absent client; a nonzero Wine `-k` result requires `-w` to confirm that the
managed prefix server lock is released. Registration and shutdown return existing
non-secret result receipts.

On controlled startup the original Valve WebHelper is restored for official
verification/update. After fresh verification settles, the manager applies a
hash-receipted wrapper, retaining official originals. It invokes the real helper
with `--disable-gpu --single-process`, preserving argv, environment and exit code.
Updates and wrapper upgrades are detected; no Valve binary is patched.

Runtime capabilities (`steam_crypto`, `coreaudio`, `mouse_in_pointer`, `vulkan`,
`wow64`) attest the exact previously verified module hashes. GnuTLS/bcrypt/Schannel,
upstream CoreAudio and the generic Wine pointer source patch are runtime features.
See `runtime/patches/README.md` for sources/licenses. Acquiring a publicly packaged,
fully relocatable runtime and performance work remain separate follow-ups.

GUI progress exposes startup, official Steam sign-in, ready, launch and running.
Credentials and Steam Guard are entered only in the official Steam window.
Unknown/logged-out state keeps that UI open and requests retry. Game output is
consumed in bounded RAM; only non-secret error counters and memory health are
persisted. Raw Steam/game authentication output is not stored by the manager.
