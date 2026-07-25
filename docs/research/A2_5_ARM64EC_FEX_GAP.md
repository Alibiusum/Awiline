# A2.5A ARM64EC/FEX macOS Gap Analysis

Verification date: 2026-07-25

## Evidence labels

- **FACT** — directly observed in a cited public source, local source tree, or Git history.
- **SOURCE EVIDENCE** — the exact source location supporting a fact.
- **INFERENCE** — a conclusion drawn from the facts; it has not been demonstrated by a build or runtime test.
- **UNKNOWN** — not established by the public evidence inspected in A2.5A.

## Research scope and source revisions

- **FACT:** This was a source-analysis milestone. No Wine or FEX executable was built or run, no package was installed, and the existing Awiline Wine source/build/prefixes were not modified.
- **FACT:** The local Wine source is the verified official WineHQ 11.0 archive at `.awiline-dev/sources/wine-11.0`, previously recorded in `docs/BASELINE.md` with SHA-256 `c07a6857933c1fc60dff5448d79f39c92481c1e9db5aa628db9d0358446e0701`.
- **FACT:** Upstream FEX was inspected at commit [`7a3fdefafba15c4856a6e1cbaf0cfdb236369515`](https://github.com/FEX-Emu/FEX/commit/7a3fdefafba15c4856a6e1cbaf0cfdb236369515), authored 2026-07-24.
- **FACT:** `Jpkovas/FEX_MacOs` was inspected at commit [`73a32ff22cae3f22d2d79070f28a829a40f39f61`](https://github.com/Jpkovas/FEX_MacOs/commit/73a32ff22cae3f22d2d79070f28a829a40f39f61), authored 2025-11-12.
- **FACT:** Both research clones are under `.awiline-dev/research/a2.5/`; Git resolves them through the repository's `.awiline-dev/` ignore rule.

## Executive conclusion

**YELLOW**

**FACT:** Wine 11 has the ARM64EC, ARM64X, hybrid-loader, and external x86-64 emulator interfaces needed for this direction. Current upstream FEX has a substantial ARM64EC Wine module that embeds FEXCore in a Windows PE DLL, uses Wine's binary-translator callbacks, and deliberately bypasses FEX's normal Linux ELF loader, Linux syscall emulation, root filesystem, process model, and Linux graphics thunks.

**FACT:** Public upstream does not provide a macOS-ready stack. It has no Darwin build path, `__APPLE__` implementation, `MAP_JIT`/pthread JIT handling, or macOS CI. Its Wine UnixLib is Linux-specific, FEX assumes a 4 KiB operating page, Wine 11's non-Linux ARM CPU-register population is a stub, and Apple reserves register `x18` while ARM64EC/Wine use it for the TEB. The public `FEX_MacOs` fork supplies no changes at all.

**INFERENCE:** The translation algorithm is not disproved on Apple Silicon. In particular, current FEX contains an AVX-on-128-bit-ARM path, so lack of SVE2-256 is not an architectural stop. A focused build-only proof of concept remains informative, but substantial Darwin integration is already visible before any build. That combination is YELLOW rather than GREEN or RED.

## Wine ARM64EC status

### General capability

- **FACT:** Wine 10.0 announced full ARM64EC support, full ARM64X hybrid-module support, and the 64-bit x86 emulation interface. Wine also states that it does not ship an emulation library. An external library is selected through `HKLM\Software\Microsoft\Wow64\amd64`.
  **SOURCE EVIDENCE:** [Wine 10.0 release notes](https://list.winehq.org/hyperkitty/list/wine-announce%40list.winehq.org/thread/JN2HC7JA7DUGMRJBAD7RPYLE65K3MAFQ/).
- **FACT:** Wine 11.0 `configure.ac` accepts `i386`, `x86_64`, `arm`, `aarch64`, and `arm64ec` in `--enable-archs`. Requesting `arm64ec` implicitly adds an x86-64 auxiliary architecture unless x86-64 is already present.
  **SOURCE EVIDENCE:** `configure.ac:363-403`.
- **FACT:** ARM64X is formed when both ARM64EC and AArch64 PE targets exist; `tools/makedep.c` connects the native and hybrid targets and applies `-marm64x`.
  **SOURCE EVIDENCE:** `tools/makedep.c:4781-4789`, plus ARM64X option handling in `tools/winegcc/winegcc.c` and `tools/winebuild/main.c`.
- **FACT:** The documented full hybrid combination is `--enable-archs=arm64ec,aarch64`.
  **SOURCE EVIDENCE:** [Wine 10.0 release notes](https://list.winehq.org/hyperkitty/list/wine-announce%40list.winehq.org/thread/JN2HC7JA7DUGMRJBAD7RPYLE65K3MAFQ/).

### Toolchain requirements

- **FACT:** Wine probes `arm64ec-w64-mingw32-clang`, `arm64ec-w64-mingw32-gcc`, or a generic `clang` with `-target arm64ec-windows -fuse-ld=lld`.
  **SOURCE EVIDENCE:** `configure.ac:403-482`.
- **FACT:** An explicitly requested PE architecture is rejected if the cross compiler cannot compile, support C99, and (except for i386) assemble SEH directives.
  **SOURCE EVIDENCE:** `configure.ac:491-539`.
- **FACT:** A native ARM/AArch64 Wine host requires PE cross compilation and names Clang, `llvm-dlltool`, LLD, or llvm-mingw in its configure error.
  **SOURCE EVIDENCE:** `configure.ac:643-650`.
- **FACT:** At verification time, this Mac had Apple Clang 21.0.0 and CMake 4.4.0, but no PATH-visible `arm64ec-w64-mingw32-clang`, `arm64ec-w64-mingw32-clang++`, `arm64ec-w64-mingw32-dlltool`, `arm64ec-w64-mingw32-ar`, `llvm-dlltool`, or `lld`.
- **UNKNOWN:** Whether the installed Apple Clang alone can satisfy all Wine/FEX ARM64EC and ARM64X compile, link, import-library, and post-link requirements. A2.5A intentionally did not compile a probe.

### x86-64 emulator interface

- **FACT:** During ARM64EC process initialization, `dlls/ntdll/loader.c:load_arm64ec_module()` reads the default value of `HKLM\Software\Microsoft\Wow64\amd64`. It defaults to `C:\windows\system32\xtajit64.dll`, loads the chosen module, and calls `arm64ec_process_init()`.
  **SOURCE EVIDENCE:** `dlls/ntdll/loader.c:4243-4277` and process setup at `loader.c:4461-4465`.
- **FACT:** `arm64ec_process_init()` resolves the translator's `ExitToX64`, `DispatchJump`, `RetToEntryThunk`, `BeginSimulation`, `ProcessInit`, `ThreadInit`, processor-feature, memory-notification, and consistency-reset exports.
  **SOURCE EVIDENCE:** `dlls/ntdll/signal_arm64ec.c:177-229`.
- **FACT:** Wine's bundled `dlls/xtajit64/cpu.c` is an interface stub, not a translator. Its four execution entries log `x64 emulation not implemented` and terminate the process.
  **SOURCE EVIDENCE:** `dlls/xtajit64/cpu.c:34-77`; the export surface is in `dlls/xtajit64/xtajit64.spec`.

### macOS host finding

- **FACT:** Wine's configure system recognizes Darwin and enables the Wine Mac driver. The AArch64 Unix signal implementation contains explicit Apple `ucontext_t` accessors.
  **SOURCE EVIDENCE:** `configure.ac:110-118`, `configure.ac:910-940`, and `dlls/ntdll/unix/signal_arm64.c:68-123`.
- **FACT:** No configure condition explicitly rejects the combination of an AArch64 Darwin host and ARM64EC/AArch64 PE targets.
- **FACT:** Wine's ARM CPU-ID population is implemented only under Linux. The non-Linux branch, which includes Darwin, logs `FIXME("stub")` and returns zero entries.
  **SOURCE EVIDENCE:** `dlls/ntdll/unix/system.c:1905-1973`.
- **FACT:** The inspected Wine 11 virtual-memory implementation has no `MAP_JIT` or `pthread_jit_write_protect_np` path.
  **SOURCE EVIDENCE:** source-wide search of Wine 11.0; `dlls/ntdll/unix/virtual.c` maps and protects executable memory with ordinary `mmap`/`mprotect`.
- **INFERENCE:** Wine 11 is source-capable of ARM64EC in general and has real Darwin/AArch64 support, but public source does not establish that the complete ARM64EC-plus-JIT-emulator configuration is buildable and runnable on macOS.
- **UNKNOWN:** Whether an unsigned/non-hardened experimental Wine process can execute FEX's present RWX code-buffer strategy without additional `MAP_JIT` work on the target macOS release.

## Upstream FEX architecture

- **FACT:** Normal FEX is an AArch64 user-mode x86/x86-64 emulator for Linux. Its regular path includes `FEXInterpreter`, ELF loading, Linux syscall translation, signal delegation, a RootFS, FEXServer, binfmt integration, and Linux host-library thunks.
  **SOURCE EVIDENCE:** [upstream README at the inspected revision](https://github.com/FEX-Emu/FEX/blob/7a3fdefafba15c4856a6e1cbaf0cfdb236369515/README.md) and `Source/Tools/LinuxEmulation/`.
- **FACT:** Top-level CMake explicitly accepts only 64-bit Linux or Windows and fails on every other `CMAKE_SYSTEM_NAME`.
  **SOURCE EVIDENCE:** [`CMakeLists.txt:55-68`](https://github.com/FEX-Emu/FEX/blob/7a3fdefafba15c4856a6e1cbaf0cfdb236369515/CMakeLists.txt#L55-L68).
- **FACT:** Source-wide inspection outside vendored code found no upstream `__APPLE__`, `MAP_JIT`, `pthread_jit`, or Mach API implementation.
- **INFERENCE:** A native macOS port of ordinary FEX would be a large operating-system port. That fact does not describe the narrower Wine path.

## FEX Wine/ARM64EC mode

### What Wine mode builds

- **FACT:** When cross-compiling with MinGW, FEX adds `Source/Windows`. For `ARCHITECTURE_arm64ec`, it builds `arm64ecfex` as a shared PE library from `Module.cpp`, `Module.S`, the export definition, and the `FEXCore_object` object library.
  **SOURCE EVIDENCE:** `Source/CMakeLists.txt:6-11`, `Source/Windows/CMakeLists.txt:22-31`, and `Source/Windows/ARM64EC/CMakeLists.txt:1-25`.
- **FACT:** The build patches the PE image with Wine's builtin signature and statically links FEXCore and the Windows support layers.
  **SOURCE EVIDENCE:** `Source/Windows/CMakeLists.txt:13-20` and `Source/Windows/ARM64EC/CMakeLists.txt:14-23`.
- **FACT:** The FEX toolchain file sets `CMAKE_SYSTEM_NAME Windows` and expects `${MINGW_TRIPLE}-clang`, `clang++`, `dlltool`, and `ar`.
  **SOURCE EVIDENCE:** `Data/CMake/toolchain_mingw.cmake:1-20`.

### Interface and control flow

- **FACT:** `ProcessInit()` initializes Wine syscall dispatch, FEX configuration, Windows allocator hooks, the UnixLib, host-feature discovery, a FEXCore context, a dummy signal delegator, the ARM64EC exception/syscall handler, image/invalidation trackers, and an executable x64-return stub.
  **SOURCE EVIDENCE:** `Source/Windows/ARM64EC/Module.cpp:580-645`.
- **FACT:** The FEX module exports the same translator entry family that Wine resolves, including `ProcessInit`, `ThreadInit`, `BeginSimulation`, `DispatchJump`, `ExitToX64`, reset, processor-feature, and memory-notification functions.
  **SOURCE EVIDENCE:** `Source/Windows/ARM64EC/libarm64ecfex.def` and `Source/Windows/ARM64EC/Module.cpp`.
- **FACT:** FEX uses Wine's `__wine_unix_call_dispatcher` to load a host UnixLib by the name `libarm64ecfex`. The current path uses `MemoryWineLoadUnixLibByName`; it retains an older Wine/Proton fallback.
  **SOURCE EVIDENCE:** `Source/Windows/Common/FEXUnixLib.cpp:89-134`.

### What is bypassed

- **FACT:** The ARM64EC DLL links FEXCore and Windows-specific handlers; it does not link `Source/Tools/LinuxEmulation`, the ELF loader, FEXServer, RootFS management, binfmt handling, or `ThunkLibs`.
- **FACT:** The Windows module supplies a dummy syscall handler and dummy signal delegator. Windows/Wine exceptions, memory notifications, threads, and NT virtual-memory calls replace the normal Linux frontend responsibilities.
  **SOURCE EVIDENCE:** `Source/Tools/CommonTools/DummyHandlers.h`, `DummyHandlers.cpp`, and `Source/Windows/ARM64EC/Module.cpp`.
- **FACT:** Windows synchronization and virtual-memory implementations are selected by `_WIN32`; for example, the condition variable uses `WaitOnAddress`/`WakeByAddress*` instead of Linux futexes, and allocator entry points call Wine NT APIs.
  **SOURCE EVIDENCE:** `FEXCore/include/FEXCore/Utils/InterruptableConditionVariable.h:8-155` and `Source/Windows/Common/WinAPI/Alloc.cpp:33-112`.
- **FACT:** Linux Vulkan/OpenGL thunk libraries are not part of the ARM64EC DLL target. Windows graphics calls remain Wine's responsibility.
- **INFERENCE:** Wine mode substantially reduces the required Darwin work. Porting every Linux syscall, ELF, RootFS, process, and graphics-thunk subsystem is not required for the minimal x86-64 Windows PE question.

### What remains Linux-specific

- **FACT:** The host UnixLib includes `sys/prctl.h`, uses Linux `prctl` operations for hardware TSO, unaligned atomics, and VMA names, passes Linux `MADV_HUGEPAGE` numbers, and uses POSIX shared-memory mappings.
  **SOURCE EVIDENCE:** `Source/Windows/UnixLib/FEXUnixLib.cpp:1-175`.
- **FACT:** Its CMake forces a `.so` suffix and links `rt`.
  **SOURCE EVIDENCE:** `Source/Windows/UnixLib/CMakeLists.txt:1-14`.
- **FACT:** The PE-side legacy fallback issues raw Linux AArch64 syscall numbers for `prctl`, `madvise`, and `getpid`, and uses `/dev/shm`.
  **SOURCE EVIDENCE:** `Source/Windows/Common/FEXUnixLib.cpp:44-87` and `:230-287`.
- **INFERENCE:** A Darwin UnixLib (or equivalent Wine-side services) is required. VMA naming, THP hints, and hardware TSO can fail or be replaced without disproving translation, but raw Linux syscalls cannot be used as a Darwin fallback.

## Linux-to-Darwin blocker matrix

Severity describes the effort visible in public source, not proof of impossibility. “Wine path” identifies whether the blocker remains on the minimal ARM64EC path.

| # | Category | Source evidence and Linux assumption | Darwin equivalent / status | Severity | Wine path |
|---:|---|---|---|---|---|
| 1 | BUILD SYSTEM | Top-level `CMakeLists.txt:55-68` rejects non-Linux/non-Windows. | Add and maintain Darwin platform selection for a native FEX build. | MAJOR | Bypassed by cross-building the PE module as Windows. |
| 2 | BUILD SYSTEM | UnixLib CMake forces `.so` and links `rt`. | Build a Wine-loadable Mach-O UnixLib with Darwin naming/link rules. | TRIVIAL | Required. |
| 3 | KERNEL / SYSCALLS | `Source/Tools/LinuxEmulation/LinuxSyscalls/` implements a Linux ABI using Linux syscall numbers and structures. | A full macOS userspace emulator would need a different guest-kernel personality. | ARCHITECTURAL | Bypassed. |
| 4 | KERNEL / SYSCALLS | Wine UnixLib uses Linux `prctl` for TSO, unaligned atomics, and VMA names; legacy PE fallback issues raw Linux syscalls. | Replace with supported Darwin/Wine services or explicit unsupported/no-op behavior where correctness permits. Hardware TSO has no inspected public macOS userspace API equivalent. | MAJOR | Required. |
| 5 | MEMORY MANAGEMENT | `FEXCore/Utils/TypeDefines.h:6-11` says FEX assumes a 4096-byte operating page; Windows invalidation and guard calculations use it. This Mac reports 16384-byte host pages. | Reconcile guest 4 KiB protection/invalidation units with host 16 KiB mappings. | MAJOR | Required. |
| 6 | MEMORY MANAGEMENT | Normal allocator uses Linux `MAP_FIXED_NOREPLACE`, `prctl`, and `/proc` map knowledge. | Mach VM/portable mmap allocator work would be needed for native FEX. | MAJOR | Bypassed by Windows allocator hooks. |
| 7 | JIT | FEX allocates RWX code buffers; neither FEX nor Wine 11 contains `MAP_JIT`/pthread JIT transitions. | Integrate Apple's JIT mapping and write-protection model, cache invalidation, and signing/entitlement policy. | ARCHITECTURAL | Required. |
| 8 | SIGNALS / EXCEPTIONS | Normal `SignalDelegator` and Linux frontend depend on Linux signals/ucontext behavior. | A native port needs Darwin signal context handling. | MAJOR | Normal layer bypassed; Wine's ARM64 Unix signal code already has Apple accessors. |
| 9 | SIGNALS / EXCEPTIONS | ARM64EC FEX reconstructs state from Wine translator callbacks and Windows exception contexts. | The public interface is present, but its interaction with Darwin Wine signals and JIT write protection is untested publicly. | MODERATE | Required validation. |
| 10 | THREADING | Normal Linux path uses clone/futex/syscall-specific synchronization. | pthread/ulock or another Darwin implementation would be needed. | MAJOR | Bypassed by Windows thread and `WaitOnAddress` paths. |
| 11 | TLS | ARM64EC Wine/FEX use `x18` for the TEB; Apple documents `x18` as platform-reserved. | The PE/native Unix transition must preserve and safely coordinate the platform register. | MAJOR | Required. |
| 12 | FILESYSTEM | Normal FEX expects a Linux RootFS, `/proc`, `/sys`, and Linux filesystem semantics. | A native FEX frontend would need replacements. | MAJOR | Bypassed for Windows PE execution. |
| 13 | PROCESS MODEL | FEXLoader/FEXServer/binfmt use Linux fork/exec, process control, and service conventions. | A native port needs a different launch/process model. | ARCHITECTURAL | Bypassed. |
| 14 | ELF / LOADER | Normal FEX loads x86 ELF and VDSO content. | A native macOS emulator would need Mach-O/ELF strategy work. | ARCHITECTURAL | Bypassed; Wine loads PE images. |
| 15 | WINE ARM64EC INTEGRATION | The FEX PE translator and Wine interface exist, but public upstream provides Linux packaging/UnixLib and no macOS installation/registry procedure. | Build the PE DLL, build a Darwin UnixLib, make Wine load both, and validate the exported contract. | MAJOR | Required. |
| 16 | VULKAN / GRAPHICS THUNKS | FEX's host graphics forwarding lives in Linux `ThunkLibs`. | A full native FEX port needs different host thunks. | MAJOR | Bypassed; Wine owns Windows graphics for this PoC. |
| 17 | OTHER — CPU discovery | FEX ARM64EC reads Windows registry `CP xxxx` values; Wine 11 populates them only on Linux and stubs non-Linux ARM hosts. | Implement Darwin feature discovery/population or a conservative verified feature set. | MODERATE | Required. |
| 18 | OTHER — validation | Upstream workflows cover Linux and MinGW/Windows artifacts; no macOS CI, logs, or test instructions exist. | Add a reproducible Darwin configure/build/runtime test lane. | MODERATE | Required. |

**FACT:** The matrix contains 18 discrete gaps: 4 ARCHITECTURAL, 10 MAJOR, 3 MODERATE, and 1 TRIVIAL.

**FACT:** Nine remain on the narrowed Wine path: 1 ARCHITECTURAL, 4 MAJOR, 3 MODERATE, and 1 TRIVIAL. Eight full-Linux gaps are bypassed; one Linux signal gap is mostly bypassed but leaves a Darwin/Wine validation question.

**INFERENCE:** The active gaps are substantial, but the majority of the full Linux operating-system surface is not on the minimal ARM64EC critical path.

## FEX_MacOs fork analysis

- **FACT:** Git identifies the fork head, `73a32ff22cae3f22d2d79070f28a829a40f39f61`, as the merge base with current upstream.
- **FACT:** The range from that ancestor to the fork head contains **0 unique commits**, **0 changed files**, and an empty diff.
- **FACT:** Relative to current upstream, the fork is 1,498 commits behind at the verification date.
- **FACT:** Source inspection found **0** non-vendored files containing `__APPLE__`, **0** containing `MAP_JIT` or `pthread_jit`, and **0** containing Mach VM/port/Mach-O implementation references.
- **FACT:** The visible Apple CPU names and Apple-behavior comments are inherited upstream content, not fork changes.
- **FACT:** The fork's README still says FEX runs on ARM64 Linux and provides Linux distribution prerequisites. GitHub identifies it as forked from FEX; only the repository description says “MacOS.”
  **SOURCE EVIDENCE:** [fork repository page](https://github.com/Jpkovas/FEX_MacOs) and [fork commit history](https://github.com/Jpkovas/FEX_MacOs/commits/main/).
- **FACT:** Its workflows are inherited Linux/MinGW workflows. No macOS workflow, release artifact, binary, screenshot, build log, or reproducible macOS instruction was found.
- **CONCLUSION (A/B/C):** It is an upstream snapshot renamed/described for macOS, not a source-level macOS port attempt. Meaningful macOS-specific changes: **0**.
- **UNKNOWN (D/E):** There is no public evidence in this repository that `FEXInterpreter` or FEXCore was built or run on macOS. Absence of that evidence is not proof that an unpublished experiment never occurred.

## Apple Silicon constraints

### Page size

- **FACT:** FEX hard-codes a 4 KiB operating-page assumption and uses it in code-buffer guards, lookup caches, allocation, executable-range tracking, and ARM64EC invalidation.
  **SOURCE EVIDENCE:** `FEXCore/include/FEXCore/Utils/TypeDefines.h:6-11` and the references in `Source/Windows/Common/InvalidationTracker.cpp`.
- **FACT:** `getconf PAGESIZE` reports 16384 on this Mac. Apple advises querying `vm_page_size` rather than assuming a page size.
  **SOURCE EVIDENCE:** [Apple architectural-differences guidance](https://developer.apple.com/documentation/apple-silicon/addressing-architectural-differences-in-your-macos-code).
- **INFERENCE:** This is an OS-integration mismatch, not evidence that x86 translation itself cannot work.
- **UNKNOWN:** Which exact FEX 4 KiB uses can remain guest-granular behind Wine and which require host-page refactoring.

### W^X and JIT memory

- **FACT:** FEX's shared code buffers are RWX and its source says a policy forbidding RWX prevents JIT operation.
  **SOURCE EVIDENCE:** `FEXCore/Source/Interface/Core/SharedCodeBufferManager.cpp:19-66`.
- **FACT:** Apple documents the Apple Silicon JIT-memory model using `MAP_JIT`, `pthread_jit_write_protect_np()` or allowlisted callbacks, and instruction-cache invalidation; hardened-runtime distribution also requires the relevant code-signing entitlement.
  **SOURCE EVIDENCE:** [Apple: Porting just-in-time compilers to Apple silicon](https://developer.apple.com/documentation/apple-silicon/porting-just-in-time-compilers-to-apple-silicon).
- **INFERENCE:** A production-quality stack needs deliberate Wine/FEX coordination for JIT allocation, write windows, execution, cache invalidation, and code-signing policy.

### Memory model / TSO

- **FACT:** FEX implements software x86-TSO strategies using atomics, barriers, and unaligned-access handling. Hardware TSO is an optional fast path: `TSOHandlerConfig` falls back when `TryEnableHardwareTSO()` fails.
  **SOURCE EVIDENCE:** `FEXCore/docs/MemoryModelEmulation.md` and `Source/Windows/Common/TSOHandlerConfig.h:13-30`.
- **FACT:** Apple's public per-thread TSO control described for Rosetta in Linux VMs is a Linux kernel `prctl` patch, not a documented macOS userspace API for third-party JITs.
  **SOURCE EVIDENCE:** [Apple: Accelerating the performance of Rosetta](https://developer.apple.com/documentation/virtualization/accelerating-the-performance-of-rosetta).
- **INFERENCE:** Lack of the Linux hardware-TSO control is primarily a performance and integration gap because FEX has software TSO paths; it is not by itself an algorithmic blocker.

### Signals and exceptions

- **FACT:** Wine 11 already maps Darwin AArch64 `ucontext_t` state in its Unix signal layer.
- **FACT:** FEX Wine mode uses ARM64EC/Windows translator callbacks and a dummy normal signal delegator, so it does not require the full Linux `SignalDelegator`.
- **UNKNOWN:** Whether all exception, suspend-doorbell, self-modifying-code, and nested-JIT cases work through upstream Wine's Darwin signal path.

### Reserved registers

- **FACT:** Wine declares the current TEB in `x18` for AArch64/ARM64EC, and FEX ARM64EC generated dispatch code reads the TEB through `x18`.
  **SOURCE EVIDENCE:** Wine `include/winnt.h:2498-2503` and FEX `FEXCore/Source/Interface/Core/Dispatcher/Dispatcher.cpp`.
- **FACT:** Apple requires platform code not to use reserved register `x18`.
  **SOURCE EVIDENCE:** [Apple: Writing ARM64 code for Apple platforms](https://developer.apple.com/documentation/xcode/writing-arm64-code-for-apple-platforms).
- **INFERENCE:** This is a cross-ABI transition problem requiring evidence or adaptation, not proof that the FEX JIT backend is unusable.

### ARM64 backend and AVX

- **FACT:** FEX has a mature AArch64 JIT backend and an explicit `AVX_128.cpp` implementation that splits 256-bit guest state/operations into 128-bit halves.
- **FACT:** The dispatcher chooses the AVX128 save/restore path whenever AVX is enabled but SVE256 is not.
  **SOURCE EVIDENCE:** `FEXCore/Source/Interface/Core/OpcodeDispatcher.cpp:4619-4631`.
- **FACT:** FEX's Windows host-feature path force-disables SVE128/SVE256 until Wine/Windows can preserve SVE context, while general host setup still enables AVX.
  **SOURCE EVIDENCE:** `Source/Windows/Common/CPUFeatures.cpp:78-91` and `Source/Common/HostFeatures.cpp:525-540`.
- **CONCLUSION:** SVE2-256 is not required for FEX's AVX/AVX2 implementation. Apple Silicon's 128-bit SIMD width is not, by itself, grounds for RED.

## Public CodeWeavers gap

- **FACT:** CodeWeavers publicly says it integrated FEX with CrossOver after Wine ARM64EC work, and its first public ARM64 CrossOver Preview was on Ubuntu/Linux.
  **SOURCE EVIDENCE:** [CodeWeavers ARM64 Preview explanation, 2025-11-06](https://www.codeweavers.com/blog/mjohnson/2025/11/6/twist-our-arm64-heres-the-latest-crossover-preview?pubDate=20251106).
- **FACT:** CodeWeavers later stated that an ARM64 CrossOver Mac build was in progress and would run without Rosetta, and that the same Wine ARM64EC/FEX technology would be supported by its macOS PortJump framework.
  **SOURCE EVIDENCE:** [CrossOver 27 roadmap, 2026-06-11](https://www.codeweavers.com/blog/mjohnson/2026/06/11/whats-in-and-whats-out-for-crossover-27) and [PortJump update, 2026-06-19](https://www.codeweavers.com/blog/orudge/2026/6/19/portjump-update-upcoming-changes-to-macos-support-for-intel-based-applications).
- **FACT:** Those announcements describe product status, not the missing Darwin implementation source.
- **INFERENCE:** Because public upstream lacks Darwin build support, a Darwin UnixLib, JIT/W^X integration, host-page reconciliation, Darwin ARM CPU feature population, and macOS validation, some equivalent implementations are necessarily required in CodeWeavers' announced stack.
- **UNKNOWN:** Where CodeWeavers placed those implementations, their exact design, and whether or when they will be published. This report makes no claim about proprietary internals.

## Licensing notes

- **FACT:** Wine 11.0 is GNU Lesser General Public License version 2.1 or, at the recipient's option, any later version.
  **SOURCE EVIDENCE:** local `wine-11.0/LICENSE` and [`wine-11.0/COPYING.LIB`](https://gitlab.winehq.org/wine/wine/-/blob/wine-11.0/COPYING.LIB).
- **FACT:** Upstream FEX and FEXCore are MIT licensed.
  **SOURCE EVIDENCE:** [FEX `LICENSE`](https://github.com/FEX-Emu/FEX/blob/7a3fdefafba15c4856a6e1cbaf0cfdb236369515/LICENSE).
- **FACT:** `FEX_MacOs` retains byte-identical upstream MIT license files; it declares no different fork-wide license.
  **SOURCE EVIDENCE:** [fork `LICENSE`](https://github.com/Jpkovas/FEX_MacOs/blob/73a32ff22cae3f22d2d79070f28a829a40f39f61/LICENSE).
- **INFERENCE:** FEX source can be reused and modified under MIT while retaining its copyright and permission notice. Distributing Wine or modified Wine libraries invokes LGPL source/notice/relinking obligations appropriate to the distribution method. Dependencies embedded or linked by FEX must be audited separately before distribution.
- **NOTE:** This identifies engineering-relevant license conditions and is not legal advice.

## Smallest possible A2.5B experiment

**Recommendation:** perform one **build-only ARM64EC translator artifact probe**, pinned to upstream FEX commit `7a3fdefafba15c4856a6e1cbaf0cfdb236369515`, in `.awiline-dev/research/a2.5/`.

1. **Precondition:** separately approve and provide an ARM64EC-capable LLVM/MinGW toolchain; A2.5A found none on PATH and does not authorize installation.
2. Configure FEX with its `Data/CMake/toolchain_mingw.cmake`, `MINGW_TRIPLE=arm64ec-w64-mingw32`, tests off, LTO off, and no installation.
3. Build only the `arm64ecfex` target.
4. Verify only artifact existence, PE/ARM64EC identity, imports/exports, and SHA-256. Do not load it into Wine and do not build the Linux frontend.
5. Stop on the first source/toolchain failure and classify it as toolchain, FEXCore Windows-target, or Wine-interface packaging.

**INFERENCE:** This is smaller and more discriminating than attempting a complete native-Darwin FEX build. It tests whether the already-narrow Windows module can be produced on this Mac before spending effort on the Darwin UnixLib, `MAP_JIT`, host pages, or runtime integration.

## Stop/go recommendation

**YELLOW**

- **Why not GREEN:** nine gaps remain on the Wine path, including an architectural JIT-memory gap and major UnixLib, page-size, register-ABI, and packaging/integration gaps. There is no public macOS build or runtime proof.
- **Why not RED:** Wine and FEX expose matching ARM64EC translator interfaces; FEX Wine mode bypasses the largest Linux-only subsystems; Wine already has Darwin AArch64 signal support; software TSO exists; and AVX-on-128-bit-ARM is implemented.
- **Decision:** authorize only the small A2.5B build-artifact probe above if its toolchain prerequisite is separately approved. Do not infer a product architecture or runtime commitment from that experiment.
