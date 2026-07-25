# A2 PE Smoke Test

## Status

**A2 = PASS.** A manual Terminal.app run outside the Codex sandbox verified that the Awiline Wine 11.0 baseline executes external Windows console binaries in both x86_64 (PE32+) and i386 (PE32) forms.

## Objective

Prove that the source-built Wine baseline can execute real external Windows PE binaries for both supported A2 target architectures.

## Build inputs and outputs

The source fixture is `/Users/alibi/Documents/Awiline/tests/pe-smoke/hello.c`.

| Target | Compiler | Produced architecture | Binary path | SHA-256 |
| --- | --- | --- | --- | --- |
| x86_64 | `x86_64-w64-mingw32-gcc` (GCC 16.1.0) | PE32+ x86-64 | `/Users/alibi/Documents/Awiline/.awiline-dev/build/pe-smoke/hello-x64.exe` | `e3d0255d9816f73eff0bf3c511b3746725caf52d95a5419b3ed1b042946ab37d` |
| i386 | `i686-w64-mingw32-gcc` (GCC 16.1.0) | PE32 Intel 80386 | `/Users/alibi/Documents/Awiline/.awiline-dev/build/pe-smoke/hello-x86.exe` | `65a4da63481eed662358712feab467f24269f74bdab5d064ee847f23bf955c63` |

## Verified external runtime result

The successful Terminal.app test used Wine `wine-11.0` with:

```sh
WINEPREFIX=/Users/alibi/Documents/Awiline/.awiline-dev/prefixes/pe-smoke-noaddons
WINEARCH=wow64
WINEDLLOVERRIDES="mscoree,mshtml="
```

The diagnostic prefix contained 885 regular files in `drive_c/windows/syswow64`. Its `ntdll.dll`, `kernel32.dll`, and `kernelbase.dll` were verified as PE32 Intel 80386 binaries.

The x64 executable returned:

```text
Hello from Awiline Windows PE!
Compile-time target: x86_64 / PE32+
```

The x86 executable returned:

```text
Hello from Awiline Windows PE!
Compile-time target: i386 / PE32
```

Both executables completed successfully.

## Reproducing the A2 smoke test

Run the following manually in Terminal.app, outside the Codex sandbox:

```sh
cd /Users/alibi/Documents/Awiline
./scripts/run-pe-smoke.sh
```

The runner uses the existing source-built Wine runtime, the verified `pe-smoke-noaddons` prefix, `WINEARCH=wow64`, and the diagnostic `WINEDLLOVERRIDES` setting above. It runs the x64 executable first and then the x86 executable, and prints PASS only if both exit successfully.

## Original failure and forensic finding

The original `pe-smoke` prefix had an empty SysWOW64 directory, so the i386 binary failed to load `kernel32.dll`.

Forensic tracing showed that Wineboot completed native setup work but did not reach its i386 `Wow64Install` pass. Native `DefaultInstall.NTamd64` blocked while registering `mscoree.dll`. That registration synchronously launched:

```text
C:\windows\system32\control.exe appwiz.cpl install_mono
```

The Wine Mono bootstrap helper did not return. Wineboot waits for native `DefaultInstall` to finish before launching `Wow64Install`; consequently the i386 SysWOW64 layer was not populated.

## Diagnostic workaround and open production work

Using `WINEDLLOVERRIDES="mscoree,mshtml="` for a fresh diagnostic prefix prevented the add-on bootstrap path from blocking initialization. Wineboot then completed `Wow64Install`, producing the verified 885-file SysWOW64 layer and allowing both smoke binaries to run.

This override is the currently proven A2 bootstrap workaround, **not** Awiline's final runtime solution. Production handling of Wine Mono, Wine Gecko, add-on installation, and offline or cached add-on packages remains unresolved.
