# Steam Dock Quit investigation — 2026-12-13

Current result: the two latest traced Dock Quit tests completed a graceful Steam
shutdown; the user confirmed no reappearance. Both Steam core and CEF were absent
in the final process check. An earlier repetition did reopen, before lifecycle
tracing was installed. Its cause is not established. This is a verified mitigation
in the observed latest cycles, not proof that the intermittent issue cannot recur.
The new distribution candidate is withheld; the existing test1 ZIP is unchanged.

## Change

Quitting Windows Steam through the macOS Dock can terminate its CEF process while
the Steam core stays alive and restarts the UI. Window-close is a different action;
the user corrected the reproduction to Dock Quit.

The wrapper now observes WM_ENDSESSION(TRUE, 0) on the primary CEF thread through
an Awiline-owned, thread-scoped hook DLL. Only that signal requests Valve's
ordinary `steam.exe -shutdown`. A clean CEF exit, crash or worker exit alone never
requests shutdown. The original Steam process image is checked and its handle
retained; shutdown itself uses Steam IPC in the same explicit prefix rather than
exact-PID termination. Wine source was read, not modified.

Hook installation has a separate ownership/hash receipt, atomic staging and
rollback. Foreign, modified or symlink DLLs are refused. Both C sources, the MIT
license, hashes and actual compiler information are bundled. Bounded lifecycle
logging records fixed event labels and numeric process/thread state in the managed
Windows temporary directory's `awiline-steam-dock-quit.log`, without account IDs,
arguments or input. It stops appending near 64 KiB; concurrent writes can modestly
exceed that limit. An absent later entry is not proof that no event happened.

## Runtime evidence

- User selected Quit through Dock twice in the diagnostic build. Each trace shows
  WM_QUERYENDSESSION/WM_ENDSESSION, a successful event open, a live retained
  original process, creation of the official shutdown command, and completion of
  that subprocess. The trace's `shutdown-wait 0` is WAIT_OBJECT_0, not an exit code.
- User's latest answer: “не появилось”. Final process snapshot: no Steam core or
  webhelper processes. See `lifecycle-trace.txt` and `final-observation.json`.
- Earlier single untraced success: five snapshots over 20 seconds without
  reappearance (`dock-quit-observation.json`). A later user repetition did reopen;
  the successful sample must not conceal that failed repetition.
- Real bundled-Wine fixture: old wrapper fails Dock shutdown (exit 40); revised
  wrapper passes Dock shutdown, crash/exit-code preservation, worker exclusion,
  wrong-image exclusion and ordinary clean helper restart (`fixture-results.json`).
  Final diagnostic binaries also pass all five (`final-fixture-results.json`).
- Installed hook matches the packaged hook and receipt; final hashes and exact
  compiler flags are in `helper-build.json` and `final-observation.json`.
- Independent read-only review found no blocking code issue. Review explicitly
  required actual Dock delivery and cautioned against explaining the earlier
  intermittent recurrence from the later successful samples.

## Commands and results

All implementation commands ran in the `codex/standalone-app` worktree.

```
bash scripts/build-macos-app.sh --standalone --local-validation
codesign --verify --deep --strict dist/standalone/Awiline.app
python3 -m unittest discover -s tests/scripts -p test_steam_quit_hook.py
python3 -m unittest discover -s tests/scripts -p test_steam_webhelper.py
python3 -m unittest discover -s tests/scripts -p test_steam_environment.py
python3 -m unittest discover -s tests/scripts -p test_standalone_bundle.py
git diff --check
```

All exited 0. Unit-test counts: 6, 15, 29 and 10 respectively (60 total).
The standalone build compiled both C components with MinGW GCC 16.1.0,
`-Wall -Wextra -Werror -O2`; exact flags are in the build receipt.
Fixture compilation used the same compiler and flags with `-municode`;
`-DFIXTURE_HELPER -luser32` selected the fake CEF helper. The x86 fake Steam
fixture was built with i686-w64-mingw32-gcc 16.1.0.

Final PE fixture command used bundled Wine with explicit disposable WINEPREFIX
`.awiline-dev/steam-dock-quit-tests/prefix` and `C:\AwilineQuitTest\run.exe`.
Only that disposable fixture server was stopped after testing.

Embedded-runtime check, exit 0 / `runtime_ready`:

```
dist/standalone/Awiline.app/Contents/Frameworks/Python/bin/python3 -I -B \
  dist/standalone/Awiline.app/Contents/Resources/app/scripts/awiline-library.py \
  --repository-root '/Users/alibi/Library/Application Support/Awiline' runtime-check
```

The initial attempt to use `Awiline --runtime-check` was not a valid check: the GUI
ignores that option. The duplicate GUI process created by that command was closed;
the correct embedded-service check above was then used and passed.

An additional edge probe ran bundled Wine `C:\Steam\steam.exe -shutdown` with no
client. It reached the 30-second harness timeout and is not a passing command test.
Steam's updater ran during that probe; afterward no Steam processes remained.
Product code checks the retained original handle before shutdown, but the narrow
check-to-IPC race remains. No success is claimed for the no-client probe.

## Versions and remaining limitations

Apple M2 / 16 GB, macOS 26.6.2 (25G83); Awiline 0.1.0 (1);
Wine 11.0; CPython 3.13.18+20261208; MinGW GCC 16.1.0,
x86_64-w64-mingw32; Steam client 1794536281.
GnuTLS 3.8.13, nettle 3.10.2, GMP 6.3.0, FreeType 2.14.3,
MoltenVK 1.4.2, DXVK 1.10.3-20230507-async (async disabled),
Pillow 13.0.0, NumPy 2.5.5.

The app is ad-hoc signed, without Apple notarization; a separate physical clean
Mac remains unverified. The build report records 130 relocation/signature-replace
messages; final strict signature verification passed. No new game performance or
active-unsaved-game Dock Quit claim is made. Valve handles any game shutdown
prompts; no forced game termination was added. The original checkout's
pre-existing modifications were preserved. No default ~/.wine, save edits,
proprietary components, sudo or global macOS security changes were used.

Candidate archive `dist/testers/DO-NOT-DISTRIBUTE-dock-candidate1.zip` and its
expanded folder contain the earlier candidate and must not be sent to testers.
Published test1 instructions and artifact were left unchanged. Rollback apps and
all fixture/build outputs remain under the worktree's ignored development/output
directories. New tracked paths are limited to implementation, tests and this report.
