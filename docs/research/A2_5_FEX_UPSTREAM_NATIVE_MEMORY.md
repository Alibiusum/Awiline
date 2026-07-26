# A2.5F — FEX upstream refresh and native ARM64EC memory decision gate

Verification date: 2026-07-26

## Evidence labels

- **FACT** — directly established by repository history, inspected source, or a
  command result.
- **OBSERVATION** — directly observed in this investigation's build or audit.
- **INFERENCE** — a conclusion drawn from the cited facts and observations.
- **UNKNOWN** — not established by the available source or by an authorized
  experiment.

## Executive conclusion

**RED — NO-GO**

Public/current architecture makes an independent Darwin FEX port an
unreasonable Awiline scope today.

**FACT:** Native ARM64EC Wine code can receive an unchanged pointer from x86-64
translated state and dereference it directly. FEX's transition checks decide
whether code is x86 or EC code; they do not validate pointer arguments.

**FACT:** On this 16 KiB-page Darwin host, a permissive hardware mapping cannot
deny access to one 4 KiB logical subpage. A conservative hardware mapping can
force a fault, and Wine's Darwin ARM64 signal context exposes the fault address,
program counter, access category, and mutable register state.

**INFERENCE:** Those ingredients are sufficient to classify a fault and route a
denied access toward a Windows exception. They are not a bounded, correct
mechanism for an *allowed* native access. Returning after making the 16 KiB page
permissive opens every logical subpage to every thread until protection is
restored. Restoring protection requires a proven per-thread single-step
protocol, process-wide synchronization, or emulation of arbitrary ARM64 memory
instructions. No such complete mechanism exists in the inspected FEX or Wine
path.

**INFERENCE:** JIT-only checking is therefore incomplete, while adding complete
native instrumentation or a general native fault/emulation layer requires major
changes across both Wine and FEX. This satisfies the milestone's NO-GO
conditions. No production Darwin FEX port or 4 KiB guest-page implementation
should begin.

## Source revisions

| Source | Exact revision | Relationship | Local ignored path |
|---|---|---|---|
| Existing A2.5 baseline | `7a3fdefafba15c4856a6e1cbaf0cfdb236369515` | Prior pinned research revision | `.awiline-dev/research/a2.5/FEX` |
| `FEX-2607` annotated tag target | `1cc4b93e7a71c883ec021b71359f136394dc1f3c` | Ancestor of the baseline/current main | `.awiline-dev/research/a2.5/FEX-2607` |
| Current upstream `main` checked 2026-07-26 | `7a3fdefafba15c4856a6e1cbaf0cfdb236369515` | Exactly equal to the existing baseline | `.awiline-dev/research/a2.5/FEX-main` |

The annotated tag object itself is
`6efd1c099193bba708b68395738a31e9e5409e9a`; the source commit recorded above is
the dereferenced tag target.

**FACT:** `FEX-2607` is dated 2026-07-02. The current `main` revision is dated
2026-07-24 and is 314 commits ahead of that tag:

```text
FEX-2607...main: 0  314
```

**FACT:** The prompt's premise that upstream `main` changed after the old
baseline is not true for the exact revisions available during this
investigation. The old baseline and current upstream `main` are byte-identical
Git revisions.

**OBSERVATION:** Both new source directories were clean after cloning,
submodule initialization, configuration, and build. The existing pinned
research clone was not changed.

## FEX-2607 delta

The meaningful direction is `FEX-2607` to the old baseline/current main,
because the release tag is older. There is no forward “old baseline to
FEX-2607” update to adopt.

Focused changes among the 314 post-release commits include:

| Commit | Relevant change | Effect on this gate |
|---|---|---|
| `0ac6b3e8f` | Marks code-cache executable memory as EC code on ARM64EC | Improves ARM64EC code-cache use; does not mediate data pointers |
| `5ef3134a4`, `f2734ac60`, `dc1be2efe` | Wires ImageTracker to load/enable offline code-cache sections | Code-cache/ImageTracker work, not mixed data-page enforcement |
| `168f4b1e6`, `929f9a7ad` | Adds guest RIP single-step ranges and a small single-step register refinement | Developer/JIT stepping only; not native access control |
| `84e127a63` | Corrects the legacy Proton TSO argument type | UnixLib fallback fix; no memory-permission abstraction |
| `5080c6ffc` | Fixes indexed context-memory offset handling | Correctness fix inside an existing handler |
| `dd838d4ad` | Fixes the working register used by cache operations | Correctness fix inside an existing handler |
| `9e8e87bbb` | Avoids a constrained-unpredictable register case in telemetry atomics | Not a guest-memory integration point |

**FACT:** The broader `FEXCore`/`Source/Windows` diff contains 68 changed files,
1,378 insertions, and 1,052 deletions. Focused source inspection found no new
common guest-permission checker, native pointer gate, Darwin mixed-page layer,
or bounded native fault/resume implementation.

**OBSERVATION:** The `FEX-2607` source already has the two-part PE/UnixLib
architecture described below. Post-release changes do not move FEXCore into
the native UnixLib.

## Current-main delta

**FACT:** The delta from the old A2.5 baseline to current upstream `main` is
exactly zero:

```text
7a3fdefafba15c4856a6e1cbaf0cfdb236369515
```

Consequently:

- there are no upstream changes *since the old baseline* to integrate;
- the 28 memory plus 10 atomic handler result is not stale;
- the A2.5C native dependency graph remains structurally correct;
- the new checks in this report strengthen the native-pointer conclusion but
  do not discover a newer upstream solution.

## Updated Wine/UnixLib dependency graph

```text
Wine ntdll ARM64EC loader / EC thunks
        |
        v
libarm64ecfex.dll                         PE / COFF-ARM64EC
  Source/Windows/ARM64EC/Module.cpp
  Source/Windows/ARM64EC/Module.S
  FEXCore_object                          translator and AArch64 JIT live here
  Common + CommonTools
  CommonWindows + CommonWindowsRuntime
        |
        | NtQueryVirtualMemory(
        |   MemoryWineLoadUnixLibByName,
        |   "libarm64ecfex")
        v
Wine native UnixLib dispatcher / loader
        |
        v
libarm64ecfex.so                          native host library
  Source/Windows/UnixLib/FEXUnixLib.cpp   one source file; no FEXCore edge
        |
        +-- Linux hardware-TSO prctl
        +-- Linux unaligned-atomic prctl
        +-- madvise / THP hint
        +-- Linux VMA-name prctl
        +-- POSIX shared-memory stats allocation/growth
        +-- POSIX shared-memory stats deletion
```

Source anchors:

- `Source/Windows/ARM64EC/CMakeLists.txt:1-23` embeds
  `FEXCore_object` in `arm64ecfex`.
- `Source/Windows/Common/FEXUnixLib.cpp:89-135` loads the native UnixLib and
  captures Wine's Unix-call dispatcher.
- `Source/Windows/UnixLib/CMakeLists.txt:6-14` builds both
  `arm64ecfex_unixlib` and `wow64fex_unixlib` from the same single source file.
- `Source/Windows/UnixLib/FEXUnixLib.cpp:48-76,150-173` implements the six
  native services.

**FACT:** Host operations moved behind the Unix-call boundary: TSO control,
unaligned-atomic control, `madvise`, VMA naming, and shared-memory stats
management execute in the native UnixLib when it is available.

**FACT:** The PE side still contains duplicated compatibility paths:

- direct Linux syscall assembly for `prctl`, `madvise`, and `getpid`
  (`Source/Windows/Common/FEXUnixLib.cpp:44-87`);
- legacy `NtSetInformationProcess` TSO and unaligned-atomic calls
  (`:141-169`);
- fallback THP/VMA operations (`:171-209`);
- legacy `NtQueryVirtualMemory`, `/dev/shm`, and Windows section-mapping paths
  for statistics (`:211-288`).

**FACT:** Linux-specific dependencies identified in A2.5C remain. The native
source includes `sys/prctl.h`, calls Linux-specific `prctl` operations, assumes
`MAP_NORESERVE`, links `rt`, and uses POSIX shared memory. The unmodified Darwin
compile still stops first at missing `sys/prctl.h`.

**INFERENCE:** C2 does not need a larger native component graph. It still needs
one small platform port of `FEXUnixLib.cpp`; it does not need a native Mach-O
FEXCore. That narrow build graph is positive, but it provides no native
guest-memory interception hook.

## Newer memory/watch/fault mechanisms

| Mechanism | Granularity | Host-protection assumption | JIT-translated accesses | Native ARM64EC accesses | Enforcement | Reusable without broad opcode instrumentation? |
|---|---|---|---|---|---|---|
| Developer read/write watch | Exact watched byte addresses and access width | None; it is software metadata | Only ordinary decoded operands passing through `LoadSource_WithOpSize` / `StoreResult_WithOpSize` | No | Compile-time-disabled software logging | No; bypass families remain |
| Developer guest single-step | Guest RIP or guest RIP range | None | Yes; forces one-instruction compilation | Does not single-step arbitrary native Wine memory access | JIT control-flow mechanism | No for native page enforcement |
| JIT guard page | One `FEX_PAGE_SIZE` (4 KiB) internal guard region | Fault must identify that internal page | Handles FEX JIT stack/guard recovery | Not a guest-permission mechanism | Hardware fault plus FEX long jump | No |
| Windows executable/SMC tracking | 4 KiB FEX intervals/pages | Current write trapping expects useful page protection | Yes | Native writes can fault only if host protection is restrictive | Hardware trap plus exact FEX invalidation | Not on a permissive mixed 16 KiB host page |
| ImageTracker/code-cache loading | Image sections and 4 KiB code-cache pages | Windows allocation/protection APIs | Loads and enables translated cache data | EC code is marked for native execution | Mapping and code-cache metadata | No data-access enforcement |
| Wine Darwin ARM64 fault dispatch | Host fault address plus ARM64 PC/register/ESR state | A hardware fault must occur | Can dispatch faults raised by generated code | Can observe native faults | POSIX signal and Windows exception construction | Classification only; allowed-access resume remains unsolved |

Developer watch source anchors:

- `Context.h:68` sets `BLOCK_DEBUGGING = false`.
- `Context.h:247-334` stores exact watch addresses and guest single-step
  addresses/ranges.
- `Core.cpp:366-374,834-844` shows manual developer configuration and
  one-instruction compilation.
- `OpcodeDispatcher.cpp:4236-4240,4462-4468,4599-4605` computes and logs
  watched load/store addresses.

**FACT:** This is developer diagnostics, not a runtime permission system. It
does not call `mprotect`, does not deliver Windows protection exceptions, and
does not cover native ARM64EC.

**FACT:** Post-`FEX-2607` main adds single-step ranges, but not a permission
abstraction. None of the audited mechanisms makes a Darwin implementation
independent of the guest-memory handlers or native-access problem.

## Updated memory integration-point count

The recount is identical in `FEX-2607` and current main:

| Backend file | Guest-memory handlers | Count |
|---|---|---:|
| `FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp` | `LoadMem` through `VLoadNonTemporal` | 28 |
| `FEXCore/Source/Interface/Core/JIT/AtomicOps.cpp` | `CASPair` through `AtomicFetchNeg`, excluding telemetry | 10 |
| Total coverage/audit surface | | **38** |

Answers to the milestone questions:

A. **FACT:** All 38 remain independent backend handlers for complete coverage.
They are not 38 wholly separate designs, but each family must preserve its
width, lanes, fault ordering, partial-completion, and atomic semantics.

B. **FACT:** No newer central memory-permission abstraction exists.

C. **FACT:** Two frontend functions,
`LoadSource_WithOpSize` and `StoreResult_WithOpSize`, are useful common
aggregation points for ordinary decoded memory operands. They can host a
classification/check for the majority of ordinary scalar/vector operands.

D. **FACT:** Direct IR/emitter paths bypass those two functions. Families
include atomic RMW/CAS, stack push/pop, string and bulk `MemSet`/`MemCpy`,
cache-line operations, prefetch, vector element/masked/gather operations,
non-temporal operations, pair operations, TSO variants, and several x87/vector
state transfers.

E. **INFERENCE:** A central host-page `MIXED` classification test could cover
the majority of translated ordinary accesses with one shared fast-path
primitive. It cannot establish complete correctness without auditing and
integrating the bypass families.

**Updated estimate:** **38 true backend coverage points, plus two useful
frontend aggregation points.** The old count remains valid. The two frontend
points reduce duplicated ordinary-operation code but do not reduce the
correctness count to two.

## Native ARM64EC guest-pointer analysis

### Concrete transition trace

```text
x86-64 translated caller
  RCX/RDX/R8/R9 contain arguments, including guest virtual addresses
        |
        | FEX static ARM64EC register mapping
        | RCX->x0, RDX->x1, R8->x2, R9->x3
        v
branch target is classified with the EC-code bitmap
        |
        | EC target
        v
ExitFunctionEC / native entry thunk
        |
        | pointer value is not transformed or validated
        v
native Wine ARM64EC function
        |
        | ordinary ARM64 load/store
        v
same Windows/guest virtual address
        |
        v
native return / EC dispatcher / translated caller
```

FEX source evidence:

- `Arm64Emitter.cpp:118-139` maps the x86 static register order to ARM64EC
  registers `x8, x0, x1, ... x2, x3`, matching RAX, RCX, RDX, ... R8, R9.
- `BranchOps.cpp:81-88` and `Dispatcher.cpp:150-167` query the EC-code bitmap,
  restore the guest stack, and branch to `ExitFunctionEC`.
- `Module.S:54-97` clears simulation state and branches to the native entry
  thunk. It does not inspect argument pointers.
- `Module.cpp:410-476` independently documents the same x86-to-ARM64EC
  register mapping when packing a context: RCX to `X0`, RDX to `X1`, R8 to
  `X2`, and R9 to `X3`.

Concrete Wine dereference evidence:

- Wine 11.0 `dlls/ntdll/Makefile.in:44` includes `string.c`.
- `dlls/ntdll/ntdll.spec:568,1668-1669` exports `RtlCopyMemory` and `memcpy`.
- `tools/winebuild/parser.c:536-538` makes x86-64 export selection imply
  ARM64EC.
- `dlls/ntdll/string.c:104-120` implements `memcpy` by dereferencing `src` and
  `dst`.
- `string.c:197-247` directly stores through `dst` in `memset`.
- `string.c:255-320` forwards `RtlCopyMemory`, `RtlMoveMemory`,
  `RtlFillMemory`, and `RtlZeroMemory` to those routines and directly reads or
  writes caller pointers in the comparison/fill helpers.

**FACT — decisive answer:** Yes. Native ARM64EC Wine code can directly
dereference an arbitrary guest pointer. `memcpy`/`RtlCopyMemory` and
`memset`/`RtlFillMemory` are concrete interfaces, not a theoretical
possibility.

## Mixed-page native-access analysis

For one host page:

```text
16 KiB host page
  guest0 = RW
  guest1 = NOACCESS
  guest2 = R
  guest3 = RX
```

If the host mapping remains permissive enough for `guest0`, a native load or
store through a pointer into `guest1` does not enter FEX's JIT and does not
fault merely because Wine's 4 KiB metadata says `NOACCESS`.

Audit of plausible interception points:

| Interception point | Finding |
|---|---|
| Wine-side checks before dereference | **FACT:** No generic check exists; the concrete ntdll memory routines dereference directly |
| FEX transition/dispatcher | **FACT:** Checks code identity/transition state, not pointer arguments or pointee ranges |
| Hardware fault | **FACT:** Works only when the entire 16 KiB host page is restrictive enough to fault |
| UnixLib hooks | **FACT:** Six services contain no memory-access mediation |
| Compiler instrumentation | **INFERENCE:** Could add checks only if all relevant Wine/native code is compiled with complete instrumentation; that is pervasive and does not automatically cover every native module |
| POSIX signal/Mach exception | **FACT/UNKNOWN:** Signals provide useful fault state; no inspected FEX Mach-exception implementation supplies the missing resume protocol |
| Temporary coarse unprotect plus resume | **INFERENCE:** Makes the denied sibling subpage accessible process-wide during the window; correct concurrency and reprotection are not established |
| Existing upstream design | **FACT:** None was found in the inspected tag or current main |

**INFERENCE:** For native code, the choice is currently between an incorrectly
permissive mapping and a restrictive mapping that traps allowed accesses but
lacks a bounded, race-safe resume mechanism.

## Darwin fault/resume feasibility

Wine 11.0 supplies useful Darwin ARM64 primitives:

- `dlls/ntdll/unix/signal_arm64.c:107-123` exposes general registers, SP, PC,
  PSTATE, and ESR from Darwin `ucontext_t`.
- `signal_arm64.c:280-310` saves and restores PC, SP, PSTATE, GPRs, and FPU
  state.
- `signal_arm64.c:1070-1084` maps ESR to execute/read/write, records
  `siginfo->si_addr`, calls `virtual_handle_fault`, and otherwise builds an
  exception.
- `signal_arm64.c:1399-1421` installs handlers including `SIGTRAP`,
  `SIGSEGV`, and `SIGBUS`.

**FACT:** Darwin therefore provides enough state to identify the exact
faulting guest address, native PC, and requested execute/read/write category,
and to modify state before returning.

Wine's current handling is host-page coarse:

- `dlls/ntdll/unix/virtual.c:4543` rounds the address with
  `host_page_mask`.
- `virtual.c:4558-4567` clears GUARD and changes protection for
  `host_page_size`.
- `virtual.c:4569-4590` handles write-watch and reprotection at
  `host_page_size`.

**FACT:** This Mac's host page is 16 KiB; ordinary `mprotect` cannot assign
different permissions to its four 4 KiB subregions, as established by A2.5D.

### Allowed-access resume problem

After a conservative mapping faults on an access that 4 KiB metadata says is
allowed, one of the following is required:

1. **Temporarily unprotect, execute one native instruction, trap, and
   reprotect.**
   - **UNKNOWN:** No inspected Wine/FEX Darwin source proves that setting
     ARM64 PSTATE single-step in a signal context yields the required reliable
     per-thread protocol in this stack.
   - **INFERENCE:** Even if single-step works, `mprotect` changes the mapping
     process-wide. Other threads can touch the denied 4 KiB sibling while the
     16 KiB page is permissive. A per-thread trap alone cannot close that race.

2. **Emulate the faulting ARM64 instruction and advance PC without
   unprotecting.**
   - **FACT:** FEX has a specialized unaligned-access helper, not a general
     decoder/emulator for every native scalar, pair, vector, exclusive, LSE
     atomic, and compiler-generated memory operation.
   - **INFERENCE:** Building that coverage is a second instruction-emulation
     architecture with difficult atomic and memory-order guarantees.

3. **Stop every competing thread during a temporary-unprotect window.**
   - **UNKNOWN:** No safe protocol for suspending all relevant Wine threads
     from this fault path exists in the inspected source.
   - **INFERENCE:** Such a protocol would be high-risk and unsuitable for a
     common game-runtime memory path.

4. **Instrument every native access before execution.**
   - **INFERENCE:** This moves the problem into Wine and every relevant native
     ARM64EC module, requiring pervasive compiler/runtime coordination.

**INFERENCE — feasibility result:** Fault *classification* and denied-access
exception delivery appear feasible. Correctly resuming all allowed native
accesses while preserving sibling 4 KiB protections and concurrency does not
have a bounded design in current public source.

## Candidate architectures

| Design | Correctness risk | Implementation size | Hot-path overhead | Complexity | Concurrency risk | Result |
|---|---|---|---|---|---|---|
| A — translated-JIT checks only | Critical: native ARM64EC bypass is proven | Prior 750-1,350 implementation lines before tests | One classification branch/test on translated dynamic memory operations; mixed accesses slower | Medium-high | Metadata/protection races remain | Rejected |
| B — JIT checks plus native ARM64EC compiler instrumentation | High: completeness across Wine and all native modules is unproven | Unbounded from this audit; necessarily beyond the prior estimate and across Wine + FEX | Checks on native as well as translated accesses | Very high | High during protection and metadata updates | Rejected |
| C — conservative hardware protection plus native fault/emulation | High: allowed-access resume and arbitrary instruction semantics unresolved | Unbounded; a general ARM64 memory emulator or global thread protocol is multi-component work | Potential fault/signal/emulation on every native access to a mixed host page | Very high | Critical with process-wide protection windows | Rejected |
| D — upstream architecture | No qualifying design found | N/A | N/A | N/A | N/A | Absent |

**Updated implementation-size estimate:** The A2.5E estimate of 750-1,350
implementation lines covers only translated access metadata/checking and slow
results. It is now known to be incomplete. There is no defensible bounded
replacement estimate because the smallest complete candidate additionally
requires pervasive Wine/native instrumentation or general ARM64 fault
emulation plus cross-thread synchronization. The credible scope is
multi-component and beyond the prior range; assigning a precise line count
before a native mechanism exists would be fabrication.

## Complexity and performance risk

- **Translated fast path:** medium risk. Uniform pages can stay direct, but
  dynamic guest memory operations still need a mixed-host-page classification
  test. The 38-handler audit remains.
- **Translated mixed path:** high risk. Pair, vector masked/gather, bulk,
  non-temporal, atomic, cross-page, and partial-fault semantics need explicit
  coverage.
- **Native permissive path:** unacceptable correctness risk. `NOACCESS`,
  GUARD, write-watch, and SMC restrictions can be bypassed.
- **Native conservative path:** unacceptable performance/concurrency risk
  without new evidence. Common native accesses to mixed pages may enter the
  signal/exception slow path, and temporary unprotection is process-wide.
- **Combined architecture:** very high complexity. Correctness crosses Wine
  logical protection, Darwin host protection, FEX metadata/JIT, native
  ARM64EC, exception delivery, and thread synchronization.

No benchmark numbers are claimed. Real mixed-page frequency and the translated
classification-test cost remain **UNKNOWN**, but the NO-GO does not depend on
either: the demonstrated native correctness gap is already decisive.

## SMC, GUARD, NOACCESS, and write-watch impact

**SMC**

- **FACT:** FEX keeps logical 4 KiB executable ranges and invalidates the exact
  4 KiB page in `InvalidationTracker.cpp:46-83,219-245`.
- **INFERENCE:** Translated mixed-page stores could call that exact
  invalidation path before writing.
- **INFERENCE:** A native writer on a permissive mixed host page bypasses the
  trap. A conservative page can trap it, but temporarily unprotecting the
  16 KiB page reintroduces the sibling-page race. Exact SMC remains unresolved
  for native writes.

**GUARD**

- **FACT:** One-shot 4 KiB GUARD state is representable in Wine metadata.
- **FACT:** Current Wine fault handling clears at `host_page_size`, which is
  16 KiB here.
- **INFERENCE:** Delivering a guard exception for the exact faulting subpage is
  possible after classification; safely resuming an allowed native access
  after guard handling has the same unresolved protection problem.

**NOACCESS**

- **FACT:** Translated checks can deny the exact 4 KiB subpage before issuing
  the host access.
- **FACT:** Native access bypasses those checks.
- **INFERENCE:** A permissive mixed mapping violates NOACCESS; a conservative
  mapping faults allowed neighbours and requires the missing resume path.

**Write-watch**

- **FACT:** The logical dirty bit can remain 4 KiB precise.
- **INFERENCE:** Native first-write detection on a mixed page has the same
  permissive-bypass versus conservative-resume conflict.

## Rebuild observations

No source patches were applied. The existing isolated
`llvm-mingw-20250920-ucrt-macos-universal` toolchain was used with CMake 4.4.0,
Unix Makefiles, and the prior A2.5B minimal target configuration.

### `FEX-2607`

```text
FEX version: FEX-2607
FEX commit: 1cc4b93e7a71c883ec021b71359f136394dc1f3c
[100%] Built target arm64ecfex
```

Artifact:

```text
.awiline-dev/research/a2.5/build-f2607-arm64ec/Bin/libarm64ecfex.dll
size: 5111808 bytes
SHA-256: 59bea6ac3209217c0c6c6e1278eee80e41d013486bf063b6937a5b2ecc578ccd
LLVM format: COFF-ARM64EC
machine: IMAGE_FILE_MACHINE_ARM64EC
```

### Current main

```text
FEX version: FEX-2607-314-g7a3fdef
FEX commit: 7a3fdefafba15c4856a6e1cbaf0cfdb236369515
[100%] Built target arm64ecfex
```

Artifact:

```text
.awiline-dev/research/a2.5/build-fmain-arm64ec/Bin/libarm64ecfex.dll
size: 5132288 bytes
SHA-256: ab7563e5d453ddd23c91150f07b60e74299a688124be337dbf73b04269a5fd56
LLVM format: COFF-ARM64EC
machine: IMAGE_FILE_MACHINE_ARM64EC
```

Retained warnings include the known range-v3 CMake warnings, bundled
musl-derived unused/pointer-sign warnings, ARM64EC disallowed-register warnings
for `x23`/`x24`/`x28`, ignored `-static-libgcc`/`-static-libstdc++` arguments,
and two LLD `LNK4217` warnings. Current main additionally reported an unused
host-feature helper. These builds prove compilation/linking only; neither DLL
was loaded or executed.

### Native UnixLib without patches

Both `FEX-2607` and current main configured their standalone native UnixLib
target successfully with Apple Clang 21.0.0. Both stopped at the same first
Darwin compile boundary:

```text
Source/Windows/UnixLib/FEXUnixLib.cpp:7:10:
fatal error: 'sys/prctl.h' file not found
```

**OBSERVATION:** The newer source builds exactly as far as A2.5C predicted
without its small portability patch. No attempt was made to port past this
failure.

## Optional standalone native-access model

**NOT PERFORMED.**

The milestone allowed a model only if source analysis first identified a
credible fault/resume design. It did not. A single-thread model could
demonstrate the already-known ability to receive a fault, inspect
`ucontext_t`, temporarily change a 16 KiB mapping, and resume. It could not
prove process-wide race safety, arbitrary ARM64 instruction coverage, Windows
atomic/fault ordering, or complete native-module coverage. Performing it would
not distinguish the leading blocker from the alternatives and could create a
misleading positive result.

## GO / NO-GO decision

### RED — NO-GO

Public/current architecture makes an independent Darwin FEX port an
unreasonable Awiline scope today.

The decisive chain is evidence-backed:

1. Native ARM64EC receives unchanged x86 argument pointers.
2. Native Wine code directly dereferences those pointers.
3. FEX JIT checks cannot see those accesses.
4. A permissive 16 KiB mapping cannot enforce a stricter 4 KiB sibling.
5. A conservative mapping can fault, but current public source has no bounded,
   race-safe mechanism to resume every allowed native access.
6. The remaining candidates require pervasive Wine instrumentation or major
   Wine+FEX memory/fault architecture work.

This conclusion does not depend on the UnixLib compile issue and is not
softened by the successful `arm64ecfex` builds.

## What evidence could change the decision

One upstream, production-quality mechanism could reopen the gate if it
demonstrates all of the following together:

- native ARM64EC accesses to guest addresses are intercepted without
  instrumenting every Wine/native module;
- allowed accesses on conservatively protected mixed host pages resume without
  making denied siblings concurrently accessible;
- scalar, pair, vector, exclusive, and LSE atomic operations preserve Windows
  fault and ordering semantics;
- exact 4 KiB SMC, GUARD, NOACCESS, and write-watch behavior is retained;
- uniform pages remain direct;
- real game workloads show that mixed-page slow paths are acceptably rare or
  cheap;
- no SIP, Gatekeeper, entitlement, or other system-security bypass is needed.

A narrowly documented Darwin/ARM64 per-thread protection primitive that avoids
process-wide unprotection, or an upstream FEX/Wine native access mediator with
complete coverage, would be material new evidence. Merely proving that a
single-thread signal handler can unprotect and resume would not change the
decision.

## Verification commands

Significant commands executed for A2.5F included:

```bash
git ls-remote https://github.com/FEX-Emu/FEX.git \
  refs/tags/FEX-2607 'refs/tags/FEX-2607^{}' refs/heads/main

git -C .awiline-dev/research/a2.5/FEX-main \
  rev-list --left-right --count FEX-2607...main

git -C .awiline-dev/research/a2.5/FEX-main \
  diff --stat FEX-2607..main -- FEXCore Source/Windows

git submodule update --init --depth 1 \
  External/fmt External/range-v3 External/rpmalloc \
  External/unordered_dense External/xxhash Source/Common/cpp-optparse

PATH="/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/toolchains/llvm-mingw-20250920-ucrt-macos-universal/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
/opt/homebrew/bin/cmake --fresh \
  -S /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX-2607 \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-f2607-arm64ec \
  -G "Unix Makefiles" \
  -DCMAKE_MAKE_PROGRAM=/usr/bin/make \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_TOOLCHAIN_FILE=/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX-2607/Data/CMake/toolchain_mingw.cmake \
  -DMINGW_TRIPLE=arm64ec-w64-mingw32 \
  -DCMAKE_INSTALL_PREFIX=/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/install-f2607-arm64ec \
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

PATH="/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/toolchains/llvm-mingw-20250920-ucrt-macos-universal/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
/opt/homebrew/bin/cmake \
  --build /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-f2607-arm64ec \
  --target arm64ecfex \
  --parallel 8

# The same configure/build options were repeated with:
#   source: .awiline-dev/research/a2.5/FEX-main
#   build:  .awiline-dev/research/a2.5/build-fmain-arm64ec

/opt/homebrew/bin/cmake --fresh \
  -S /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/FEX-2607/Source/Windows/UnixLib \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-f2607-unixlib-darwin \
  -G "Unix Makefiles" \
  -DCMAKE_MAKE_PROGRAM=/usr/bin/make \
  -DCMAKE_CXX_COMPILER=/usr/bin/clang++ \
  -DCMAKE_BUILD_TYPE=Release

/opt/homebrew/bin/cmake \
  --build /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/build-f2607-unixlib-darwin \
  --target arm64ecfex_unixlib \
  --clean-first \
  --parallel 8

# The standalone UnixLib configure/build was repeated for FEX-main.

rg -n '^DEF_OP\(' \
  FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp \
  FEXCore/Source/Interface/Core/JIT/AtomicOps.cpp

file .awiline-dev/research/a2.5/build-f2607-arm64ec/Bin/libarm64ecfex.dll
file .awiline-dev/research/a2.5/build-fmain-arm64ec/Bin/libarm64ecfex.dll
shasum -a 256 .awiline-dev/research/a2.5/build-f2607-arm64ec/Bin/libarm64ecfex.dll
shasum -a 256 .awiline-dev/research/a2.5/build-fmain-arm64ec/Bin/libarm64ecfex.dll

git -C .awiline-dev/research/a2.5/FEX-2607 status --short --branch
git -C .awiline-dev/research/a2.5/FEX-main status --short --branch
git check-ignore -v .awiline-dev/research/a2.5/FEX-2607
git status --short --branch
```

The first sandboxed submodule fetch attempt could not resolve GitHub; the same
Git command was rerun with approved network access. No package installation
occurred.

## Scope confirmation

- Packages installed: **NONE**
- FEX/Wine/Windows PE runtime execution: **NONE**
- FEX source modifications: **NONE**
- Wine source modifications: **NONE**
- Awiline production source/test/CMake modifications: **NONE**
- Wine prefix creation or modification: **NONE**
- SIP/Gatekeeper/system setting changes: **NONE**
- Standalone native-access model: **NOT PERFORMED**
- Research clones, submodules, build trees, and artifacts remain under
  Git-ignored `.awiline-dev/`
