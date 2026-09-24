# TrackMania Nations Forever compatibility

Verified on 2026-07-27. This record separates directly observed facts from
interpretation. No game file, Wine source file, deliberate prefix
configuration, or system setting was changed during the investigation.

## Environment

- Repository baseline: `b4614ace2d9185bf6069c18f41255042fea671db`
- Host: Apple M2, Apple Silicon
- macOS: 26.5.2, build 25F84
- Runtime: source-built Wine 11.0, x86_64 macOS side through Rosetta 2
- Prefix mode: new WoW64 (`i386,x86_64` PE layers)
- Bottle: `trackmania-test`
- Wine prefix:
  `/Users/alibi/Documents/Awiline/.awiline-dev/state/bottles/trackmania-test/prefix`
- Game directory:
  `/Users/alibi/Library/Application Support/Steam/steamapps/common/TrackMania Nations Forever`

The runtime is the intentionally minimal A1 build. Its configure command
disabled optional components including FreeType, Fontconfig, Vulkan, and the
configure-time OpenGL dependency. The runtime nevertheless exposes WineD3D's
macOS OpenGL path through `winemac.drv`, as proven by the DLL and WineD3D
traces below.

## Executable architecture

`TmForever.exe` and `TmForeverLauncher.exe` are both PE32 Intel 80386 GUI
executables.

`TmForever.exe` directly imports:

- `d3d9.dll` and `d3dx9_30.dll`
- `DINPUT8.dll`
- `WINMM.dll`
- `OpenAL32.dll`
- `binkw32.dll`
- the expected Win32 system libraries

`TmForeverLauncher.exe` also directly imports `d3d9.dll`,
`d3dx9_30.dll`, and `OpenAL32.dll`.

The game directory contains `OpenAL32.dll`, `ThumbGbx.dll`, `binkw32.dll`,
`d3dx9_30.dll`, and `wrap_oal.dll`. It contains no game-local `d3d9.dll`,
`d3d8.dll`, or `ddraw.dll`. Neither executable directly imports a separate
MSVC runtime DLL.

## Graphics path

A targeted `+loaddll` trace proved this path:

```text
TmForever.exe (native PE32)
  -> builtin syswow64 d3d9.dll
  -> builtin syswow64 wined3d.dll
  -> builtin syswow64 opengl32.dll
  -> builtin winemac.drv
  -> Apple OpenGL 4.1 Metal
```

The same process dynamically loaded builtin `DDRAW.DLL` later. The observed
renderer was `Apple M2`, vendor `Apple`, version `4.1 Metal - 90.5`, core
profile. No native `d3d9` override, DXVK, Vulkan, or game-local graphics
wrapper was active.

## Initial result

The original launch reached WineD3D and reported:

```text
wined3d_guess_card_vendor Received unrecognized GL_VENDOR "Apple".
Returning HW_VENDOR_NVIDIA.
```

It then reported `GL_INVALID_FRAMEBUFFER_OPERATION` from the initialization
`glClear` in `dlls/wined3d/context_gl.c`. Depending on diagnostic timing,
`TmForever.exe` subsequently exited with status 0, 5, or 6. A launcher run
either failed at the same WoW64 address described below or remained alive
without an objectively confirmed visible window until cancelled through
Awiline.

## First meaningful graphics failure

There are two distinct events:

1. The first graphics anomaly is an incomplete default OpenGL framebuffer
   during WineD3D context initialization.
2. The first fatal, reproducible failure is not an OpenGL error. It is an
   access violation in the Wine new-WoW64 32-to-64 Unix-call transition.

The fatal trace is exact:

```text
wine: Unhandled page fault on read access to 00004DC9
at address 7BC7123D
...
NtRaiseException Exception frame is not in stack limits
```

`wow64cpu.dll` was loaded at `0x7bc70000`, so the faulting instruction is RVA
`0x123d` in `unix_call_32to64`. Disassembly of the local, unmodified build
shows:

```text
7bc7123d: mov 0x4dc9(%rip),%edx
```

The instruction should read the `cs32_sel` global at module RVA `0x600c`.
Instead, the exception record says the attempted read address was the bare
displacement `0x4dc9`. Wine then could not dispatch the resulting 32-bit
exception because the exception frame was outside the 32-bit stack limits.

This same `0x7bc7123d` / `0x4dc9` failure was independently reproduced by
`TmForever.exe`, `TmForeverLauncher.exe`, and an intermittent run of
Awiline's x86 D3D9 control. Three unchanged runs of the simple x86 PE console
smoke succeeded in the TrackMania bottle, so basic PE32 execution and the
prefix's SysWOW64 population remain healthy.

## Framebuffer investigation

The traced TrackMania compatibility probe created a WineD3D device and
swapchain with these observed parameters:

| Parameter | Observed value |
| --- | --- |
| Selected WineD3D feature level | `WINED3D_FEATURE_LEVEL_7` |
| Desktop mode | 1470x956 at 60 Hz |
| Target client rectangle | 1464x924 |
| Front/back format | `WINED3DFMT_B8G8R8X8_UNORM` |
| Front/back size | 1470x956 |
| Multisample type / quality | 0 / 0 |
| Depth/stencil format | `WINED3DFMT_UNKNOWN` |
| OpenGL color format | `WINED3DFMT_B8G8R8A8_UNORM` |
| OpenGL pixel format | 21 |
| Auxiliary buffers | 0 |
| Swap-effect-copy flag | 0 |

WineD3D's format capability checks reported the relevant color formats as
valid FBO attachments. The error occurred after `glScissor` succeeded, when
`wined3d_context_gl_init()` unconditionally cleared color, depth, and stencil
for a new drawable. Source lines `context_gl.c:2239-2245` perform that clear.

`GL_INVALID_FRAMEBUFFER_OPERATION` proves that the framebuffer bound for that
clear was incomplete at that instant. Wine did not call
`glCheckFramebufferStatus()` at this site, so the exact OpenGL completeness
status and attachment-level reason were not recorded. The evidence points to
the newly created default drawable/window state, not to MSAA or a requested
depth/stencil attachment: both were absent.

Most importantly, WineD3D continued after the error, created its context,
dummy textures, and samplers, logged `All defaults now set up`, and cleanly
destroyed the probe device. A trace containing the same OpenGL error exited
0. The OpenGL error is therefore a non-fatal probe symptom in this
investigation, not the cause of the game exit.

## Configuration experiments

None were performed.

The generated graphics configuration is the binary GBX file
`/Users/alibi/Documents/TrackMania/Config/Default.SystemConfig.Gbx`. It was
read and hashed but not modified. Its fullscreen flag and final game device
parameters could not be decoded reliably from strings alone.

Changing window mode, resolution, depth/stencil, or MSAA was not justified:
the trace already used no MSAA and no depth/stencil, and the fatal event was
in `wow64cpu.dll`, below the game configuration layer. Steam originals and
the host-side configuration remained untouched.

## D3D9 smoke comparison

The existing x86 D3D9 smoke was run without source changes in the
`trackmania-test` bottle. It rendered and presented 120 frames successfully:

```text
PASS: D3D9 device rendered and presented 120 frames (i386 / PE32)
```

Its known parameters are:

| Parameter | Working smoke | TrackMania probe |
| --- | --- | --- |
| API level selected by WineD3D | 9.3 | 7 |
| Window mode | Windowed | Window-targeted probe; final game mode unknown |
| Backbuffer | 800x600, `B8G8R8X8` | 1470x956, `B8G8R8X8` |
| MSAA | None | None |
| Depth/stencil | None | None |
| OpenGL pixel format | 21 | 21 |
| Backbuffer render-target binding | Present | Absent in the traced probe |
| Initialization `glClear` error | Not observed | Observed, then setup continued |

The control demonstrates that WineD3D, the macOS OpenGL context, the common
backbuffer format, and actual presentation can work. It does not disprove the
WoW64 transition defect: an earlier unchanged control run failed at the same
`wow64cpu.dll + 0x123d` address, while the later controlled run passed.

## Wine source findings

Local Wine 11.0 source and the built PE image agree:

- `dlls/wow64cpu/cpu.c:237-274` implements `unix_call_32to64`.
- `cpu.c:257` reads `cs32_sel` with RIP-relative addressing.
- `cpu.c:302-352` builds far-jump thunks that switch a 32-bit caller to the
  64-bit Unix-call path.
- `dlls/wined3d/context_gl.c:2239-2245` performs the initialization clear and
  only reports its OpenGL error.
- `context_gl.c:419-449` can diagnose FBO status when explicitly called, but
  that helper is not called at the failing initialization clear.

The local upstream Wine 11.0 tree contains no Rosetta-specific path in
`dlls/wow64cpu/cpu.c`. As external corroboration rather than local proof,
public macOS Wine 11.0 packaging records list a separate downstream change
named `20760 (wow64cpu: rosetta2 thunks)` among the patches applied for
Apple-Silicon/Rosetta packages:
<https://github.com/Gcenx/macOS_Wine_builds/releases/tag/11.0>.
No downstream source or binary was copied into Awiline.

### Evidence-backed interpretation

The strongest hypothesis, with high confidence, is a Rosetta 2 incompatibility
with the upstream Wine 11.0 new-WoW64 far-jump/Unix-call thunk used by this
unpatched source build. The decisive evidence is the faulting RIP-relative
instruction reading its displacement as an absolute address, the subsequent
mixed-width exception-frame failure, reproduction across two TrackMania
executables and the x86 D3D control, and the existence of a separately named
Rosetta2 thunk change in public macOS Wine packaging.

This investigation does not claim knowledge of Rosetta's internal
implementation, and it does not claim that downstream change is automatically
appropriate for Awiline. Establishing or independently implementing a
Rosetta-safe thunk would require a separate Wine source milestone and tests.

## Workaround/fix if discovered

No verified configuration workaround or source fix was produced.

Suppressing the `GL_INVALID_FRAMEBUFFER_OPERATION` message would not address
the fatal WoW64 transition fault. No game-specific runtime rule, DLL override,
DirectX installation, or Wine patch was added.

## Current compatibility status

**D3D_DEVICE_CREATED**

Objectively verified:

- the PE32 process starts;
- builtin D3D9, WineD3D, OpenGL32, and winemac load;
- Apple OpenGL is initialized;
- the TrackMania compatibility probe creates a WineD3D device, swapchain, and
  OpenGL context;
- simple x86 PE and a complete x86 D3D9 presentation control can pass in the
  same bottle.

No visible window, splash, menu, race render, or playability state was
objectively confirmed. Process lifetime alone is not treated as visual
success.

## Remaining blocker

The current unpatched upstream Wine 11.0 x86_64-through-Rosetta runtime can
fault in `wow64cpu!unix_call_32to64` during PE32 workloads that cross into
64-bit Unix libraries. TrackMania reaches this blocker before a stable visible
game state. The minimal Wine build also lacks optional font support and logs
`Unable to find a valid console font` when WineDbg starts, but that occurs
after the primary thunk fault and is not identified as its cause.

## Exact reproduction command

```sh
/Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-mvp/awiline run \
  --bottle trackmania-test \
  --cwd "/Users/alibi/Library/Application Support/Steam/steamapps/common/TrackMania Nations Forever" \
  "/Users/alibi/Library/Application Support/Steam/steamapps/common/TrackMania Nations Forever/TmForever.exe"
```

Use `Ctrl+C` if WineDbg or the launcher remains alive. Awiline's managed
cancellation scopes cleanup to the `trackmania-test` run and prefix.

## A4.3c experimental Rosetta2 thunk runtime

Verified on 2026-08-17. This experiment did not change the existing
`wine-11.0-rosetta-baseline` runtime, its Wine 11.0 source tree, or the
`trackmania-test` bottle.

The experiment applied one public downstream change to a separate copy of
the upstream Wine 11.0 source:

- Gcenx change 20760, preserved as commit
  [`f08bfbc61cd546ceb11163fd7b1fb814cbd70f11`](https://github.com/realmaitreal/CheeseWine/commit/f08bfbc61cd546ceb11163fd7b1fb814cbd70f11),
  `wow64cpu: CW HACK 20760` (`wow64cpu: rosetta2 thunks` in the macOS Wine
  11.0 patch list).

The commit changes only `dlls/wow64cpu/cpu.c`. It applied cleanly to the
upstream Wine 11.0 source and required no prerequisite source patches. The
patched source file SHA-256 is
`9c1ecacf5149ad5cd0d556e5a5da75147adc9d58e9cc6a37b5037cf127ff4b90`.

The separate source, build, and prefix were:

```text
.awiline-dev/sources/wine-11.0-rosetta-patched-experimental
.awiline-dev/build/wine-11.0-rosetta-patched-experimental
.awiline-dev/prefixes/a4.3c-rosetta-patched-experimental
```

The built runtime reports `wine-11.0`. Its installed experimental
`system32/wow64cpu.dll` exactly matches the build artifact at SHA-256
`40911263054d7fc36897278f3e97f8d32ad18f6b0528e07d7ec4cb129b351011`.

### Ten-run x86 D3D9 result

The unchanged PE32 D3D9 smoke was run ten times sequentially with
`--auto-test`. Every run exited 0 and reported:

```text
PASS: D3D9 device rendered and presented 120 frames (i386 / PE32)
```

| Run | Exit | Result |
| ---: | ---: | --- |
| 1 | 0 | PASS, 120 frames |
| 2 | 0 | PASS, 120 frames |
| 3 | 0 | PASS, 120 frames |
| 4 | 0 | PASS, 120 frames |
| 5 | 0 | PASS, 120 frames |
| 6 | 0 | PASS, 120 frames |
| 7 | 0 | PASS, 120 frames |
| 8 | 0 | PASS, 120 frames |
| 9 | 0 | PASS, 120 frames |
| 10 | 0 | PASS, 120 frames |

The former `wow64cpu!unix_call_32to64`, `0x7bc7123d` / `0x4dc9`, and invalid
exception-frame signatures were absent from these runs.

### TrackMania result

`TmForever.exe` was then launched directly through the same experimental
runtime and prefix. The former Rosetta thunk fault was not observed. The
trace proved creation of the WineD3D device, swapchain, and OpenGL context,
followed by `All defaults now set up`. The already documented non-fatal
`GL_INVALID_FRAMEBUFFER_OPERATION` initialization warning remained. The game
then uninitialized the device, destroyed the swapchain, and exited 0.

TrackMania therefore did **not** objectively advance beyond the previously
established `D3D_DEVICE_CREATED` compatibility stage: no stable visible
window, splash, menu, race render, or playability state was confirmed. The
downstream thunk change is retained only as an experimental runtime result,
not adopted as the Awiline baseline.

## A4.3d default-framebuffer investigation

Verified on 2026-08-17 with targeted WineD3D, DirectDraw, and window traces.
The Rosetta2 thunk path was not investigated or regression-tested in this
milestone.

An isolated diagnostic Wine build called
`.awiline-dev/build/wine-11.0-rosetta-patched-fbo-debug` added a single
`glCheckFramebufferStatus(GL_FRAMEBUFFER)` immediately before the
initialization `glClear`. It was not adopted as an Awiline runtime.

### Exact device comparison

| Parameter | Working Awiline smoke | TrackMania probe |
| --- | --- | --- |
| API owner | D3D9 | DirectDraw / legacy D3D7 |
| Device focus window | Valid visible smoke window | `NULL` |
| Device flags | `0x20` | `0` |
| Surface alignment | 4 | 8 |
| Selected feature level | 9.3 | 7 |
| Feature-level candidates | 7 | 3 |
| Cooperative level | Not applicable | `DDSCL_NORMAL`, window `NULL` |
| Target window | Visible 800x600 client window | Wine-created hidden `WS_DISABLED` window |
| Client rectangle | 800x600 | 1464x924 in the captured WineD3D trace |
| Front/back-buffer size | 800x600 | 1470x956 desktop mode |
| Back-buffer format | `B8G8R8X8_UNORM` | `B8G8R8X8_UNORM` |
| Back-buffer bind flags | `WINED3D_BIND_RENDER_TARGET` | 0 |
| Multisample type / quality | 0 / 0 | 0 / 0 |
| Depth/stencil format | Unknown / none | Unknown / none |
| Swap effect | Discard | Discard |
| OpenGL color format | `B8G8R8A8_UNORM` | `B8G8R8A8_UNORM` |
| OpenGL pixel format | 21 | 21 |
| FBO status before `glClear` | `GL_FRAMEBUFFER_COMPLETE` | `GL_FRAMEBUFFER_UNDEFINED` (`0x8219`) |

The TrackMania trace showed the source of the legacy device unambiguously:

```text
ddraw7_SetCooperativeLevel ... window 00000000, flags 0x8
DDRAW_dump_cooperativelevel - DDSCL_NORMAL
No window for the Direct3DDevice, created hidden window ...
FBO status GL_FRAMEBUFFER_UNDEFINED (0x8219)
FBO 0 is incomplete
GL_INVALID_FRAMEBUFFER_OPERATION ... from glClear
```

Wine 11.0's `dlls/ddraw/ddraw.c:ddraw_attach_d3d_device()` creates that
hidden window when the application supplies no cooperative-level window.
WineD3D then creates an OpenGL context for it and
`dlls/wined3d/context_gl.c:wined3d_context_gl_init()` clears default FBO 0
unconditionally. On macOS the hidden window has no host drawable, so OpenGL
defines the default framebuffer as `GL_FRAMEBUFFER_UNDEFINED`.

### Controlled reproduction

The test-only D3D9 smoke was changed temporarily so that its existing window
was not shown before `IDirect3D9::CreateDevice`. No D3D format, size, feature
level, multisample, depth/stencil, or bind parameter was changed. That single
visibility change reproduced the exact status and error:

```text
FBO status GL_FRAMEBUFFER_UNDEFINED (0x8219)
FBO 0 is incomplete
GL_INVALID_FRAMEBUFFER_OPERATION ... from glClear
```

The hidden smoke nevertheless rendered and presented all 120 frames and
exited 0. This proves the initialization error is non-fatal by itself. The
temporary smoke change was reverted after the experiment.

### Workaround result

A Wine virtual desktop at 1470x956 did not help: TrackMania still passed a
`NULL` DirectDraw cooperative-level window, Wine created a separate hidden
window, and FBO 0 remained undefined. Final game window mode, resolution,
back-buffer size, and multisample settings occur after this probe and cannot
change that first hidden-window state, so they were not cycled.

As a test-only Wine experiment, the internally created DirectDraw window was
shown without activation only while its swapchain/context was created, then
hidden again. The same TrackMania probe then reported
`GL_FRAMEBUFFER_COMPLETE`, and the initialization `glClear` produced no
OpenGL error.

TrackMania's subsequent behavior was unchanged: it destroyed the probe
device, created the same `TrackMania Nations Forever Network check` dialog,
and exited 0 without a confirmed game window or menu. The framebuffer error
is therefore a Wine hidden-drawable initialization defect and log symptom,
not the remaining TrackMania compatibility blocker. There is no verified
TrackMania configuration workaround for it, and the test-only Wine change
was not adopted.

## 2026-09-24: playable official installation

The earlier conclusion above describes the old Steam installation and old
runtime. The official Nadeo 2.11.26 installer was installed in the isolated
`trackmania-official` Awiline bottle. Its `TmForever.exe` reached the main
menu, loaded A01-Race, accepted driving input, and saved a 0:45.21 personal
record. A cold launch through the Awiline CLI reached another playable race
and exited normally. The SwiftUI Awiline Launch button also started the game
after macOS was granted access to Documents, where this development checkout
and bottle reside.

The effective configuration is `wine-11.0-freetype` with Wine 11.0, FreeType
2.14.3, Rosetta, `WINEDLLOVERRIDES=mscoree,mshtml=`, and the explicit
`trackmania-official` prefix. The game loads Wine's D3D9 and WineD3D DLLs;
WineD3D renders through Apple OpenGL. D9VK, MoltenVK, and x87sidecar are
absent from this working launch. The prior hidden-window FBO initialization
error can still appear in logs, but it does not prevent this game from
rendering and racing.

The old Wine build omitted FreeType. Both the old Steam EXE and the official
2.11.26 EXE crashed at `gdi32!ScriptString_pSize` with a null glyph/script
cache in that build. The isolated build enabled FreeType, and the same
official EXE then reached gameplay. This points to missing FreeType in the
runtime as the practical blocker; no Wine source patch for that GDI crash was
needed.

For this machine, run `scripts/trackmania-preflight.sh` before the pitch. It
checks the app, the isolated runtime and bottle, and the known working game
binary. The game files, bottle, and runtime are local ignored development
artifacts; the app bundle alone is not a portable TrackMania package. This
Wine build has no audio driver (`--without-coreaudio`), so sound remains an
unresolved limitation. The FreeType 2.14.3 dylib came from the
[`vakesz/TrackMania-MacOS` v0.3.0 reference runtime](https://github.com/vakesz/TrackMania-MacOS/releases/tag/v0.3.0)
(SHA-256 `fe0618fe0d59ce62c8c096d0edba1c6c7a9530a28802cb583df9798e87fa5d43`).
Its matching headers came from the [official FreeType 2.14.3 source archive](https://downloads.sourceforge.net/project/freetype/freetype2/2.14.3/freetype-2.14.3.tar.xz)
(SHA-256 `36bc4f1cc413335368ee656c42afca65c5a3987e8768cc28cf11ba775e785a5f`).
FreeType offers the FTL or GPLv2+ license; both texts are in the source
archive. Wine is LGPL-2.1-or-later. The proprietary TrackMania game files
are not committed to this repository.
