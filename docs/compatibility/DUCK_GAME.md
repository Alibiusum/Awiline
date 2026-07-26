# Duck Game compatibility bring-up

Verification date: 2026-07-27

## Environment

Observed:

- Awiline repository: `/Users/alibi/Documents/Awiline`
- Awiline runtime: `wine-11.0`
- Runtime host side: x86_64 macOS through Rosetta 2
- Bottle: `duck-game-test`
- Prefix mode: `wow64`
- Bootstrap add-on policy: `disabled_during_bootstrap`
- Bottle state after the final experiment: `ready`
- Game: the user's legitimate Steam installation at
  `/Users/alibi/Library/Application Support/Steam/steamapps/common/Duck Game`
- Game executable:
  `/Users/alibi/Library/Application Support/Steam/steamapps/common/Duck Game/DuckGame.exe`

All Windows dependency experiments were confined to `duck-game-test`.
No game file was modified. The failed native-.NET bottle was preserved at
`.awiline-dev/backups/duck-game-test-native-dotnet-failed-20260727`; the
current `duck-game-test` bottle is the clean Wine Mono comparison.

## Initial failure

The initial Awiline launch exited with code 255 after:

```text
mscoree:parse_supported_runtime sku=L".NETFramework,Version=v4.6.1" not implemented
mscoree:CLRRuntimeInfo_GetRuntimeHost Wine Mono is not installed
```

This was expected. The bottle bootstrap disabled `mscoree` and `mshtml`
only during `wineboot` so that Wow64 initialization could complete. That
bootstrap override was not present during normal execution, and the
healthy Ready bottle did not contain a managed runtime.

## Dependencies discovered

Observed from the installed game:

- `DuckGame.exe` is a PE32 Intel 80386 managed GUI executable.
- `DuckGame.exe.config` requests CLR v4 with
  `.NETFramework,Version=v4.6.1`.
- Assembly metadata also contains
  `.NETFramework,Version=v4.5.2` and `v4.0.30319`.
- Managed references include `Microsoft.Xna.Framework` namespaces,
  `DGInput`, `DGSteam`, `NAudio`, and `NVorbis`.
- `DGInput.dll` and `DGSteam.dll` are managed mixed modules with native
  VC++ 2010-era imports, including `MSVCR100.dll` and `MSVCP100.dll`.
- Steam integration is present through `DGSteam.dll`, `steam_api.dll`,
  and `steam_appid.txt` for app ID 312530.
- The game ships local PE32 i386 copies of `D3DX9_41.dll`,
  `X3DAudio1_7.dll`, `xinput1_3.dll`, and `d3d9.dll`.
- The game also ships local `msvcp140.dll` and `vcruntime140.dll`.

Observed from the legitimate local Steam CommonRedist content and Steam
install scripts:

| Component | Local package | SHA-256 |
| --- | --- | --- |
| Microsoft .NET Framework 4.0 | `Steamworks Shared/_CommonRedist/DotNet/4.0/dotNetFx40_Full_x86_x64.exe` | `65e064258f2e418816b304f646ff9e87af101e4c9552ab064bb74d281c38659f` |
| Microsoft .NET Framework 4.5.2 | `Steamworks Shared/_CommonRedist/DotNet/4.5.2/NDP452-KB2901907-x86-x64-AllOS-ENU.exe` | `6c2c589132e830a185c5f40f82042bee3022e721a216680bd9b3995ba86f3781` |
| Microsoft XNA Framework 4.0 Refresh | `Steamworks Shared/_CommonRedist/XNA/4.0/xnafx40_redist.msi` | `e02a21a2abcd32fe64411704fca9b199844f13f22f9d5b60d4b7c912c7c88e15` |

Steam's shared-depot metadata lists .NET 4.0, .NET 4.5.2, XNA 4.0, and
the VC++ 2019 redistributable. No local Steam VC++ 2010 installer was
found in the inspected Duck Game/shared-redistributable paths.

## Managed runtime decision

The first evidence-based choice was Microsoft's native .NET Framework:
the Steam metadata explicitly installs .NET 4.0 and 4.5.2 before XNA,
and the game targets the CLR 4 family. Only the legitimate local Steam
packages were attempted.

The native path did not produce a usable runtime:

1. The .NET 4.5.2 bootstrapper was attempted before the Steam install
   order was established. It returned the low-byte exit code 194
   (Windows 3010) after an unsupported WUSA/MSU path, but it did not
   create a usable .NET 4.5.2 installation.
2. The .NET 4.0 installer partially installed the Client Profile, then
   its x86 and x64 custom actions repeatedly faulted with a divide by
   zero at `0x000000014000D0BC`.
3. A bounded retry reproduced the documented Winetricks compatibility
   steps: temporarily report Windows XP, use
   `WINEDLLOVERRIDES=fusion=b`, and prevent automatic debugger
   recursion. Both MSI engines stopped making progress after the same
   custom-action faults.
4. Selecting the installed native `mscoree.dll` advanced Duck Game into
   the Microsoft CLR, but Rosetta then reported:

   ```text
   rosetta error: unsupported privilege level: 4000
   ```

   `DuckGame.exe` remained present at 0% CPU with no further output. It
   was stopped through only the `duck-game-test` wineserver. No window
   was confirmed.

The failed native-.NET bottle was preserved instead of mixing another
managed runtime into it.

The fallback was Wine Mono 10.4.1, the exact version pinned by the local
Wine 11.0 source in `dlls/appwiz.cpl/addons.c`. The MSI came from the
official WineHQ distribution URL:

`https://dl.winehq.org/wine/wine-mono/10.4.1/wine-mono-10.4.1-x86.msi`

The file was 85,504,000 bytes and matched Wine 11.0's embedded SHA-256:

```text
071f4b2887e1c97a11d791ff3d65be9429eed6dec4c2708888bfd546ba358e23
```

Wine Mono installed into the fresh `duck-game-test` bottle with exit
code 0. Its x86 and x64 runtime files and the `Wine Mono Runtime` and
`Wine Mono Windows Support` 10.4.1 MSI registrations are present.

The next Awiline launch exited with code 3. A focused Mono trace showed
that Mono loaded its configuration and probed and loaded
`mscorlib.dll`, then crashed in native code before it loaded the game or
reported any XNA assembly failure:

```text
Native Crash Reporting
Got a UNKNOWN while executing native code. This usually indicates
a fatal error in the mono runtime or one of the native libraries
used by your application.
```

Therefore Wine Mono is installed and selected correctly, but it is not
a working Duck Game runtime on this baseline.

## XNA result

Microsoft XNA Framework Redistributable 4.0 Refresh was identified and
hash-verified in the legitimate local Steam CommonRedist content. It
was not installed.

The managed runtime did not reach successful application assembly
loading, so XNA never became the first failure. Installing it would not
address the current `mscorlib`-initialization crash.

## DirectX result

No DirectX component was installed or replaced. The game-local
`D3DX9_41.dll`, `X3DAudio1_7.dll`, `xinput1_3.dll`, and `d3d9.dll` were
left unchanged.

Duck Game did not reach graphics initialization, so its effective D3D9
load path remains unverified. Separately, the existing Awiline MVP
D3D9 regression still rendered and presented 120 frames through
WineD3D/OpenGL after this work.

## Steam result

Steam integration was not reached because both managed-runtime paths
failed first. `steam_api.dll`, `DGSteam.dll`, and `steam_appid.txt` were
not patched or replaced. No authentication or ownership check was
bypassed, and no Steam credential was accessed.

## Exact installation procedure

The following records the successful Wine Mono installation into the
fresh comparison bottle. It is an A4.1 diagnostic procedure, not a
productized dependency controller.

The one-time comparison reset preserved the failed native-.NET bottle
before Awiline created a replacement with the same bottle ID:

```sh
cd /Users/alibi/Documents/Awiline

mkdir -p .awiline-dev/backups
mv \
  .awiline-dev/state/bottles/duck-game-test \
  .awiline-dev/backups/duck-game-test-native-dotnet-failed-20260727

/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline \
  bottle create duck-game-test
```

The verified Wine Mono package was then cached and installed:

```sh
cd /Users/alibi/Documents/Awiline

mkdir -p .awiline-dev/cache/dependencies
curl -L --fail --show-error \
  --output .awiline-dev/cache/dependencies/wine-mono-10.4.1-x86.msi \
  https://dl.winehq.org/wine/wine-mono/10.4.1/wine-mono-10.4.1-x86.msi

shasum -a 256 \
  .awiline-dev/cache/dependencies/wine-mono-10.4.1-x86.msi

env -i \
  HOME=/Users/alibi \
  USER=alibi \
  LOGNAME=alibi \
  LANG=en_US.UTF-8 \
  PATH=/usr/bin:/bin:/usr/sbin:/sbin \
  WINEPREFIX=/Users/alibi/Documents/Awiline/.awiline-dev/state/bottles/duck-game-test/prefix \
  /Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-minimal/wine \
  msiexec /i \
  'Z:\Users\alibi\Documents\Awiline\.awiline-dev\cache\dependencies\wine-mono-10.4.1-x86.msi' \
  /quiet /norestart
```

The failed native-.NET experiment is intentionally not presented as an
installation recipe. Its temporary Windows-version and debugger
settings were restored before the bottle was preserved.

## Exact launch command

```sh
/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline run \
  --bottle duck-game-test \
  --cwd "/Users/alibi/Library/Application Support/Steam/steamapps/common/Duck Game" \
  "/Users/alibi/Library/Application Support/Steam/steamapps/common/Duck Game/DuckGame.exe"
```

## Current compatibility status

`DEPENDENCY_BLOCKED`

Observed:

- Wine Mono removes the original “Wine Mono is not installed” failure.
- The current launch exits with code 3 while Wine Mono initializes
  `mscorlib`, before game assembly loading.
- The process does not remain alive on the current Wine Mono path.
- No game window, menu, or gameplay was objectively confirmed.
- SysWOW64 contained 854 regular files immediately before and after the
  successful Wine Mono installation.
- The x64 and x86 `ntdll.dll`, `kernel32.dll`, and `kernelbase.dll`
  architectures and hashes remained unchanged.

## Remaining blocker

The immediate blocker is managed-runtime execution on the current
Wine 11.0 Rosetta baseline:

- Microsoft's CLR reaches a Rosetta unsupported-privilege failure.
- Wine Mono 10.4.1 crashes in native code during `mscorlib`
  initialization.

XNA, game graphics, audio, and Steam integration remain untested behind
that blocker. No conclusion about their compatibility should be drawn
from this milestone.
