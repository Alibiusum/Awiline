# Awiline performance work — 2026-10-27

## Scope and guardrails
User requested engine/runtime and per-game optimization, not reduced resolution or quality. Preserve the native UI work and preexisting Steam output-reader health fix. No proprietary CrossOver code/components, security changes, global Wine prefixes, or prefix recreation. No claim of CrossOver parity without a controlled comparison.

## Before-state recovery
`.awiline-dev/experiments/performance/awiline-20261027/` contains the original working-tree diff, source hashes and before/ copies of launch code. The user briefly paused; unfinished patches were saved under paused-work and restored out of the active tree. User then resumed, and the scoped changes below were completed. Do not restore paused partial patches over the finished implementation.

## Implemented
- `launcher/product.py`: stat/inode/ctime-based log snapshot reuse, launch-local observed evidence for recurring probes, immutable launch baseline for final diagnostics. Rotation, appends, same-size/restored-mtime writes and deferred evidence remain detected.
- `launcher/graphics_cache.py`, narrow `launcher/steam_environment.py` changes: stable per-AppID and validated DXVK/MoltenVK-identity cache under explicit prefix `C:\awiline-cache\dxvk\<appid>\<hash>`, separate per-run diagnostic logs. Owned, non-symlink directory handling. Existing launch-view markers remain compatible; no cache-file deletion.
- `run_game` in `launcher/steam_environment.py`: single outstanding background ownership scan after a launcher exits, so a live logging descendant cannot be stalled by ps/lsof on the pipe reader. Workers joined after scoped cleanup. Earlier health/output fixes preserved.
- `src/launcher/launch_plan.cpp`: native registered gameplay uses `WINEDEBUG=fixme-all`, keeping Wine ERR output and avoiding default routine FIXME messages. Diagnostic/unregistered paths unchanged.
- Tests: new `test_graphics_cache.py`, `test_game_lifecycle.py`; additions to product and C++ CLI tests.

## Verified so far
- C++ build and ctest PASS.
- Python80 Steam tests,10 cache tests,1 lifecycle test,44 product tests,25 library tests PASS.
- Synthetic immutable-log workload:240logs ×65536bytes ×8probes, three alternating-order trials. Before1920opens/125829120bytes each trial; after0opens/0content bytes. Median supervisor CPU367.298ms→32.547ms (~91.1% less). This is launcher overhead, not FPS.
- New real-child lifecycle test failed before fix (only15writes) and passed after: slow650ms ownership discovery no longer blocks live child output beyond200ms. This is a log-transport regression test, not game rendering.
- Actual native baseline/candidate runs: Duck Game, One-armed cook, TrackMania each started in original environment and stopped cleanly, zero owned processes left. FIXME lines suppressed, ERR retained. Details in `native-runtime-checks.json`.

## In progress
Bounded actual Fart Together two-run cache verification: `check_fart_cache.py`, shell session40312. It preserves graphics settings, uses the existing custom launcher, only records phases/cache path/files, discards raw game output, stops the test-started Steam session only if none preexisted. Do not run another game concurrently. Read its final report and verify zero owned game processes.

## Remaining before completion
1. Read actual Fart cache verification result; if Steam needs sign-in, hand that to user without accessing credentials.
2. Assemble final report with source changes, precise tests/versions, actual native output volumes and limitations.
3. Rebuild/sign app with existing Awiline Development identity after all game tests; verify strict signature. No keychain/security bypass if signing requires user presence.
4. PEAK original executable is missing; do not claim a new PEAK gameplay benchmark. Earlier marked PEAK evidence had93pipeline creations/3985.917ms summed compile time/max518.217ms during60s, but cannot prove causal frame stalls or infer displayed FPS.
5. Actual displayed-frame pacing, matched gameplay, multiplayer latency and native-ready events remain unverified. The3GiB managed RSS ceiling, forced generic Unity display arguments, and renderer migration need separate evidence before changing those policies. No resolution/quality/cap changes were made in this task.

## Current handoff — user chose TrackMania
- Final optimized app build completed successfully, strict signature verified. No pending signing prompt. All160Python tests and C++ctest passed.
- Fart actual two runs reached running, shared identical stable cache path. Cache file remains12-byte header (no useful entries proven). Game processes0after each; test-started Steam stopped. No FPS gain claimed.
- User chose TrackMania same track/replay. Helper prepared safe isolated replay harness under `trackmania-replay/`, APFS seed/baseline +separate UserData, original hashes/config preserved, no outgoing links.
- Root launched `harness.py start baseline`, shell session67763, initial gamePID55917. It writes numeric-only Present telemetry to baseline/numeric.csv; no automatic shutdown.
- User saw Select your profile, chose alibi, then replay action menu; chose View. User said 'вылетело с реплея', clarified **returned to menu**, not process crash. Process still alive, no new crash file; inherited LogCrash mtime is September and must NOT be attributed to current run. These menu/replay attempts have no start/end markers and must not be called gameplay measurements.
- User was asked to play ordinary solo A01-Race in this isolated copy to generate a fresh replay, and send 'старт' at movement and 'финиш' on completion. This reply is PENDING. On start run `harness.py mark baseline start`; on finish mark end and summary baseline. Keep menu intervals excluded; timestamps are approximate log receipt times, CPU Present is not displayed FPS.
- After scene-confirmed baseline, investigate one renderer scheduling parameter at a time in a fresh controlled candidate, with same replay/graphics, no promotion without repeatable benefit. Existing pinned Wine source supports per-process `WINE_D3D_CONFIG` (including csmt, VideoMemorySize); csmt is already enabled by default. Do not blindly apply flags or change resolution/quality.
- Existing Trackmania /bench is known broken; never use it as a valid benchmark. No Wine source patches made.
- A preserved PEAK managed copy has PEAK.exe/UnityPlayer.dll/PEAK_Data, although original Steam source path is missing. Could support separate authorized diagnostic work without restoring/deleting user installations; no PEAK gameplay test yet.

Important commands (from repo root):
```sh
python3 -B .awiline-dev/experiments/performance/awiline-20261027/trackmania-replay/harness.py mark baseline start
python3 -B .awiline-dev/experiments/performance/awiline-20261027/trackmania-replay/harness.py mark baseline end
python3 -B .awiline-dev/experiments/performance/awiline-20261027/trackmania-replay/harness.py summary baseline
python3 -B .awiline-dev/experiments/performance/awiline-20261027/trackmania-replay/harness.py stop baseline
```
Stop targets ONLY isolated baseline WINEPREFIX, never production TrackMania or shared Steam. Prefer leaving the current user-driven run intact until user finishes or requests stop/pause.

## Measurement caveat and current step
- Ordinary A01 baseline yielded958samples, marked43.3s wall /28.1s summedCPU Present, p50=30.132/p95=52.486/p99=64.582ms.
- Fresh replay pair staged from post-race baseline, identical replayfac971...+graphics configed046.... Candidate csmt=0: p50=25.021/p95=34.603/p99=37.356, marked31.2s. Control originalcsmt: p50=18.994/p95=24.648/p99=32.121, marked96s including40s frame gap. Do not compare whole windows as matched gameplay or claim FPS. Exploratory first10/15s each are saved; originalmode looked better; csmt=0 NOT promoted.
- Direct authored32-bit D3D9 capability probe in scratch clone: GetAvailableTextureMem default4294967295 bytes; process-local VideoMemorySize1024→1073741824,2048→2147483648. This may explain historical0MB report in a signed32-bit application, but application-cause unproven. No productionmemorybudget changes made.
- Memory1024 candidate retained original image config/replay; root intended15s via chat+clock tool but actual markers35.236s apart, zero samples inwindow. Invalid, not evidence of game crash or performance. Capture exited0, scratchprefix stopped.
- Local sample timing must run independently of model/tool latency: helper agent preparing Terminaloperator `measure` waits user's local Return, warmup2s+exact10s window, then summary; rootscripts don't auto-stop game. Fresh default-local/memory-1024-local clones based on samefreshreplay.
- All previous scratchgame processes were explicitly stopped. No production csmt/texturebudget tuning promoted. Optimized shared code/app remains signed and ready; no keychain prompt pending.


### Local timer follow-up
User confirmed completion of default-local panel measurement. Duration 10.64708 s, zero samples; adjacent logged CPU Present gap 17.385958 s. Invalid, no comparison or promotion. Suspect focus pause from clicking helper. Recompiled scratch MeasurementTimer with 8-second warmup to allow return to game, same 10-second window. Asked user to click back into TrackMania and verify continuous movement. default-local remains active (capture session 23124); memory-1024-local not started. Production code unchanged.
