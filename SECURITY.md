# Security policy

Awiline is experimental and has no supported release series or guaranteed response schedule. Treat all current code as development software.

## Reporting a vulnerability

Use the repository's GitHub Security tab to check whether private vulnerability reporting is available. If available, submit the report privately there. If unavailable, open a minimal issue requesting a private contact channel without exploit details, credentials, game data, or personal logs. Do not post sensitive evidence publicly.

Describe the affected revision, macOS/runtime versions, impact, and minimal reproduction. Sanitize paths, account identifiers, tokens, environment dumps, and screenshots before sharing.

## Trust boundaries

Wine prefixes isolate configuration; they do not sandbox untrusted executables from host files and networking. Only run software you trust. Doctor may execute an application and copy its self-contained folder into a diagnostic environment. Reports and dependency inventories can retain local paths.

Provider downloads are validated against pinned metadata and retained provenance; this is not a general guarantee that arbitrary software is safe. Development code signing does not establish notarization or a self-contained trust boundary. Never disable SIP, Gatekeeper, or other macOS security controls to use Awiline.
