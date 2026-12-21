# Tester kit — 0.1.0-test2

User-facing sources:

- `INSTALL-RU.txt`: installation, Rosetta/Steam/demo flow and troubleshooting.
- `START-HERE.html`: the same instruction in a browser-readable document.
- `FEEDBACK-RU.txt`: short report form without passwords/account data.

Distribution artifact: `dist/testers/Awiline-0.1.0-test2-AppleSilicon.zip`.
It expands once into a folder containing `Awiline.app` and the three Russian
instruction/feedback files. The app is the runtime-corrected standalone 0.1.0 (1)
build, including CEF-helper restart and known-demo Vulkan selection. No account,
Steam client installation, game downloads or saves are bundled.

Requirements: Apple Silicon, macOS 26+, internet and the tester's Steam account.
Recommend 10 GB free working space. Existing runtime evidence is Apple M2/16 GB,
macOS 26.6.2; a separate clean Mac is still a tester acceptance step.

The artifact has local ad-hoc signatures and no Apple notarization. The user
instruction describes Apple's app-specific Open Anyway option only as a tester's
choice when trusting the source; it provides no global security-disable commands
and tells testers to stop on damage/malware messages or absent permission options.
Source: https://support.apple.com/102445

All component sources/notices remain in the signed application's Resources.
Component versions: Wine 11.0, CPython 3.13.18+20261208, Pillow 13.0.0, NumPy 2.5.5,
GnuTLS 3.8.13, nettle 3.10.2, GMP 6.3.0, FreeType 2.14.3, MoltenVK 1.4.2 and
DXVK 1.10.3-20230507-async. Game profile: Find The Needle Demo AppID 5165210,
build 26260645, Godot 4.7.2 custom build. DXVK async is not enabled for this title.

Package commands used: APFS `cp -cR` of the verified app, copy of the three source
instructions, `ditto -c -k --sequesterRsrc --keepParent` for the archive, then a
fresh `ditto -x -k` extraction, byte comparison of documents, strict deep codesign
verification and bundled Python `runtime-check`. `spctl --assess --type execute`
records the expected distribution-policy limitation separately from integrity.
The HTML was parsed to verify that it contains the entire TXT instruction.
Temporary extraction is removed after checking; original app/state are untouched.

`tester-kit-verification.json` records exact commands, versions, archive size/hash,
expected top-level files and remaining warnings. `SHA256SUMS.txt` sits next to the
archive for the sender. These are maintainer records; tester setup needs no terminal.

Final ZIP: 554176460 bytes; SHA-256 `a2bda7cb581075f77b73a8365e874945b149bb6cdb2a10facbe407bfe37412ea`.
Archive extraction, document equality, strict signature and embedded runtime-check
passed. Gatekeeper returned exit 3 (`rejected`), as expected without Developer ID
and notarization. No clean-Mac/Gatekeeper approval is claimed.

Test2 adds explicit Dock Quit handling and `-ifrunning` for the shutdown IPC
request, preventing that request from bootstrapping an already closed client.
The latest actual user Dock Quit and isolated no-client probe passed their
expected outcomes; the older intermittent recurrence is not conclusively
attributed. See ../verification/2026-12-17-steam-ifrunning/README.md.
The prior test1 ZIP remains available unchanged.
