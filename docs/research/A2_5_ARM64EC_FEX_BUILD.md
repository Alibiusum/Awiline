# A2.5B ARM64EC/FEX Build Feasibility

Verification date: 2026-07-26

## Evidence labels

- **FACT** — directly established by pinned source, version control, or a cited release.
- **OBSERVATION** — output produced by this experiment.
- **INFERENCE** — a bounded conclusion drawn from the facts and observations.
- **UNKNOWN** — not established by this build-only experiment.

## Objective

Determine whether the public FEX Wine/ARM64EC PE-side integration artifact can be built on this Apple Silicon Mac with a public ARM64EC toolchain, without source patches and without executing Wine, FEX, or the resulting PE file.

The source-defined target is `arm64ecfex`.

**SOURCE EVIDENCE:** FEX `Source/Windows/ARM64EC/CMakeLists.txt` creates `arm64ecfex` as a shared library from the ARM64EC module, assembly entry points, export definition, and `FEXCore_object`.

## Toolchain status

### Approved isolated toolchain

- Repository: [`bylaws/llvm-mingw`](https://github.com/bylaws/llvm-mingw)
- Release: [`20250920`](https://github.com/bylaws/llvm-mingw/releases/tag/20250920)
- Asset: `llvm-mingw-20250920-ucrt-macos-universal.tar.xz`
- Downloaded archive size: `118750648` bytes
- Expected SHA-256: `30681fa016b4a8a5dad4918193f5f4f99a01361b9f44810cf2337cf74fdbf81c`
- Observed SHA-256 before extraction: `30681fa016b4a8a5dad4918193f5f4f99a01361b9f44810cf2337cf74fdbf81c`
- Extraction root: `.awiline-dev/research/a2.5/toolchains/llvm-mingw-20250920-ucrt-macos-universal`
- Extracted size reported by `du`: `756832` KiB (`739M`)

**OBSERVATION:** The hash matched exactly before extraction.

### Verified components

| Component | Verified version/state |
|---|---|
| `arm64ec-w64-mingw32-clang` | Clang 21.1.0, LLVM commit `c5668510b7c8a1881d5764d6a67ff253523d21e9` |
| `arm64ec-w64-mingw32-clang++` | Clang 21.1.0, same LLVM commit |
| Target triple | `arm64ec-w64-windows-gnu` |
| `ld.lld` | LLD 21.1.0, same LLVM commit |
| `lld-link` | LLD 21.1.0, same LLVM commit |
| `arm64ec-w64-mingw32-ld` | LLD 21.1.0 GNU-compatible driver |
| `llvm-ar` | LLVM 21.1.0 |
| `llvm-dlltool` | Present; reports `arm64ec` in its target list |
| `llvm-windres` | Present, LLVM 21.1.0 |
| Host binaries | Universal Mach-O with native `arm64` and `x86_64` slices |

**OBSERVATION:** The ARM64EC sysroot exists at `arm64ec-w64-mingw32/`. Its headers resolve through `generic-w64-mingw32/include`, and its library directory contains ARM64EC `libc++.a`, `libc++abi.a`, and `libunwind.a`. Clang resolves compiler builtins to `lib/clang/21/lib/windows/libclang_rt.builtins-aarch64.a`.

**FACT:** No Homebrew package was installed. The approved archive was downloaded and extracted only under the Git-ignored research workspace. No global `PATH`, `CC`, `CXX`, shell profile, Xcode installation, or Command Line Tools installation was changed.

## Source revision

- Repository: [`FEX-Emu/FEX`](https://github.com/FEX-Emu/FEX)
- Commit: [`7a3fdefafba15c4856a6e1cbaf0cfdb236369515`](https://github.com/FEX-Emu/FEX/commit/7a3fdefafba15c4856a6e1cbaf0cfdb236369515)
- Source path: `.awiline-dev/research/a2.5/FEX`
- Source modifications: **NONE**

Only the pinned submodules required by this configuration were initialized:

| Submodule | Commit |
|---|---|
| `External/fmt` | `1be298e1bd68957e4cd352e1f676f00e07dcfb57` |
| `External/range-v3` | `ca1388fb9da8e69314dda222dc7b139ca84e092f` |
| `External/rpmalloc` | `1d85c246cd827ead6865f4f880d4fef53f2b1864` |
| `External/unordered_dense` | `3234af2c03549bc85656bfd3a86993bf1cd8aef1` |
| `External/xxhash` | `e626a72bc2321cd320e953a0ccf1584cad60f363` |
| `Source/Common/cpp-optparse` | `9f94388a339fcbb0bc95c17768eb786c85988f6e` |

Testing, graphics, profiling, Linux-runtime test-data, and unrelated submodules were not initialized.

## Build configuration

- Build directory: `.awiline-dev/research/a2.5/build-arm64ec`
- Generator: `Unix Makefiles`
- Make program: `/usr/bin/make`
- Build type: `Release`
- CMake: `/opt/homebrew/bin/cmake` 4.4.0
- Toolchain file: `Data/CMake/toolchain_mingw.cmake`
- MinGW triple requested from FEX: `arm64ec-w64-mingw32`
- Compiler's resolved target triple: `arm64ec-w64-windows-gnu`
- LTO: disabled
- Assertions: disabled
- Tests: disabled
- Thunks: disabled
- FEXConfig: disabled
- Tuning: `TUNE_ARCH=generic`, `TUNE_CPU=none`
- Installation: not invoked

The toolchain `bin` directory was prepended only to the environment of the configure and build commands:

```text
PATH=/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/toolchains/llvm-mingw-20250920-ucrt-macos-universal/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
```

Exact successful CMake invocation:

```bash
PATH="/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/toolchains/llvm-mingw-20250920-ucrt-macos-universal/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
/opt/homebrew/bin/cmake --fresh \
  -S /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-arm64ec \
  -G "Unix Makefiles" \
  -DCMAKE_MAKE_PROGRAM=/usr/bin/make \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_TOOLCHAIN_FILE=/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX/Data/CMake/toolchain_mingw.cmake \
  -DMINGW_TRIPLE=arm64ec-w64-mingw32 \
  -DCMAKE_INSTALL_PREFIX=/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/install-arm64ec \
  -DCMAKE_INSTALL_LIBDIR=lib/wine/aarch64-windows \
  -DCMAKE_DISABLE_FIND_PACKAGE_fmt=TRUE \
  -DENABLE_LTO=False \
  -DENABLE_ASSERTIONS=False \
  -DENABLE_JEMALLOC_GLIBC_ALLOC=False \
  -DENABLE_CCACHE=False \
  -DBUILD_TESTING=False \
  -DBUILD_THUNKS=False \
  -DBUILD_FEXCONFIG=False \
  -DTUNE_ARCH=generic \
  -DTUNE_CPU=none
```

`CMAKE_DISABLE_FIND_PACKAGE_fmt=TRUE` is a documented CMake dependency-selection control. It makes FEX use its pinned `External/fmt` fallback instead of an incompatible host package; it does not modify or disable FEX source functionality.

Exact build command:

```bash
PATH="/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/toolchains/llvm-mingw-20250920-ucrt-macos-universal/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
/opt/homebrew/bin/cmake \
  --build /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-arm64ec \
  --target arm64ecfex \
  --parallel 8
```

## Build result

**GREEN**

**OBSERVATION:** CMake configuration completed and generated build files.

**OBSERVATION:** The exact `arm64ecfex` target completed successfully:

```text
[100%] Linking CXX shared library ../../../Bin/libarm64ecfex.dll
[100%] Built target arm64ecfex
```

**OBSERVATION:** The build produced `libarm64ecfex.dll` plus the static/object dependencies required by that target. It did not produce or run `FEXInterpreter`, the native UnixLib, or a complete Linux FEX runtime.

Warnings retained from the build:

- CMake deprecation and build-type warnings from the pinned `range-v3` submodule.
- Unused-variable and pointer-sign warnings in FEX's bundled musl-derived CRT code.
- ARM64EC disallowed-register warnings involving `x23`, `x24`, and `x28` in `LongJump.cpp`, and `x23`/`w23` in `Module.S`.
- Clang reported `-static-libgcc` and `-static-libstdc++` as unused.
- LLD emitted two `LNK4217` warnings for locally defined imported symbols: `__p__environ` and `_chsize`.

These warnings did not prevent artifact production. A2.5B does not determine their runtime impact.

## First blocker if failed

There was no final build blocker.

The first configure attempt failed during CMake generation:

```text
IMPORTED_IMPLIB not set for imported target "fmt::fmt" configuration "RELEASE".
```

**OBSERVATION:** `fmt_DIR` had resolved to `/opt/homebrew/lib/cmake/fmt`. That host package defines `fmt::fmt` as a macOS shared library whose release location is `libfmt.12.1.0.dylib`; it has no Windows import library.

**FACT:** FEX uses `find_package(fmt QUIET)` and, when it is not found, adds its pinned `External/fmt` submodule.

**INFERENCE:** This was a host-versus-cross dependency-resolution conflict, not an ARM64EC ABI, linker, Darwin platform, JIT, page-size, or FEX source blocker.

The successful fresh configure disabled only the optional host `find_package(fmt)` lookup and selected FEX's existing bundled fallback. No source was patched.

## Artifact inspection if successful

### Identity

- Exact path: `.awiline-dev/research/a2.5/build-arm64ec/Bin/libarm64ecfex.dll`
- Filename: `libarm64ecfex.dll`
- Size: `5132288` bytes
- SHA-256: `b20d867c6566e93a28083bc46618fa81fa3b9cc2848f14e4aa66082b53f75923`
- LLVM format: `COFF-ARM64EC`
- LLVM architecture: `aarch64`
- Address size: 64-bit
- PE machine: `IMAGE_FILE_MACHINE_ARM64EC` (`0xA641`)
- PE optional-header magic: `PE32+` (`0x20B`)
- Characteristics include `IMAGE_FILE_DLL`

**OBSERVATION:** macOS `file` reports `PE32+ executable (DLL) (GUI) x86-64`. LLVM 21's ARM64EC-aware `llvm-readobj` reports the specific ARM64EC machine type and hybrid metadata, so the generic `file` label is not used as the architecture conclusion.

### ARM64EC metadata

The PE load configuration contains a nonzero `CHPEMetadataPointer` and parsed CHPE metadata:

- ARM64EC code range: `0x1000`–`0x1F0BE0`
- x64 code range: `0x1F1000`–`0x1F2110`
- ARM64X dispatch pointers and an auxiliary IAT are present.

This is direct static evidence that the artifact is ARM64EC/hybrid PE, not an ordinary x86-64 DLL.

### Sections

Nine sections were reported:

```text
.text
.hexpthk
.rdata
.buildid
.data
.pdata
.a64xrm
.tls
.reloc
```

### Exports

Twenty exports were reported:

```text
BTCpu64FlushInstructionCache
BTCpu64IsProcessorFeaturePresent
BTCpu64NotifyMemoryDirty
BTCpu64NotifyReadFile
BeginSimulation
DispatchJump
ExitToX64
FlushInstructionCacheHeavy
NotifyMapViewOfSection
NotifyMemoryAlloc
NotifyMemoryFree
NotifyMemoryProtect
NotifyUnmapViewOfSection
ProcessInit
ProcessTerm
ResetToConsistentState
RetToEntryThunk
ThreadInit
ThreadTerm
UpdateProcessorInformation
```

### Imports

- Imported libraries: one — `ntdll.dll`
- Imported symbols: 118

The imports include Wine/NT loader, virtual-memory, section-mapping, thread/context, synchronization, unwind, file-I/O, string, and math entry points. Representative integration-specific imports include:

```text
LdrGetProcedureAddress
NtAllocateVirtualMemory
NtFlushInstructionCache
NtGetContextThread
NtProtectVirtualMemory
ProcessPendingCrossProcessEmulatorWork
RtlIsEcCode
RtlLocateExtendedFeature
RtlRestoreContext
RtlVirtualUnwind
RtlWaitOnAddress
```

## Reproducibility information

The build is traceable to:

- FEX commit `7a3fdefafba15c4856a6e1cbaf0cfdb236369515`
- Six recorded pinned submodule commits
- llvm-mingw release `20250920`
- Toolchain archive SHA-256 `30681fa016b4a8a5dad4918193f5f4f99a01361b9f44810cf2337cf74fdbf81c`
- Clang/LLD 21.1.0 from LLVM commit `c5668510b7c8a1881d5764d6a67ff253523d21e9`
- Target triple `arm64ec-w64-windows-gnu`
- CMake 4.4.0 with Unix Makefiles
- The exact configure and target-build commands above
- Artifact SHA-256 `b20d867c6566e93a28083bc46618fa81fa3b9cc2848f14e4aa66082b53f75923`

The archive, extracted toolchain, cloned sources, initialized submodules, build tree, and PE artifact all remain under `.awiline-dev/` and are excluded from Git.

## What this result proves

**FACT:** Public FEX source at the pinned revision can compile and link its PE-side `arm64ecfex` target on this Apple Silicon Mac using the public, isolated llvm-mingw ARM64EC toolchain, without source patches.

**FACT:** The produced file is statically identifiable as an ARM64EC hybrid PE DLL and contains the expected Wine binary-translator exports and NT imports.

**INFERENCE:** The PE-side build/toolchain question posed by A2.5B is answered positively. Under the narrow milestone definition, A2.5B is GREEN.

## What this result does NOT prove

This result does not prove that:

- the artifact loads or initializes;
- FEX executes x86-64 Windows code on macOS;
- Wine ARM64EC is buildable or functional on macOS;
- a Darwin FEX UnixLib exists;
- Darwin JIT memory, `MAP_JIT`, W^X, signals, exceptions, page-size handling, `x18`, or TSO behavior works;
- the build warnings are harmless at runtime;
- Rosetta can be removed from Awiline;
- the artifact is production-ready.

**UNKNOWN:** Runtime compatibility between this PE DLL, an ARM64EC Wine build, and a future Darwin UnixLib remains untested.

No Wine, FEX runtime, Windows PE, or generated DLL was executed during A2.5B. No Wine prefix was created or modified.

## A2.5C recommendation

Perform one isolated, source-unmodified **Darwin UnixLib compile-feasibility probe** against FEX `Source/Windows/UnixLib`.

The experiment should:

1. use native Apple Clang in a new ignored research build directory;
2. configure/build only the host UnixLib target;
3. stop at the first fundamental Linux-to-Darwin build failure;
4. classify that failure without applying source patches;
5. not load either side into Wine or execute the PE artifact.

**INFERENCE:** With the PE-side artifact now proven buildable, the native host UnixLib is the smallest next build boundary that can distinguish packaging-only work from required Darwin platform implementation.
