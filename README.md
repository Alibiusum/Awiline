# Awiline

- Target: macOS on Apple Silicon
- Purpose: compatibility runtime for Windows games
- Current stage: experimental proof of concept
- Current milestone: CLI-managed Wine 11.0 bottles, verified to execute x64 and x86 Windows PE programs on Apple Silicon through Rosetta 2
- Graphical proof: the test-only x86 and x64 D3D9 smoke programs each completed 120 successful rendered/presented frames through Awiline
- This proof does not imply compatibility with arbitrary Windows games
- Bounded diagnostics: [`awiline doctor <exe>`](docs/DOCTOR.md), with isolated retries, common JSON evidence and a frozen benchmark harness
- New unregistered EXE launches use one bounded baseline without auto-repair; readiness stays `UNKNOWN` without an oracle. [Scope and verification](docs/research/AWILINE_AUTO_LAUNCH_AUDIT_2026-11-06.md).
- A digest-pinned built-in catalog can enable an exact data-only stdout oracle. The first profile covers only the repository hello fixture. [Catalog scope](docs/research/AWILINE_BUILTIN_PROFILES_2026-11-06.md).
