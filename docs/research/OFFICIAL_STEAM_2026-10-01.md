# Official Windows Steam: audit and authentication handoff

Status: **authentication required; production Steam support is not implemented**.
This is a partial execution report, not a claim that PEAK is supported.

## Verified failure and current launch path

The persistent PEAK bottle is `game-962cba81-e4aa-44de-b06e-9d6f9d81fe79`.
Its existing Player.log records `Initializing GameBooter`, then
`[Steamworks.NET] SteamAPI_Init() failed`, followed by repeated
`InvalidOperationException: Steamworks is not initialized` from
`SteamUser.GetSteamID` and `SteamAuthTicketService`.

The bottle has no Valve Steam registration in its registry and no Windows
Steam client installation. Native macOS Steam was running throughout the
audit; its presence did not provide these Windows interfaces. This establishes
a missing prerequisite. It does **not** establish that adding the client alone
will resolve every initialization condition: AppID, ownership, authentication,
IPC and the game's actual behavior still need authenticated validation.

The game's unmodified DLL is at
`prefix/drive_c/awiline-app/PEAK_Data/Plugins/x86_64/steam_api64.dll`:

- Size: 319,584 bytes.
- SHA256: `670d654aa3255c5061cf0236a1cdbb2f5076cbd5ae44f613b6f4921558e83e2d`.
- Read-only string inspection finds `Software\Valve\Steam\ActiveProcess`,
  `SteamClientDll64`, `steamclient64.dll`, `SteamAppId`, `SteamGameId`,
  `SteamAPI_InitFlat`, and the failure message about creating an IPC pipe.
- No `steam_appid.txt` was found in the inspected persistent game bottle.
- Native Steam's appmanifest independently identifies AppID `3527290`,
  installation directory `PEAK`, build `25585932`. This is test evidence only.
  No native authentication files were read or copied.

The GUI uses `scripts/awiline-launch.py` / `launcher/product.py`. It locks the
per-game bottle for the entire launch, reuses `product.json`, and invokes the
native `launch --bottle ... <original source executable>` route. The native
registered-launch resolver selects the canonical bottle and runs its imported
executable with the executable's parent as working directory.

The registered resolver creates a controlled environment with explicit
`WINEPREFIX`. It inherits only selected host identity/locale variables and
sets a fixed system PATH. The repair receipt selects Wine
`wine-11.0-ft-vulkan`; the launch merges `mscoree,mshtml=` with
`d3d11=n;d3d10core=n` and injects the bottle-local MoltenVK directory through
`DYLD_LIBRARY_PATH`. Graphics DLLs already reside in the prefix. No part of
this composition was changed.

The process runner creates a Unix process group and waits for the launched
process. Cancellation runs `wineserver -k` with the explicit prefix, then stops
the process group. Product/Doctor cleanup can additionally reap detached Wine
processes only after proving prefix-owned cwd and host process birth identity.
The registered path does not yet have persistent Steam ownership semantics.
Its current cancellation kills the entire bottle, so persistent Steam cannot
simply be added without revisiting that contract.

## Prefix and IPC evidence

The local Wine 11.0 source, read without modification, selects the server socket
using the prefix directory's device/inode identity (`server/request.c`,
`dlls/ntdll/unix/server.c`). Two distinct prefix directories therefore select
distinct wineservers even with otherwise identical Unix environments. This
proves Wine server isolation; it is not an authenticated cross-prefix Steam
experiment. The Steam DLL's registry and IPC dependencies favor testing the
same prefix first. Whether Steam's own IPC can cross this boundary in this
runtime remains untested. Identical Unix environment variables alone do not
merge Wine servers. Sharing the same physical prefix selects the same server;
sharing a runtime executable alone does not.

## Official-client experiment

All new state lives under this ignored, mode-0700 directory:

`/Users/alibi/Documents/Awiline/.awiline-dev/state/steam-experiments/official-20261001/`

The layout contains:

- `SteamSetup.exe`, `installer-provenance.json`: official installer and source,
  license, size and checksum receipt.
- `prefix/drive_c/Steam/`: official installation, updates, registry, logs and
  any future authentication state managed exclusively by Steam.
- `home/`, `temp/`: experiment-local host home and temporary data.
- `environment.json`: allowlisted environment with explicit experimental prefix;
  no passwords, account tokens, auth tickets or Steam IDs.
- `bootstrap.log`, `install.log`, `client-output.log`, `session-output.log`:
  setup and bounded session capture (session output capped at 2 MB).
- `steam-session.py`, `Launch Windows Steam.command`: local experimental
  launch/handoff utility, not integrated into the product.
- `session-cleanup.json`: prefix-scoped shutdown evidence.
- `bottles-before.json`, `bottle-preservation.json`, `preexisting.diff`:
  preservation evidence for existing state and the original working tree.

Source: the Windows installer link read directly from
[Valve's download page](https://store.steampowered.com/about/),
`https://cdn.akamai.steamstatic.com/client/installer/SteamSetup.exe`.
License: Valve proprietary Steam client under the
[Steam Subscriber Agreement](https://store.steampowered.com/subscriber_agreement/).
No redistribution or third-party repackaging was performed.

Installer size: 2,380,800 bytes. SHA256:
`7d3654531c32d941b8cae81c4137fc542172bfa9635f169cb392f245a0a12bcb`.

Wine boot completed with exit 0. Host-directory symlinks were disconnected
before installation. The installer completed with exit 0 using `/S` and
`/D=C:\Steam`. Steam self-updated from its installer bootstrap into the official
64-bit client, version **1788652215**, updater built **September 2, 2026
18:32:43**. Bootstrap exit 42 corresponded to update/relaunch; the detached
updated client then created its login window. Updated package manifest and
installed client files exist.

The decisive handoff evidence is `Steam/logs/steamui_login.txt`:
`SetLoginState: WaitingForCredentials - OK`. `webhelper.txt` records a visible
`DesktopLoginWindow` titled `Sign in to`. No credentials were entered and no
authenticated session was copied from native Steam. Computer-use app inventory
did not expose the unbundled Wine window, so no screenshot-based visual
verification is claimed.

Default transport also recorded failed Steam CM WebSocket connections, while
Steam's HTTP connectivity test succeeded. A separate bounded startup with
Valve's documented `-tcp` option still attempted WebSockets and did not resolve
the failure. No credentials were entered. The first 2 GiB summed-RSS guard stopped
client startup early; it was adjusted to a bounded 4 GiB limit because multiple
CEF processes count shared mappings more than once. A subsequent bounded run
reached `WaitingForCredentials` again and shut down cleanly.

Further investigation found that the existing runtime was configured with
`--without-gnutls`, with `SONAME_LIBGNUTLS` undefined. A small WinHTTP HTTPS
probe against `https://store.steampowered.com/about/` exited 1 with
`HTTPS_OK=0 ERROR=2148074245` and `SECUR32_initSchannelSP no schannel support`.
This is a demonstrated runtime configuration gap, separate from the missing
Windows client/session in PEAK's bottle.

An isolated TLS experiment builds official GMP 6.3.0, Nettle 3.10.2, and GnuTLS
3.8.13 sources into `tls-libs/`. Provenance, licenses and archive SHA256 values
are in `tls-dependencies.json`. GMP and Nettle use LGPL-3.0-or-later or
GPL-2.0-or-later; the GnuTLS library uses LGPL-2.1-or-later, with the dependency
license conditions described in its README. Sources and their license files
are retained under `tls-sources/`. Sources came from GNU/GnuPG HTTPS release
servers, not an installed compatibility product.

The current Wine build was cloned with APFS file cloning into
`wine-11.0-ft-vulkan-tls/`. The TLS configuration is enabled only when compiling
that clone's secur32 Unix module against the new GnuTLS library. No Wine source
was patched. The baseline module checksum is checked before and after this
operation; compile/link arguments are retained in `tls-runtime-receipt.json`.
The first GnuTLS build failed because pkg-config selected arm64 Homebrew Brotli
and zstd libraries. Dependency discovery was confined to the experiment's x86
library directory and optional compression was disabled; TLS and certificate
checks remain enabled. Raw compiler warnings and the first failed linker output
remain in `build-gnutls*.log`.

The rebuilt module compiled and linked without warnings. The same WinHTTP
probe then exited **0**, `HTTPS_OK=1 ERROR=0`, with the TLS handshake completed.
The source/runtime dependency builds did emit ordinary upstream compiler
warnings (sign/prototype/unsupported warning-option and absent optional include
directory warnings); those are retained in the build logs. Optional compression
library architecture/link errors were resolved by the configuration change.
No certificate verification flags were relaxed. The handoff launcher now uses
the isolated TLS-enabled Wine clone, not the product's current runtime.

See the final verification section for the TLS and client results. No firewall,
certificate, macOS security or Steam authentication checks were disabled.

## Architecture decision: pending authenticated experiment

No production architecture was selected: the request explicitly requires a
working authenticated experiment first. No alternatives were falsely ruled
out by synthetic tests.

| Candidate | What must be demonstrated | Main tradeoff |
| --- | --- | --- |
| A: client in each existing game bottle | Original game initializes against official Steam in that bottle | Preserves current repairs/isolation; duplicates client/update/login state |
| B: shared Steam prefix plus games | Game's repair and managed dependencies compose safely inside shared prefix | Saves client state but changes game isolation and cancellation semantics |
| C: shared client/state with isolated bottles | Actual authenticated Steam IPC works across prefixes without secret copying | Cannot be assumed from a shared executable directory or Unix environment |

The current client is deliberately isolated from PEAK. **PEAK and this client
do not share a prefix.** Launching the current PEAK GUI card cannot use this
experimental session yet. No multi-GB game copy, Steam appmanifest registration,
game installation, source-prefix migration or game symlink was made.

The next experiment should retain the repaired PEAK bottle and test a reversible
same-prefix official-client arrangement before considering migration. Steam
library registration and launch-through-Steam requirements remain untested.
Do not fabricate an appmanifest or claim existing files are Steam-managed
without testing the real client's behavior.

## Verification and versions

- macOS 26.6.2, build 25G83; Apple M2.
- Existing Awiline Wine runtime: `wine-11.0`, `wine-11.0-ft-vulkan`.
- Existing PEAK graphics: DXVK `1.10.3-20230507-async`, MoltenVK `1.4.2`,
  patched bottle-local SHA256
  `cd6335d19b54904fefed3ba5f01f68889953dcf9ca9cda803da6233a3b8e6c36`.
- CMake 4.4.0; Swift 6.3.2, Swift 5 language mode.
- Homebrew Python 3.11.15; bundled Python 3.12.14 (runtime bundle 26.905.11957).
- MinGW GCC 16.1.0 compiled a disposable IPC probe; the probe was **not run**
  because Steam reached the required authentication handoff first. It supplies
  no compatibility evidence.

Commands executed from `/Users/alibi/Documents/Awiline`:

```text
cmake --build .awiline-dev/build/awiline-mvp -j 4
ctest --test-dir .awiline-dev/build/awiline-mvp --output-on-failure
PYTHONDONTWRITEBYTECODE=1 /opt/homebrew/bin/python3.11 -m unittest discover -s tests/scripts -p 'test_*.py'
PYTHONDONTWRITEBYTECODE=1 /Users/alibi/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m unittest discover -s tests/scripts -p 'test_*.py'
swiftc -swift-version 5 -parse-as-library macos/AwilineModel.swift macos/AwilineCLI.swift tests/macos/AwilineModelTests.swift -o .awiline-dev/state/steam-experiments/official-20261001/AwilineModelTests
.awiline-dev/state/steam-experiments/official-20261001/AwilineModelTests
.awiline-dev/build/wine-11.0-ft-vulkan/wine --version
git diff --check
```

Build: passed. CTest: 1/1 target passed, `All unit tests passed`, 9.81 seconds.
Initial Python run: 177 tests, three errors because Pillow was absent in that
interpreter. No code change was made for this environment issue. Bundled-Python
rerun: **193 tests passed**, 26.553 seconds. Swift: `AwilineModelTests: PASS`.
These are existing baseline regression tests, not new Steam support tests.
TrackMania, Duck Game and OAC were not relaunched or newly runtime-certified.

Installation/startup operations used Python `subprocess` argument arrays and
an allowlisted environment, equivalent to:

```text
WINEPREFIX=<experiment>/prefix HOME=<experiment>/home TMPDIR=<experiment>/temp WINEDLLOVERRIDES=mscoree,mshtml= WINEDEBUG=-all <runtime>/wine wineboot -u
<runtime>/wineserver -k
<runtime>/wineserver -w
<runtime>/wine <experiment>/prefix/drive_c/SteamSetup.exe /S /D=C:\Steam
<runtime>/wine <experiment>/prefix/drive_c/Steam/steam.exe
<experiment>/Launch Windows Steam.command --check
<experiment>/Launch Windows Steam.command --tcp --seconds 60
<experiment>/Launch Windows Steam.command --tcp --seconds 90
<experiment>/Launch Windows Steam.command --seconds 90
PYTHONDONTWRITEBYTECODE=1 /opt/homebrew/bin/python3.11 <experiment>/build-tls-deps.py
PYTHONDONTWRITEBYTECODE=1 /opt/homebrew/bin/python3.11 <experiment>/build-tls-runtime.py
```

All wineserver invocations carried the same explicit experimental WINEPREFIX.
Python downloaded the installer as a file over HTTPS; no remote script was
executed. One initial cleanup command failed because resolving the Wine wrapper
symlink incorrectly located `server/wineserver` under `tools/wine`. It was
corrected to the runtime-root server path, and explicit cleanup was rerun.
The original game bottle was not involved.

## Remaining work after user authentication

1. Verify client connectivity and let the user sign in directly to official
   Windows Steam, including Steam Guard. Do not read, copy or serialize its
   credential files into Awiline metadata or Git.
2. Prove SteamAPI initialization, SteamUser identity availability and legitimate
   auth-ticket availability against the real game; record booleans rather than
   credential/ticket values. Compare same-prefix and cross-prefix behavior.
3. Select A/B/C based on that evidence. Document disk cost before any full game
   installation, and preserve the current repaired PEAK bottle.
4. Add generic detection using corroborating signals and reliable optional
   AppID metadata; no game name or fixed AppID in production.
5. Integrate through the existing product/native launch route and compose the
   existing graphics/Mono environment. Add recoverable setup/login states in
   the GUI. Do not turn Steam failure into automatic graphics repair.
6. Implement explicit client/game session ownership before allowing Steam to
   persist after a game exits. Test game-only exit, full-session shutdown and
   preservation of unrelated prefixes/native Steam.
7. Add the requested 13 focused Steam/regression tests, rebuild, then launch
   PEAK through the ordinary GUI route. Verify Player.log and manual menu/gameplay,
   input, close, memory and orphan-process behavior before claiming support.

No production source was changed by this task. No PEAK-specific production
logic, fake Steam API, emulator, binary patch, ownership bypass, password
collection, source patch or new product dependency was added. No commit was
made; the pre-existing ten modified tracked files were preserved byte-for-byte.

The final handoff and preservation verification is recorded below after the
bounded transport check and full experimental-prefix shutdown.

## Final client result and morning action

With the isolated TLS runtime, the updated official client again entered
`WaitingForCredentials`. Its connection log fetched a fresh CM directory and
recorded `ConnectionCompleted()` over UDP. This is positive transport evidence,
not a successful account logon. Initial connection failure responses before
that connection remain in the client logs; account authentication and sustained
Steam session operation cannot be verified without the user's sign-in.

In Finder, use **Go → Go to Folder** and open:

`/Users/alibi/Documents/Awiline/.awiline-dev/state/steam-experiments/official-20261001/`

Double-click **Launch Windows Steam.command**. Sign in directly in the official
Windows Steam client, completing Steam Guard if requested. Do not send the
password or code to the agent. Leave the official client open and return to this
chat once sign-in is complete. The experiment automatically stops after one
hour or if summed prefix-owned process RSS exceeds 4 GiB. Ctrl+C in its Terminal
window stops only this experiment's prefix. Session capture is bounded to 2 MB.

The product GUI's PEAK Launch button is **not Steam-ready yet**. Authentication
is needed to prove the architecture before implementing the requested generic
production path. SteamUser/auth-ticket access, disappearance of PEAK's exception
loop, menu rendering and gameplay remain unverified.

Disk accounting: the experimental directory reports approximately **6.2 GiB**
logical/allocated file usage, including a **3.2 GiB APFS clone** of the existing
Wine build whose blocks are shared with that build. Free-space accounting fell
from about 8.5 GiB to 5.4 GiB during this task, so approximate incremental space
is **3.1 GiB**. Official Steam occupies about **1.4 GiB**, the fresh prefix's
core accounts for most of the remainder, TLS sources/builds occupy about
188 MiB, and installed TLS libraries about 5.3 MiB. **No game files were copied**
and no duplicate multi-GB PEAK installation was created.

Final checks:

- All existing bottles' file size/mtime/link inventories match the initial
  snapshot; no existing bottle files were added, removed or changed.
- The initial tracked Git diff is preserved byte-for-byte.
- The original runtime's secur32 checksum remains
  `1e55a523b1722230517794854201f5504a6a31f62702f32312e8221404cdeb79`.
- The experimental TLS module checksum is
  `a9df735a8ad111014a557815d6220745e84dc01039dd6c850bd147cada3facc7`.
- Installer/client/TLS/handoff files exist. No game installation was imported.
- Experimental session cleanup is complete, with no prefix-owned processes
  remaining. Host process inventory shows no Wine or Windows Steam processes;
  native macOS Steam remains running (PID 9522 during verification).
- `git diff --check` exits 0. The new report has no trailing whitespace.
- This report is the only new source-controlled candidate. The ten initially
  modified tracked files remain modified exactly as before; all experimental
  installers, builds, state and potential future Steam-managed secrets remain
  in ignored `.awiline-dev/`. No credential files were added to Git.
- No commit was created. Existing HEAD is
  `02ed774c8e0055e920f2dab5d81c92c022fc8680`.

Remaining warnings/failures: unauthenticated Steam session; no SteamAPI/game
validation yet; no production integration or new Steam-specific tests yet;
menu/gameplay/input verification outstanding. The missing-Pillow test error,
initial Wine-server-path error, optional-compression linker errors, original
HTTPS failure and early 2 GiB guard shutdown were diagnosed and addressed as
described above. Upstream TLS dependency compiler warnings remain in logs.
