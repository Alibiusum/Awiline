# Verified DEV Wine capabilities

The Steam session uses Wine 11.0 built with GnuTLS 3.8.13, nettle 3.10.2,
GMP 6.3.0, Vulkan and a separately compiled upstream Wine CoreAudio module.
The generic pointer patch here is the exact source diff used by the verified
runtime. Original Wine source was retained unchanged through a source overlay.
Its SHA-256 is eaa6e73b0e60482a1bbec617c6b19d93c7050bdd7a5ed7406bbb660d0afe9049.

Wine and modified Wine source: LGPL-2.1-or-later,
https://gitlab.winehq.org/wine/wine/-/tree/wine-11.0.
Public source-only input reference (MIT):
https://github.com/kiku-jw/peak-crossover-mouse-fix/tree/1846a710b91f976eaf27ee2fbe1ee5212bbd8e9f.
Repeated-call semantics also follow upstream Wine commit
71b686ce9fdce65416080c834a9103a743dc095c.
No vendor precompiled DLLs, CrossOver sources or Steam authentication patches
were used. The patch applies to user32/win32u APIs for Unity compatibility;
there is no game-name or AppID condition.

Sources/licenses for already used crypto libraries:
GnuTLS https://www.gnutls.org/ (LGPL-2.1-or-later),
nettle https://www.lysator.liu.se/~nisse/nettle/ (LGPL-3.0-or-later or GPL-2.0-or-later),
GMP https://gmplib.org/ (LGPL-3.0-or-later or GPL-2.0-or-later).
Steam itself and each Steamworks redistributable remain official Valve files.
The status bridge dynamically calls existing official client/API exports;
it does not redistribute the Steamworks SDK or request tickets/SteamIDs.

Runtime capability receipts attest hashes of the exact working modules and
record previously verified behavior. Unknown/mutated modules fail setup checks.
Public runtime acquisition/build packaging remains a separate follow-up.
