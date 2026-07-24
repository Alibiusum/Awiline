# Awiline Engineering Rules

Awiline is a macOS compatibility product intended to run Windows games on Apple Silicon.

## Engineering principles

- Make minimal and reversible changes.
- Do not redesign product architecture unless explicitly instructed.
- Do not claim success without runtime verification.
- Never use proprietary CrossOver source code.
- Do not modify unrelated files or user data.
- Never disable SIP, Gatekeeper, or other macOS security mechanisms.
- Never use `curl | sh` or equivalent remote-script execution.
- Do not use `sudo` unless the user explicitly approves that exact operation.

## Wine

- Never use the default `~/.wine` prefix for Awiline development.
- Every Awiline prefix must have an explicit `WINEPREFIX`.
- Do not modify Wine source unless a source-level problem has been demonstrated.
- Prefer configuration fixes before source patches.

## Third-party software

- Do not add a dependency without recording its source and license.
- Do not copy components from an existing CrossOver, Porting Kit, or Wineskin installation into Awiline.

## Verification

Before reporting completion:

1. Verify the relevant command actually ran.
2. Verify expected files exist.
3. Verify no unintended files were created.
4. Report exact versions used.
5. Report commands executed.
6. Report all remaining warnings or failures.
