# Game compatibility

This is an evidence index, not a support promise. Historical observations below were reviewed during repository documentation work; no game was replayed in this review. A versioned game, runtime, bottle configuration, and host must be reproduced before extending a result.

## Status definitions

| Status | Required evidence |
| --- | --- |
| Playable | Human-confirmed gameplay and input in the recorded configuration; duration and missing subsystems still matter |
| In-game | A game scene rendered; practical playability not established |
| Launches | Visible application startup established, without gameplay evidence |
| Not working | The recorded configuration encounters a blocker |
| Untested | No adequate current result for the described configuration |

## Recorded results

| Game | Architecture | Graphics API | Launch status | Gameplay status | Required fixes | Known issues | Last recorded test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TrackMania Nations Forever | x86 PE32 | D3D9 through WineD3D/OpenGL | Confirmed | Playable | Official 2.11.26; Wine 11.0 FreeType build; explicit bottle | Audio unavailable in recorded build; longer sessions/network not certified | 2026-09-30; Wine executable digest prefix `b75003c2` |
| One-armed cook | x64 PE32+ (local file header checked) | D3D11 through DXVK/MoltenVK | Confirmed after repair | Playable in a scratch test | User-attributed graphics retry; DXVK-macOS 1.10.3-20230507-async; MoltenVK 1.4.2; visual approval | Baseline black world; baseline remained UNKNOWN; full session/multiplayer not certified | 2026-09-30; game version not recorded |
| Duck Game | x86 managed PE32 | D3D9/XNA dependency path; effective current renderer unverified | Failed in detailed July record; later playable-session mention | Untested on current configuration | Managed runtime/XNA resolution requires a complete new record | Native .NET and Mono failures in July; September reference does not document a complete fix | Detailed test 2026-07-27; indirect reference 2026-09-30 |
| PEAK | x64 | Recorded DXVK/MoltenVK repair | Steam integration unresolved in recorded test | Not working in recorded integration configuration | Official Steam session readiness still needs end-to-end verification | Historical report explicitly leaves menu/input/gameplay unverified | 2026-10-01 report; installed build 25585932 |

## Evidence and contradictions

- **TrackMania:** [bring-up and official installer result](compatibility/TRACKMANIA_NATIONS_FOREVER.md), then [controlled runtime revalidation](research/trackmania-b750-controlled-verification.md). The earlier negative observations in the bring-up report predate the successful FreeType runtime.
- **One-armed cook:** [user-attributed graphics repair](research/doctor-user-attributed-graphics-repair.md) records D3D11 feature level 11_0, user-confirmed 3D gameplay, promotion, and a subsequent ordinary launch. Deliberate cancellation is not a crash. This does not certify every installed OAC environment.
- **Duck Game:** [detailed failure record](compatibility/DUCK_GAME.md) and the later indirect reference in the graphics repair report disagree in scope. Preserve both; do not infer the missing reproduction recipe.
- **PEAK:** [official Steam research](research/OFFICIAL_STEAM_2026-10-01.md) is explicitly partial. [Later implemented Steam routes](architecture/OFFICIAL_STEAM.md) do not themselves prove gameplay.

Fart Together Demo and Find The Needle Demo appear in the local application's library. A library entry is not adequate compatibility evidence, so no test status is inferred from those cards.

## Synthetic validation is separate

[A2 PE smoke](A2_PE_SMOKE.md) records x86 and x64 console execution. [Wine runtime promotion](WINE_RUNTIME.md) records an x86 D3D9 fixture presenting 120 frames; the previous README also recorded both fixture architectures. These are historical bounded checks, not gameplay benchmarks or fresh results from this review.

For new reports, include game/build version, PE architecture, macOS/hardware, Wine build identity, prefix creation and fixes, graphics backend, launch result, scene/input/audio observations, test duration, and sanitized logs. Record unknowns explicitly and separate user confirmation from automated observations.
