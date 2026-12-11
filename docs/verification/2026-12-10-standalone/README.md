# Standalone validation — 10 December 2026

Status: **local runtime, GUI, official Steam setup, game launch and normal exit passed**.
The updated app also launched the game with its Play button; second-session visual confirmation is pending.
This is a fresh-state test on the development Mac, not a separate clean Mac test
or a public distribution approval.

## Artifact

`dist/standalone/Awiline.app`, bundle version 0.1.0 (1), ID `dev.awiline.app`.
Native CLI reports `Awiline 0.0.3-dev`. The ordinary development app and original
checkout were preserved. No original Steam prefix, account, game or save was
copied. The final build contains 163 Mach-O files and 4,733 inventoried regular
files; symlinks are independently checked for containment.

Archive: `Awiline-0.1.0-local-validation.zip`, 553,583,535 bytes,
SHA-256 `e17873655bc59a0a2916127ea2fe4ce004ab882de67d2bfb56c2c81280077bfd`.
It was created using `ditto -c -k --sequesterRsrc --keepParent`, extracted again,
and its signature, helper and embedded runtime validation passed. See
`archive-validation.json` for exact commands. The extracted test copy was removed.

The app contains embedded runtime dependencies and precompiled helpers. Its
runtime paths work through internal `Python.framework` / `Wine.framework`
aliases. The developer-only assembler still requires a prepared dependency stage;
full automated source acquisition/build is not finished.

## Executed checks

- Native default and standalone CTest suites: 1/1 each passed after the framework
  alias fix (13.05 and 10.38 seconds).
- Broad embedded-Python backend suite: 187 passed. After final graphics changes,
  73 relevant graphics/setup/layout/Doctor tests passed.
- Packaging tests: 10 passed, including runtime alias preservation on a case
  insensitive filesystem, manifest membership and dependency closure boundaries.
- Swift standalone and existing model executables: both PASS.
- Existing development build safety tests: 2 passed.
- Full `bash scripts/build-macos-app.sh --standalone --local-validation`: exit 0.
- Actual `codesign --verify --deep --strict`: exit 0 before and after relocation.
- Relocated to `~/Library/Caches/Awiline Standalone Validation/` outside both
  checkouts, with a fresh explicit `WINEPREFIX` and controlled environment.
- `sandbox-exec` denied reads of both source checkouts, Homebrew and developer
  directories and execution of system Python/Swift/otool/lipo/compiler tools.
  Negative canaries confirmed source reads and system Python were denied.
- Embedded Python, Pillow, NumPy and ImageCms imported successfully. Native
  helper, runtime manifest validation, bundled graphics provider validation and
  snapshot succeeded. Fresh Wine prefix creation and `wine --version` succeeded.
- Both compiled Windows fixtures printed the expected greeting and architecture
  (`x86_64 / PE32+`, `i386 / PE32`) with exit 0 under those restrictions.
- Regular-file hashes and symlink targets were unchanged after the runtime test.
- Official `SteamSetup.exe` download using the bundled backend and macOS HTTPS
  trust succeeded under the same restrictions. Source/hash/size receipt is in
  `official-installer-download.json`. The installer was not executed or accepted.
- After moving the app again with an existing prefix, manifest validation and
  both PE fixtures passed, and the strict signature remained valid.

Exact invocations, output and return codes are in
`runtime-smoke-v3.json` and `relocation-after-setup.json`. Build-time signing and
closure commands are in `dist/standalone/Awiline.build-report.json`; the complete
file inventory is in `dist/standalone/Awiline.inventory.json`.

The reproducible smoke invocation was:

```sh
python3 scripts/verify-standalone-runtime.py \
  --app '/Users/alibi/Library/Caches/Awiline Standalone Validation/Awiline.app' \
  --data-root '/Users/alibi/Library/Caches/Awiline Standalone Validation/Runtime State 3' \
  --pe-x64 '/Users/alibi/Library/Caches/Awiline Standalone Validation/hello-x64.exe' \
  --pe-x86 '/Users/alibi/Library/Caches/Awiline Standalone Validation/hello-x86.exe' \
  --report '/Users/alibi/Library/Caches/Awiline Standalone Validation/runtime-smoke-v3.json' \
  --deny-source /Users/alibi/Documents/Awiline \
  --deny-source /Users/alibi/.codex/worktrees/standalone-app/Awiline
```

The test app was subsequently moved to `Awiline Moved After Setup.app`. Disposable
test prefixes and obsolete failed app artifacts were stopped by exact-prefix
Wine-server commands and removed; retained evidence is listed in `cleanup.json`.
The original checkout still has exactly its prior modified PCK files, plan and
`output/launchx/` directory.

## Exact versions

Host: Apple M2, macOS 26.6.2 (25G83). Build tools: Apple Swift 6.3.3
(swiftlang-6.3.3.1.3), AppleClang 21.0.0.21000101, CMake 4.4.0, both MinGW GCC
targets 16.1.0. GUI target: arm64 macOS 26.0; Rosetta check helper: x86_64.

Runtime: Wine 11.0, CPython 3.13.18+20261208, Pillow 13.0.0, NumPy 2.5.5,
GnuTLS 3.8.13, nettle 3.10.2, GMP 6.3.0, FreeType 2.14.3, MoltenVK 1.4.2,
DXVK 1.10.3-20230507-async (async is not enabled for the game). Included GnuTLS
source components: minitasn1 4.20.0 and its included unistring subset.

## Failures, warnings and pending acceptance

Two initial packaging attempts failed strict signing because Python/Wine were
plain directories in Frameworks. Proper signed framework envelopes resolved it.
The first envelope used `Wine` as its metadata executable, colliding with `wine`
on APFS; unique marker names and a regression test resolved it. A first PE smoke
incorrectly used a host path in a prefix with no Z: mapping; the corrected test
copies fixtures into C: and uses Windows paths. These failed runs were not counted
as successful runtime proof.

The final build recorded 130 signing diagnostics: 129 existing signatures replaced
and one stale Pillow build RPATH change invalidating its old signature before
re-signing. Final strict verification passed. A diagnostic PE run warned that its
host working directory had no Windows mapping; both programs ran successfully.
The smoke script now uses a working directory inside C:. An earlier concurrent
product timing test failed once; its sequential 44-test rerun passed.

The Mac was locked when computer-use attempted to open the GUI. No security
settings were changed. Pending: visible first-run UI, ordinary official Steam
installer/login/agreements, demo download, rendered game and input, normal exit
and second Play. These steps require the unlocked Mac; login and agreements are
normal user actions. The demo's prior verified profile does not establish a
successful launch with this newly packaged runtime.

No Developer ID Application or Apple Development signing identity is available.
The app uses explicit local ad-hoc signing and is not notarized. Hardened-runtime
distribution validation, Developer ID signing, notarization/stapling and a
separate clean Mac test remain required before public release. Gatekeeper, SIP,
library validation and other global security mechanisms were not disabled.


## Follow-up — 11 December 2026

The relocated native GUI opened successfully. Its first-run action created the
managed prefix and acquired the official Steam installer. Steam is now installed
in the managed prefix. Its bootstrap log records `Verification complete` and
installed client version `1794536281`. Awiline verified the updated client and
created its wrapper receipt, then the GUI's Install Demo action returned the
instruction to confirm installation in official Steam. AppID 5165210 has no
installed appmanifest yet. Login, game download, render/input and second launch
remain pending normal user interaction in Windows Steam. Computer-use could
control Awiline, but could not capture the Windows Steam surface; its client
connection log also recorded reconnect attempts before login.

Cancellation of an earlier installer attempt exposed a stale progress marker and
KeyboardInterrupt traceback. Commit 8bb8b7a clears pending progress in finally,
returns a finished cancelled event (130), and uses a working directory inside C:.
26 setup tests passed. This change is committed in source; the existing local
validation archive has not yet been rebuilt with it.


### Steam black-window investigation

The user observed a black Steam surface. The managed CEF log showed ANGLE/D3D11
context creation failures. Its running webhelper lacked the already-receipted
wrapper flags; the wrapper file on disk was installed only after Steam had loaded
CEF. Restarting all Steam alone allowed Valve verification to restore its helper
again. After fresh verification, reinstalling the receipted wrapper and restarting
only revalidated, managed-prefix-owned webhelpers produced a running helper with
`--disable-gpu --single-process`. Its new log reached the login window load and
had no new EGL context creation error. Visual confirmation remains pending;
auth-session transport failures are still reported separately.

Source now automatically restarts only owned CEF helpers after changing the
verified helper to its wrapper, preserving the Steam process and rejecting PID
identity changes. 27 focused setup tests passed, including helper ownership/PID
reuse. Existing local archive/running app have not yet been rebuilt with this
source change. No login, credentials, game files, or old development prefix were
modified in this investigation.


## Final local integration — 11 December 2026

The user completed login in the new managed Windows Steam and acquired demo
build 26260645 from Steam (AppID 5165210). The user confirmed the game works,
then exited normally. First successful run returned exit 0, session_reached_running
true and zero observed Steam-init, auth-ticket or unhandled-exception failures;
Steam stayed alive. Evidence: game-first-success.json.

The first attempt exposed Godot selecting D3D12 before reading the game's settings
file, failing compute-pipeline creation with 0x80004005. Commit af3143b adds the
engine-start arguments --rendering-driver vulkan for only the known demo build.
The Vulkan launch identified Apple M2 and remained running. Godot version:
4.7.2.stable.custom_build.3ea155ec3; Vulkan 1.2.357. The existing separate-rendering
thread experimental warning remains; the earlier A/B results did not justify
changing that setting.

A rebuilt app incorporates the cancellation, CEF restart and Vulkan corrections.
The old GUI was quit normally, the new dist/standalone/Awiline.app opened, and
its primary Play button was clicked using computer-use. Its recorded command
contains --rendering-driver vulkan. The second session reached 45 seconds with
zero observed Steam/auth/exception failures. Evidence: game-second-launch.json
and game-second-health.json. Second-session visual confirmation is pending.
28 setup tests and 29 SteamEnvironment tests passed during the related fixes.

The updated full build completed successfully with 163 native files and 4733
inventory entries; embedded runtime-check and strict signatures passed. The new
ZIP was extracted and tested again (archive-validation-final.json). It supersedes
the earlier archive checksums above: 553583901 bytes, SHA-256
`d614ac7d3182a17b591c4290728d7f2493c18be579db76c6acfde1c93b84084a`.
Earlier statements about unreconstructed source fixes describe intermediate
stages; all three runtime corrections are now in the updated app and archive.

The original checkout's four prior modified/untracked entries remain unchanged.
No original prefix/account/save was copied. New Steam login/game/save data belong
to the managed Application Support/Awiline prefix and are preserved. Public
Developer ID signing/notarization and a separate physical clean Mac remain
unverified; this artifact remains explicitly local-validation.
