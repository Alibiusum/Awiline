# A2.5C Darwin FEX Wine-Backend Compile Spike

Verification date: 2026-07-26

## Evidence labels

- **FACT** — directly established by source, version control, or static artifact inspection.
- **OBSERVATION** — output produced by the A2.5C compile experiment.
- **INFERENCE** — a bounded conclusion drawn from facts and observations.
- **UNKNOWN** — not established by this compile/link-only milestone.

## Executive conclusion

Classification: **YELLOW**

- **C1 = FAIL**
- **C2 = PASS**

**FACT:** The native dependency graph is narrower than the conceptual graph in the milestone prompt. FEXCore and the translation/JIT implementation are statically embedded in the Windows-targeted ARM64EC PE DLL built in A2.5B. They are not linked into a native Mach-O library for Wine mode.

**FACT:** The only separate native host component directly requested by the current FEX Wine interface is `libarm64ecfex.so`, built from `Source/Windows/UnixLib`. It supplies six host-service callbacks and does not link FEXCore.

**OBSERVATION:** The standalone native `FEXCore` target did not compile for Darwin. After three small portability changes, compilation exposed a cluster of Linux-only allocator, huge-page, signal-syscall, filesystem, and futex dependencies.

**OBSERVATION:** The actual Wine UnixLib target, `arm64ecfex_unixlib`, compiled and linked for Darwin arm64 after a small UnixLib-specific patch. The result is a Mach-O arm64 dynamic library exporting `__wine_unix_call_funcs`.

**INFERENCE:** The native library needed by the current Wine mode is build-portable with a small patch, but execution is not ready. JIT/W^X policy, the Apple-reserved `x18` boundary, and 4 KiB Windows/FEX protection behavior over 16 KiB host pages remain runtime questions. This justifies the selected classification even though C2 passes.

No Wine, FEX runtime, PE file, or generated library was executed.

## Native dependency graph

The source-defined Wine path is:

```text
Wine ntdll ARM64EC loader
        |
        v
libarm64ecfex.dll
  COFF-ARM64EC PE
  Source/Windows/ARM64EC/Module.cpp + Module.S
        |
        +-- FEXCore_object
        |     translation frontend
        |     IR and register allocation
        |     AArch64 JIT
        |     AVX-on-128-bit-ARM path
        |
        +-- FEXCore_Base
        +-- Common / CommonTools
        +-- CommonWindows / CommonWindowsRuntime
        |
        |  NtQueryVirtualMemory(
        |    MemoryWineLoadUnixLibByName,
        |    "libarm64ecfex")
        v
Wine native UnixLib loader / dlopen
        |
        v
libarm64ecfex.so
  Mach-O arm64
  Source/Windows/UnixLib/FEXUnixLib.cpp
        |
        +-- hardware-TSO request
        +-- unaligned-atomic request
        +-- madvise/THP hint
        +-- VMA naming hint
        +-- POSIX shared-memory statistics mapping
        +-- POSIX shared-memory cleanup
        |
        v
Darwin libc++ and libSystem
```

Source evidence:

- `Source/Windows/ARM64EC/CMakeLists.txt` places `$<TARGET_OBJECTS:FEXCore_object>` directly into `arm64ecfex`.
- `Source/Windows/ARM64EC/Module.cpp:603` calls `FEX::Windows::UnixLib::Init`.
- `Source/Windows/Common/FEXUnixLib.cpp:89-134` asks Wine to load the native library by name and obtains the Unix call dispatcher.
- `Source/Windows/UnixLib/CMakeLists.txt` builds `arm64ecfex_unixlib` only from `FEXUnixLib.cpp`.
- The final Mach-O dependency list contains only `/usr/lib/libc++.1.dylib` and `/usr/lib/libSystem.B.dylib`.

**FACT:** There is no native Mach-O FEXCore edge between `libarm64ecfex.so` and the JIT. C1 intentionally probes a broader native-FEX build boundary; it is not a missing link in the actual Wine target graph.

## Components excluded from Wine mode

The following ordinary FEX components are not dependencies of the minimal ARM64EC Wine path:

- `FEXInterpreter`
- `LinuxEmulation`
- the x86 Linux syscall layer
- the ELF loader and VDSO emulation
- RootFS discovery and management
- `FEXServer`
- binfmt integration
- `FEXBash`
- Linux process launch and `/proc` process modeling
- Linux graphics thunk libraries
- Vulkan and OpenGL thunk targets
- `FEXConfig`
- `FEXRootFSFetcher`
- `FEXOfflineCompiler`
- test harnesses and test-data submodules

**FACT:** The PE module uses Windows allocator hooks, NT virtual-memory calls, a dummy syscall handler, a dummy signal delegator, and Wine/Windows exception callbacks instead of the normal Linux frontend.

**FACT:** Thunks were disabled for the experiment. Their glibc allocator requirement is not part of the minimal Wine backend.

## C1 result

### Gate definition

C1 attempted the source-defined native `FEXCore` static-library target using Apple Clang for arm64 Mach-O:

```text
FEXCore
  -> FEXCore_object
  -> FEXCore_Base
  -> bundled fmt, xxHash, unordered_dense, SoftFloat, cephes, rpmalloc
```

This is a deliberate compile probe. The dependency graph above establishes that a native Mach-O FEXCore is not loaded by the current Wine mode.

### Environment

- Compiler: `/usr/bin/clang++`
- Version: Apple clang 21.0.0 (`clang-2100.1.1.101`)
- Compiler target: `arm64-apple-darwin25.5.0`
- CMake: `/opt/homebrew/bin/cmake` 4.4.0
- Generator: `Unix Makefiles`
- Make: `/usr/bin/make`
- Build directory: `.awiline-dev/research/a2.5/build-darwin-c1`
- Requested architecture: `arm64`
- Build type: `Release`

### Exact configuration

```bash
/opt/homebrew/bin/cmake --fresh \
  -S /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-darwin-c1 \
  -G "Unix Makefiles" \
  -DCMAKE_MAKE_PROGRAM=/usr/bin/make \
  -DCMAKE_C_COMPILER=/usr/bin/clang \
  -DCMAKE_CXX_COMPILER=/usr/bin/clang++ \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DBUILD_TESTING=OFF \
  -DBUILD_FEXCONFIG=OFF \
  -DBUILD_THUNKS=OFF \
  -DENABLE_LTO=OFF \
  -DENABLE_ASSERTIONS=OFF \
  -DENABLE_JEMALLOC_GLIBC_ALLOC=OFF \
  -DENABLE_FEX_ALLOCATOR=ON \
  -DENABLE_CCACHE=OFF \
  -DENABLE_GDB_SYMBOLS=OFF \
  -DENABLE_OFFLINE_TELEMETRY=OFF \
  -DTUNE_ARCH=generic \
  -DTUNE_CPU=none \
  -DCMAKE_DISABLE_FIND_PACKAGE_fmt=TRUE \
  -DCMAKE_DISABLE_FIND_PACKAGE_range-v3=TRUE \
  -DCMAKE_DISABLE_FIND_PACKAGE_unordered_dense=TRUE
```

### Exact target command

```bash
/opt/homebrew/bin/cmake \
  --build /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-darwin-c1 \
  --target FEXCore \
  --parallel 8
```

### Failure chronology

1. **Unmodified source — BUILD_SYSTEM**

   Configuration stopped at `CMakeLists.txt:65`:

   ```text
   Unsupported system type Darwin. FEX only supports Linux and Windows.
   ```

2. **After allowing Darwin — OTHER**

   Configuration succeeded, then `FEXCore_Base` failed because glibc's header was selected unconditionally:

   ```text
   fatal error: 'malloc.h' file not found
   ```

3. **After selecting the macOS allocator header**

   Compilation exposed multiple independent Linux platform dependencies:

   ```text
   use of undeclared identifier 'MADV_HUGEPAGE'
   use of undeclared identifier 'MADV_NOHUGEPAGE'
   fatal error: 'sys/prctl.h' file not found
   use of undeclared identifier 'SYS_rt_sigprocmask'
   fatal error: 'syscall.h' file not found
   fatal error: 'linux/limits.h' file not found
   ```

4. **Independent AVX-on-128-bit-ARM translation-unit probe**

   The generated Apple arm64 compile command for `OpcodeDispatcher/AVX_128.cpp` was attempted directly. It did not reach AVX implementation diagnostics because shared core headers first failed on:

   ```text
   MADV_HUGEPAGE / MADV_NOHUGEPAGE
   SYS_rt_sigprocmask
   linux/futex.h
   ```

**OBSERVATION:** The complete C1 target does not compile.

**FACT:** A2.5B already compiled the same `AVX_128.cpp` implementation as part of the ARM64EC PE target. This A2.5C failure is a native-Darwin platform-header failure, not evidence that the AVX128 algorithm is incompatible with Apple Silicon.

**INFERENCE:** Continuing C1 would require at least allocator/VM, signal masking, futex-style threading, host syscall, filesystem, JIT-memory, and register-policy backends. That is outside the native component chain required by the current Wine mode and meets the milestone's stop condition for broad platform-port expansion.

## C2 result

### Gate definition

C2 attempted the actual native Wine bridge target defined by FEX:

```text
arm64ecfex_unixlib
  -> Source/Windows/UnixLib/FEXUnixLib.cpp
  -> libarm64ecfex.so
```

It does not link FEXCore.

### Exact configuration

```bash
/opt/homebrew/bin/cmake --fresh \
  -S /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX/Source/Windows/UnixLib \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-darwin-c2 \
  -G "Unix Makefiles" \
  -DCMAKE_MAKE_PROGRAM=/usr/bin/make \
  -DCMAKE_CXX_COMPILER=/usr/bin/clang++ \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES=arm64
```

### Exact target command

```bash
/opt/homebrew/bin/cmake \
  --build /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-darwin-c2 \
  --target arm64ecfex_unixlib \
  --clean-first \
  --parallel 8
```

### Failure chronology

1. **Unmodified source — UNIXLIB**

   ```text
   fatal error: 'sys/prctl.h' file not found
   ```

2. **After explicit Darwin service semantics**

   Compilation reached the shared-memory path and found one additional diagnostic VMA-name call:

   ```text
   use of undeclared identifier 'PR_SET_VMA'
   use of undeclared identifier 'PR_SET_VMA_ANON_NAME'
   ```

3. **After guarding the diagnostic-only VMA name**

   The target linked, but the standalone subproject had not selected FEX's C++20 standard. Apple Clang accepted message-less `static_assert` as an extension and emitted six warnings.

4. **After making C++20 explicit**

   A fresh configuration and clean target build completed without diagnostics:

   ```text
   [50%] Building CXX object CMakeFiles/arm64ecfex_unixlib.dir/FEXUnixLib.cpp.o
   [100%] Linking CXX shared library libarm64ecfex.so
   [100%] Built target arm64ecfex_unixlib
   ```

### Artifact

- Path: `.awiline-dev/research/a2.5/build-darwin-c2/libarm64ecfex.so`
- Size: `34800` bytes
- SHA-256: `1f1f03c155533c5a11772788df36c26318a2b747e32a10e813cc1d1c96603291`
- Format: Mach-O 64-bit dynamically linked shared library
- Architecture: arm64
- Mach-O file type: `MH_DYLIB`
- Install name: `@rpath/libarm64ecfex.so`
- Linked libraries:
  - `/usr/lib/libc++.1.dylib`
  - `/usr/lib/libSystem.B.dylib`
- Exported C symbol: `__wine_unix_call_funcs`
- Export table entries: six, matching `FEXUnixLibFunctions::MAX`

**OBSERVATION:** C2 compiles and links.

**UNKNOWN:** The library was not loaded, and none of its handlers was invoked. Its Wine loader compatibility and runtime behavior are untested.

## Darwin patches required

All source changes are confined to the ignored research clone on branch `codex/a2.5c-darwin-compile`, based on FEX commit `7a3fdefafba15c4856a6e1cbaf0cfdb236369515`.

| File | Lines/concept | Reason | Category | Gate | Semantics | Confidence |
|---|---|---|---|---|---|---|
| `CMakeLists.txt` | Add Darwin to the platform allow-list | Reach native target generation | BUILD_SYSTEM | C1 | Build configuration only | HIGH |
| `FEXCore/include/FEXCore/Utils/AllocatorHooks.h` | Select `<malloc/malloc.h>` on Apple | macOS has no glibc `<malloc.h>` | OTHER | C1 | Header portability only | HIGH |
| `FEXCore/Source/Utils/AllocatorHooks.cpp` | Select `<malloc/malloc.h>` on Apple | Same implementation-side header mismatch | OTHER | C1 | Header portability only | HIGH |
| `Source/Windows/UnixLib/CMakeLists.txt` | Require C++20; link `rt` only on Linux; accept only Linux or Darwin | Use the parent project's language level and avoid nonexistent Darwin `librt` | BUILD_SYSTEM | C2 | Build configuration only | HIGH |
| `Source/Windows/UnixLib/FEXUnixLib.cpp` | Separate Linux `prctl` services from Darwin; use POSIX-compliant Darwin SHM name | Preserve real SHM behavior and report unsupported Linux-only optional services honestly | UNIXLIB | C2 | Changes Darwin service responses and SHM naming; Linux behavior unchanged | MEDIUM |

Darwin UnixLib semantics in the research patch:

- enabling Linux hardware TSO returns `STATUS_NOT_SUPPORTED`;
- disabling hardware TSO returns success because no Darwin hardware mode was enabled;
- Linux unaligned-atomic control returns `STATUS_NOT_SUPPORTED`;
- Linux huge-page `madvise` values return `STATUS_NOT_SUPPORTED`;
- Linux VMA naming returns `STATUS_NOT_SUPPORTED`;
- POSIX shared memory remains implemented and uses the leading slash required by the Darwin API.

No handler returns success for an unimplemented required operation. No Linux numeric constant was hard-coded as though it were a Darwin equivalent.

## Patch-size summary

`git diff --stat`:

```text
 CMakeLists.txt                                 |  2 +-
 FEXCore/Source/Utils/AllocatorHooks.cpp        |  4 +++
 FEXCore/include/FEXCore/Utils/AllocatorHooks.h |  4 +++
 Source/Windows/UnixLib/CMakeLists.txt          | 10 ++++++-
 Source/Windows/UnixLib/FEXUnixLib.cpp          | 41 ++++++++++++++++++++++++--
 5 files changed, 56 insertions(+), 5 deletions(-)
```

Totals:

- Files changed: `5`
- Insertions: `56`
- Deletions: `5`

The modified clone is intentionally not committed to Awiline.

## 16 KiB page analysis

- **OBSERVATION:** `getconf PAGESIZE` reports `16384`.
- **FACT:** `FEXCore/Utils/TypeDefines.h:6-11` deliberately defines `FEX_PAGE_SIZE = 4096` and `FEX_PAGE_SHIFT = 12`.
- **FACT:** The Windows invalidation tracker aligns Windows memory notifications and SMC invalidations to `FEX_PAGE_SIZE`.
- **FACT:** Wine 11 keeps Windows page size fixed at `0x1000` while separately detecting the AArch64 host page size with `sysconf(_SC_PAGESIZE)`.
- **FACT:** Wine's `get_host_page_vprot()` unions the protection state of all 4 KiB Windows pages contained in one host page before applying host protection.

**INFERENCE:** FEX's 4 KiB constant is part of Windows/guest protection and invalidation semantics in this path; it must not be replaced globally with 16 KiB.

**INFERENCE:** A 16 KiB host page is not a compile blocker and Wine already contains a host/Windows page-size separation. However, FEX's SMC fault handling can request protection or invalidation for a single 4 KiB unit inside a 16 KiB host page. Correct interaction with Wine's unioned host-page protection must be verified at runtime.

**UNKNOWN:** Whether that interaction preserves all SMC, write-watch, guard-page, and neighboring-page semantics under the ARM64EC translator. A2.5C did not execute it.

No page-size constant was patched.

## JIT/W^X analysis

- **FACT:** `SharedCodeBufferManager` allocates executable buffers through `VirtualAlloc(Size, true)`.
- **FACT:** The ARM64EC path maps those buffers through `VirtualAlloc2` with `MEM_EXTENDED_PARAMETER_EC_CODE` and `PAGE_EXECUTE_READWRITE`.
- **FACT:** The non-Windows FEX path requests `PROT_READ | PROT_WRITE | PROT_EXEC` directly.
- **FACT:** FEX source comments state that its current JIT requires RWX mappings.
- **FACT:** No non-vendored FEX source references `MAP_JIT` or `pthread_jit_write_protect_np`.
- **FACT:** Wine 11 source contains no JIT-memory implementation using those Apple APIs.
- **FACT:** The installed macOS SDK exposes both `MAP_JIT` and `pthread_jit_write_protect_np`.
- **FACT:** The C2 UnixLib does not allocate JIT memory and therefore cannot solve this boundary.

**INFERENCE:** A proper solution belongs at the Darwin host executable-memory boundary used by Wine/FEX, not in the six-service UnixLib. It must preserve instruction-cache behavior and thread write-protection state; it cannot be a broad RWX or security-bypass workaround.

**UNKNOWN:** Whether the exact unsigned/non-hardened research Wine configuration can use the present mapping path, or whether it requires `MAP_JIT`, per-thread write-protection transitions, signing/entitlement handling, or a dual-mapped RW/RX design.

This remains a substantial runtime blocker. No W^X behavior was weakened.

## x18 analysis

- **FACT:** In the ordinary non-ARM64EC x64 JIT register tables, `r18` appears in the dynamic register-allocation set.
- **FACT:** In the `ARCHITECTURE_arm64ec` register tables, `r18` is absent from both the static guest-register mapping and dynamic RA list.
- **FACT:** ARM64EC `Module.S` explicitly reads `x18` to access the TEB, PEB, and `ChpeV2CpuAreaInfo`.
- **FACT:** ARM64EC JIT helpers also read `x18` for the TEB CPU area.

**INFERENCE:** Removing `x18` from the guest register allocator is already done for the ARM64EC build and is not sufficient by itself. The remaining issue is preservation and ownership of the ABI-mandated TEB value across Darwin, Wine, ARM64EC, generated x64 translation, callbacks, signals, and native library transitions.

**UNKNOWN:** Whether Wine's Darwin ARM64EC transition code preserves the Apple platform-register contract while providing the ARM64EC TEB contract. This requires targeted runtime/ABI validation, not another allocator-list edit.

No `x18` code was patched.

## Signal/exception analysis

- **OBSERVATION:** C1 compilation fails because the ordinary native core uses Linux `SYS_rt_sigprocmask` and Linux futex headers/syscalls.
- **FACT:** The ordinary native core's `WritePriorityMutex` and `InterruptableConditionVariable` select Linux futex code for every non-Windows build.
- **FACT:** The ARM64EC PE build selects the `_WIN32` synchronization implementation based on `WaitOnAddress` and `WakeByAddress*`.
- **FACT:** The ARM64EC module creates `DummySignalDelegator` and an ARM64EC exception/syscall handler; it processes Windows exception records and Wine translator callbacks.
- **FACT:** The C2 UnixLib has no signal or exception API.

**INFERENCE:** A Darwin signal layer is required for a full native Mach-O FEXCore port, which is why C1 fails. It is not a compile dependency of the current Wine UnixLib path.

**UNKNOWN:** Correct interaction among Wine's Darwin signal machinery, ARM64EC exception state reconstruction, JIT write protection, and `x18` is still a runtime requirement.

No signal implementation was added or bypassed.

## Host/target dependency isolation

| Domain | Compiler/toolchain | Dependencies | Result |
|---|---|---|---|
| WINDOWS/ARM64EC | Isolated llvm-mingw 20250920 under `.awiline-dev/` | FEX-pinned libraries and Windows support code | Existing A2.5B `libarm64ecfex.dll`; not rebuilt or executed in A2.5C |
| HOST/DARWIN C1 | `/usr/bin/clang` and `/usr/bin/clang++` | Bundled fmt, xxHash, unordered_dense, range-v3, SoftFloat, cephes, rpmalloc; existing Python used only for source generation | Target fails before native library production |
| HOST/DARWIN C2 | `/usr/bin/clang++` | Darwin SDK, libc++, libSystem | Mach-O arm64 `libarm64ecfex.so` produced |

Controls used:

- compiler paths were passed explicitly to CMake;
- no global `CC`, `CXX`, or `PATH` was changed;
- C1 disabled host package discovery for fmt, range-v3, and unordered_dense;
- C1 fell back to the pinned bundled copies;
- C2 has no third-party link dependency;
- the Windows llvm-mingw toolchain was not used for either native target;
- no host macOS library was linked into the existing PE artifact;
- no Windows import or runtime library was linked into the Mach-O artifact.

**OBSERVATION:** `otool -L` shows only Apple system libraries for C2.

**INFERENCE:** No host/target cross-contamination was found.

## Remaining runtime blockers

1. A correct Darwin executable-memory policy for the Wine/FEX JIT boundary remains unimplemented and unverified.
2. `x18` ownership and preservation across Apple, Wine, and ARM64EC ABI transitions remains unverified.
3. FEX 4 KiB SMC/protection operations over Wine's 16 KiB host-page aggregation remain unverified.
4. Wine 11's non-Linux ARM CPU feature population remains incomplete, as recorded in A2.5A.
5. The Darwin UnixLib's intentional `STATUS_NOT_SUPPORTED` results must be shown to select correct software fallbacks, especially software TSO and atomic handling.
6. POSIX shared-memory allocation/growth/cleanup has compiled but has not been exercised.
7. Wine discovery and `dlopen` of the standalone `libarm64ecfex.so` has not been tested.
8. ARM64EC exception reconstruction and generated-code cache maintenance have not been tested on Darwin.

## What this proves

- **FACT:** The actual native Wine UnixLib can compile and link as a Darwin arm64 Mach-O library with a small, understandable patch.
- **FACT:** The library exports the Wine UnixLib function table and links only Apple system libraries.
- **FACT:** The current Wine mode does not require a separate native Mach-O FEXCore, Linux syscall layer, ELF loader, RootFS, FEXInterpreter, FEXServer, or graphics thunk stack.
- **FACT:** A broad native FEXCore build still contains several Linux-only platform layers and does not compile for Darwin.
- **FACT:** The experimental source diff is 56 insertions and 5 deletions across five files.

## What this does not prove

This result does not prove:

- that Wine loads the native UnixLib;
- that any UnixLib handler behaves correctly at runtime;
- that `libarm64ecfex.dll` initializes;
- that FEX translates or executes x86-64 code on macOS;
- that JIT memory satisfies Darwin security requirements;
- that 4 KiB guest/Windows page operations are correct on 16 KiB host pages;
- that `x18` survives all required transitions;
- that exceptions, signals, thread synchronization, or cache flushing are correct;
- that Rosetta can be removed;
- that games run, perform acceptably, or are compatible;
- that the research patch is production-ready.

## Reproducibility information

- macOS: `26.5.2`
- macOS build: `25F84`
- Mac: MacBook Air (`Mac14,2`)
- Apple Silicon: Apple M2
- Reported architecture: `arm64`
- Host page size: `16384`
- Apple Clang: `21.0.0` (`clang-2100.1.1.101`)
- CMake: `4.4.0`
- FEX base: `7a3fdefafba15c4856a6e1cbaf0cfdb236369515`
- Experimental branch: `codex/a2.5c-darwin-compile`
- C1 target: `FEXCore`
- C1 result: failed
- C2 target: `arm64ecfex_unixlib`
- C2 result: compiled and linked
- C2 artifact SHA-256: `1f1f03c155533c5a11772788df36c26318a2b747e32a10e813cc1d1c96603291`
- FEX research diff: 5 files, 56 insertions, 5 deletions

All sources, build trees, and artifacts remain under `.awiline-dev/research/a2.5/`.

## A2.5D recommendation

Do not begin guest execution yet.

The smallest justified A2.5D is a **Darwin ARM64EC runtime-precondition experiment** limited to:

1. proving how the Wine process obtains executable JIT memory under the active macOS signing/hardening policy without weakening W^X;
2. proving `x18` preservation across one Wine PE-to-UnixLib round trip;
3. verifying one 4 KiB protection transition inside a 16 KiB host page without running an x86 guest.

Proceed to x86-64 instruction execution only if those three preconditions are demonstrated. This recommendation does not authorize Wine, FEX, or PE execution in A2.5C.
