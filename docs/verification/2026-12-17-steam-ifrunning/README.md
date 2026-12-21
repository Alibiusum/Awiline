# Steam shutdown guard and tester build — 2026-12-17

Added `-ifrunning` to the wrapper's official `steam.exe -shutdown` request.
The retained original handle check cannot prevent the client from exiting between
that check and CreateProcess. Without a guard, Steam can run its updater in that
interval, as the previous no-client probe demonstrated. The new guard closes this
specific path. This does not establish that it caused the earlier intermittent
user report; that historical recurrence remains unattributed.

Runtime checks used bundled Wine 11.0 and official Steam client 1794536281:

- Running managed client: `steam.exe -shutdown -ifrunning` completed with exit 0;
  Steam core and helpers exited.
- No-client disposable prefix: the same exact arguments exited 255 promptly;
  only the copied official steam.exe remained, with no updater files or UI.
  Exit 255 is recorded as refusal to start, not an ordinary exit-0 test.
- Final packaged wrapper: all five real-Wine fixture cases passed (exit 0):
  Dock end-session, crash preservation, worker exclusion, wrong-image exclusion,
  and ordinary clean helper restart. See runtime-tests.json.
- New app launched through the Awiline GUI, wrapper/hook installed, user selected
  Dock Quit and replied “снова не открывается”. Trace records WM_ENDSESSION,
  event receipt and shutdown subprocess completion. Final process snapshot contains
  no Steam core/helper; see dock-result.json and lifecycle-trace.txt.
  The trace's shutdown-wait 0 means WAIT_OBJECT_0, not a subprocess exit code.
- Unit suites test_steam_quit_hook.py / test_steam_webhelper.py /
  test_steam_environment.py / test_standalone_bundle.py: 6/15/29/10 passed.

Commands:

```
bash scripts/build-macos-app.sh --standalone --local-validation
codesign --verify --deep --strict dist/standalone/Awiline.app
python3 -m unittest discover -s tests/scripts -p test_steam_quit_hook.py
python3 -m unittest discover -s tests/scripts -p test_steam_webhelper.py
python3 -m unittest discover -s tests/scripts -p test_steam_environment.py
python3 -m unittest discover -s tests/scripts -p test_standalone_bundle.py
git diff --check
```

All above exited 0. Fixture command was bundled Wine `C:\AwilineQuitTest\run.exe`
with explicit `.awiline-dev/steam-dock-quit-tests/prefix`; only that disposable
server was stopped afterward. The official no-client probe used the same isolated
prefix and `C:\NoClient\steam.exe -shutdown -ifrunning`. Managed data, credentials,
saves, default ~/.wine and the original checkout were not edited by the probes.
No new dependency, Wine source patch, sudo or security-setting change was needed.

Versions: macOS 26.6.2 (25G83), M2/16 GB; Awiline 0.1.0 (1); Wine 11.0;
CPython 3.13.18+20261208; MinGW GCC 16.1.0 x86_64-w64-mingw32;
Pillow 13.0.0, NumPy 2.5.5, GnuTLS 3.8.13, nettle 3.10.2, GMP 6.3.0,
FreeType 2.14.3, MoltenVK 1.4.2, DXVK 1.10.3-20230507-async (async off).
Exact component build flags/hashes: helper-build.json.

Tester archive: dist/testers/Awiline-0.1.0-test2-AppleSilicon.zip.
Archive extraction, document equality, strict codesign and embedded runtime-check
are recorded in docs/testing/tester-kit-verification.json, alongside its size/hash
and exact commands. SHA256SUMS-test2.txt is beside the ZIP. The archive contains
only the app and three Russian instruction/feedback documents, without the managed
Steam installation, accounts, games or saves.

Remaining limitations: ad-hoc signature, no Apple notarization; Gatekeeper rejection
is expected. A separate physical clean Mac, new game regression and active-game
Dock Quit were not verified in this follow-up. Earlier intermittent reopening is
not conclusively attributed; testers should report a recurrence. Build report has
130 relocation/signature-replacement messages; final strict signature check passed.
Test1 and the explicitly withheld earlier candidate were not overwritten.
