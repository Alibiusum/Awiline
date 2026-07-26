# A2.5D Apple Silicon Darwin Runtime Primitives

Verification date: 2026-07-26

## Evidence labels

- **FACT** — directly established by source, platform documentation, version
  control, or static artifact inspection.
- **OBSERVATION** — output produced by the standalone native arm64 experiments.
- **INFERENCE** — a bounded conclusion drawn from facts and observations.
- **UNKNOWN** — not established by A2.5D.

## Executive conclusion

Classification: **YELLOW**

| Primitive | Result |
|---|---|
| D1 JIT/W^X | PASS |
| D2 x18 preservation | PASS |
| D3 4 KiB guest protection | FAIL |

**OBSERVATION:** A normal native arm64 process allocated a `MAP_JIT` mapping,
used the supported per-thread JIT write-protection API, executed a generated
function returning `0x1234`, changed the function, and executed it again
returning `0x5678`. No security setting or code-signing entitlement was changed
to obtain this result.

**OBSERVATION:** The same generated function avoided `x18`. Across 100,000
native-to-generated-to-native calls on one thread, the value read from `x18`
was unchanged before and after every call.

**OBSERVATION:** The measured Darwin VM page size is 16,384 bytes. Darwin did
not allow independent hardware protection of a 4 KiB region inside that host
page. A 4 KiB request beginning at the host-page boundary succeeded but affected
the entire 16 KiB host page; a request beginning 4 KiB inside it failed with
`EINVAL`.

**INFERENCE:** D1 and D2 remove two possible fundamental objections to a
Darwin FEX backend, within the narrow conditions tested. D3 proves that direct
4 KiB `mprotect()` calls cannot implement guest-page protection semantics on
this machine. A host-page abstraction with 4 KiB shadow metadata and additional
fault or software handling is required. That is meaningful platform work, but
the experiment does not prove the approach impossible.

No Wine, FEX component, Windows PE file, prior research library, or Wine prefix
was executed or changed.

## Platform facts

| Item | Observed value |
|---|---|
| macOS | 26.5.2 |
| macOS build | 25F84 |
| Hardware architecture | arm64 |
| `getconf PAGESIZE` | 16384 |
| `sysctl -n hw.pagesize` | 16384 |
| Native `sysconf(_SC_PAGESIZE)` | 16384 |
| Native `getpagesize()` | 16384 |
| Apple Clang | 21.0.0 (`clang-2100.1.1.101`) |
| Compiler target | `arm64-apple-darwin25.5.0` |

**OBSERVATION:** The D1/D2 and D3 executables independently reported matching
values from `sysconf(_SC_PAGESIZE)` and `getpagesize()`.

**FACT:** The guest architectural page used by FEX remains 4,096 bytes.
`FEXCore/include/FEXCore/Utils/TypeDefines.h` deliberately defines
`FEX_PAGE_SIZE = 4096` and `FEX_PAGE_SHIFT = 12`.

**FACT:** The host Darwin VM page measured on this machine is 16,384 bytes.

These are separate concepts. A2.5D did not change either value and does not
recommend replacing FEX's guest-semantic 4 KiB constants with 16 KiB.

## Research workspace and build

All test source and generated files are under:

```text
.awiline-dev/research/a2.5/darwin-primitives/
```

The Awiline repository's `.awiline-dev/` rule ignores this directory.

Research source:

```text
jit_x18_test.cpp
jit_x18_helpers.S
page_protection_test.cpp
```

Generated native executables:

```text
jit_x18_test
page_protection_test
```

Both executables were statically inspected with `file` and reported:

```text
Mach-O 64-bit executable arm64
```

Exact D1/D2 compile command:

```bash
/usr/bin/clang++ -std=c++20 -arch arm64 -O2 \
  -Wall -Wextra -Wpedantic \
  -o /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test \
  /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test.cpp \
  /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_helpers.S
```

Exact D3 compile command:

```bash
/usr/bin/clang++ -std=c++20 -arch arm64 -O2 \
  -Wall -Wextra -Wpedantic \
  -o /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/page_protection_test \
  /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/page_protection_test.cpp
```

Both compile commands completed with exit code 0 and no compiler diagnostics.
No third-party library was used.

## D1 JIT/W^X

Result: **PASS**

### Documented mechanism

The installed macOS SDK declares:

- `MAP_JIT` in `sys/mman.h`;
- `pthread_jit_write_protect_np()` and
  `pthread_jit_write_protect_supported_np()` in `pthread.h`;
- `sys_icache_invalidate()` in `libkern/OSCacheControl.h`.

Apple's
[Porting just-in-time compilers to Apple silicon](https://developer.apple.com/documentation/apple-silicon/porting-just-in-time-compilers-to-apple-silicon)
describes `MAP_JIT`, per-thread write-versus-execute protection, and instruction
cache invalidation. It states that the JIT entitlement is required for an app
that adopts the Hardened Runtime; the standalone research executable did not
adopt that runtime.

### Allocation

The exact allocation request was:

```text
mmap(
  nullptr,
  16384,
  PROT_READ | PROT_WRITE | PROT_EXEC,
  MAP_PRIVATE | MAP_ANON | MAP_JIT,
  -1,
  0)
```

Observed numeric values:

```text
protection flags = 0x7
mapping flags    = 0x1802
MAP_JIT          = 0x800
```

Observed result:

```text
PTHREAD_JIT_WRITE_PROTECT_SUPPORTED=1
MAP_JIT_RESULT=SUCCESS
MAP_JIT_ERRNO=0
```

The executable was linker-signed ad hoc. `codesign` reported flags
`adhoc,linker-signed` and no entitlements. No signing command or entitlement
change was used.

### Transition and cache sequence

The exact sequence for each generated payload was:

```text
pthread_jit_write_protect_np(0)
memcpy(mapping, payload, 16)
sys_icache_invalidate(mapping, 16)
pthread_jit_write_protect_np(1)
call generated function
```

The mapping retained its `MAP_JIT` allocation. D1 used the documented
per-thread write-protection transition rather than repeatedly changing the
mapping with `mprotect()`.

### Generated payload and results

The generated function used four arm64 instructions:

```text
mov  w9, #constant
add  w10, w9, #7
sub  w0, w10, #7
ret
```

Payload one:

```text
52824689 11001d2a 51001d40 d65f03c0
```

Payload two:

```text
528acf09 11001d2a 51001d40 d65f03c0
```

Observed runtime output:

```text
FIRST_EXECUTION_RESULT=0x1234
FIRST_EXECUTION_EXPECTED=0x1234
SECOND_EXECUTION_RESULT=0x5678
SECOND_EXECUTION_EXPECTED=0x5678
D1_RESULT=PASS
MUNMAP_RESULT=0
HARNESS=PASS
```

**OBSERVATION:** Successful allocation alone was not used as the criterion.
Both generated versions actually executed and returned their exact expected
values after the required cache invalidation.

**INFERENCE:** The documented Darwin JIT mechanism is viable for a normal,
non-hardened native process on this machine without weakening global security
policy.

**UNKNOWN:** A2.5D does not establish the correct packaging and entitlement
policy for a future hardened Awiline application. It also does not prove that
FEX's current shared code-buffer implementation performs the required
thread-local transitions.

## D2 x18 preservation

Result: **PASS**

The native helper reads `x18` with:

```asm
mov x0, x18
ret
```

It never writes to `x18`. The helper exists only to observe the reserved
register before and after each generated-code call.

The payload reference was disassembled from the test Mach-O:

```text
_jit_payload_reference_v1:
mov w9, #0x1234
add w10, w9, #0x7
sub w0, w10, #0x7
ret

_jit_payload_reference_v2:
mov w9, #0x5678
add w10, w9, #0x7
sub w0, w10, #0x7
ret
```

The executable also byte-compared these reference instructions with the bytes
copied to the JIT mapping before execution.

**FACT:** Neither generated payload names or encodes register 18. They exercise
`w9`, `w10`, `w0`, and the link register used by `ret`.

Observed runtime output:

```text
X18_INITIAL=0x0
X18_FINAL=0x0
X18_CALLS_COMPLETED=100000
X18_MISMATCH_BEFORE=0x0
X18_MISMATCH_AFTER=0x0
GENERATED_CODE_USES_X18=NO
D2_RESULT=PASS
HARNESS=PASS
```

**OBSERVATION:** `x18` remained unchanged across every one of 100,000
deterministic native-to-generated-to-native calls on the test thread.

**INFERENCE:** A generated arm64 function that follows the tested register
discipline does not inherently disturb Apple's reserved `x18` value.

**UNKNOWN:** This does not prove Wine/ARM64EC TEB correctness. It does not test
Wine transition assembly, FEX dispatchers, callbacks, thread creation, signals,
exceptions, suspension, or a nonzero TEB value.

## D3 4 KiB guest protection

Result: **FAIL**

The driver allocated one 16 KiB anonymous host page with read/write
permissions and divided it conceptually into:

```text
[guest0 4K][guest1 4K][guest2 4K][guest3 4K]
```

Every potentially faulting read or write ran in a separate child process.
The parent used `waitpid()` to distinguish normal exit from signal
termination. The driver never invoked a shell.

On this macOS release, signal 10 is `SIGBUS`.

### Baseline

Before protection changes, child reads and writes in guest0 through guest3 all
exited normally.

### A. Entire host page

Request:

```text
mprotect(base, 16384, PROT_READ)
```

Result:

```text
return = 0
errno  = 0
```

Effective behavior:

| Region | Read | Write |
|---|---|---|
| guest0 | normal exit | SIGBUS |
| guest1 | normal exit | SIGBUS |
| guest2 | normal exit | SIGBUS |
| guest3 | normal exit | SIGBUS |

**OBSERVATION:** The entire host page became read-only, as requested.

### B1. Interior 4 KiB subsection

Request:

```text
mprotect(base + 4096, 4096, PROT_READ)
```

Result:

```text
return = -1
errno  = 22 (EINVAL)
```

After the failed request, child reads and writes in all four subpages exited
normally.

**OBSERVATION:** A guest-page-aligned address is insufficient when it is not
also aligned to the 16 KiB Darwin host page.

### B2. Host-aligned address with 4 KiB length

Request:

```text
mprotect(base, 4096, PROT_READ)
```

Result:

```text
return = 0
errno  = 0
```

Effective behavior:

| Region | Read | Write |
|---|---|---|
| guest0 | normal exit | SIGBUS |
| guest1 | normal exit | SIGBUS |
| guest2 | normal exit | SIGBUS |
| guest3 | normal exit | SIGBUS |

**OBSERVATION:** Although the 4 KiB-length request succeeded syntactically, its
effective protection covered the complete 16 KiB host page. guest1, guest2,
and guest3 were affected along with guest0.

### Separate-state attempt

While the host page was read-only after B2, the driver requested:

```text
mprotect(base + 4096, 4096, PROT_READ | PROT_WRITE)
```

It returned `-1` with `EINVAL`. Writes to guest0, guest1, guest2, and guest3
continued to terminate their isolated children with `SIGBUS`.

Answers to the D3 questions:

1. Darwin cannot independently change protection on a 4 KiB subsection of
   this 16 KiB host page.
2. A host-aligned 4 KiB-length request is rounded effectively to the full
   16 KiB host page.
3. Protecting guest0 affected guest1, guest2, and guest3.
4. `mprotect()` requires the starting address to be aligned to the measured
   16 KiB host page; 4 KiB guest alignment alone is rejected.
5. Separate hardware-enforced 4 KiB protection states cannot coexist inside
   one host page through direct `mprotect()` calls.

The local macOS 26.5 `mprotect(2)` manual independently states that `addr` must
be aligned to the system page size and that protection violations produce
`SIGBUS` or `SIGSEGV`.

The driver completed with:

```text
INTERIOR_4K_INDEPENDENT=NO
ALIGNED_4K_REQUEST_ROUNDED_TO_HOST_PAGE=YES
SEPARATE_4K_STATES_COEXIST=NO
D3_RESULT=FAIL
MUNMAP_RESULT=0
HARNESS=PASS
```

`HARNESS=PASS` means the controlled experiment completed without an
infrastructure error. It does not override the D3 primitive result.

## Optional workaround analysis

This is analysis only. No workaround was implemented.

### Existing Wine host-page aggregation

**FACT:** Wine 11 keeps Windows protection metadata at 4 KiB granularity and
separately obtains the host page size with `sysconf(_SC_PAGESIZE)` on AArch64.

**FACT:** `dlls/ntdll/unix/virtual.c:get_host_page_vprot()` unions the four
4 KiB protection bytes contained in a 16 KiB host page.
`mprotect_range()` rounds the address and length to host-page boundaries before
applying the derived Unix protection.

**INFERENCE:** A Darwin FEX integration can preserve guest-visible 4 KiB state
in shadow metadata and derive a safe host-page protection. Wine already
contains part of this abstraction.

**LIMITATION:** A unioned host protection cannot hardware-enforce a stricter
state for one 4 KiB guest page while a neighboring guest page requires a more
permissive state. For example, one protected guest page cannot remain
hardware-read-only when its sibling must be writable.

### Candidate techniques

| Technique | Bounded assessment |
|---|---|
| Per-4-KiB shadow metadata plus host-page protection union | Necessary and partly present in Wine; meaningful integration work remains for FEX invalidation, SMC, guard, and write-watch decisions. |
| Coarse host-page faults plus software fault attribution | Plausible when the whole host page can be conservatively protected; handlers must inspect 4 KiB metadata and safely resume legitimate neighboring accesses. Correctness and re-fault behavior need design. |
| Instrumented software checks for guest writes | Can express subpage semantics but may affect every translated memory access and create substantial performance and correctness complexity. |
| Separate 16-KiB backing page per 4-KiB guest page | Provides independent host protections but expands storage and breaks direct contiguous guest-address correspondence unless another address-translation layer is introduced. |
| Alias/remap views | Darwin exposes `mach_vm_remap`, but each view still has host-page-granular protection. Aliases can help separate writable and executable views; they do not directly create four independently protected regions at one contiguous guest virtual address. |

Apple documents the available Mach VM mapping and protection primitives under
[Mach VM](https://developer.apple.com/documentation/kernel/mach/mach_vm).
A2.5D did not experimentally test alias mappings.

**INFERENCE:** The smallest credible direction is 4 KiB shadow metadata,
16 KiB host-page aggregation, and explicit handling for cases where hardware
protection is necessarily coarser than guest semantics. This is a meaningful
platform abstraction, not a constant substitution.

**UNKNOWN:** Whether that approach can preserve all FEX SMC, Wine guard-page,
write-watch, and concurrent-thread behavior without unacceptable
instrumentation or repeated faults.

## Security properties

- No `sudo` command was used.
- SIP was not changed.
- Gatekeeper was not changed.
- No hardened-runtime or JIT entitlement was added.
- No code-signing command was used to force JIT execution.
- No global writable-and-executable policy was requested.
- No kernel, debugger, or system configuration was changed.
- JIT writes and execution were separated with
  `pthread_jit_write_protect_np()`.
- Instruction cache invalidation occurred before each generated payload ran.
- Potential protection faults were confined to child processes.
- The generated code returned constants and contained no external payload.
- The test programs used no shell-launch API and mutated no persistent system
  state.

Only these standalone native arm64 research executables ran:

```text
.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test
.awiline-dev/research/a2.5/darwin-primitives/page_protection_test
```

## What this proves

- **FACT:** The actual host VM page size on this machine is 16,384 bytes.
- **FACT:** The supported Darwin `MAP_JIT` and per-thread write-protection
  mechanism can execute and modify a tiny generated arm64 function in a normal
  native process without security-setting changes.
- **FACT:** The tested native/JIT/native transition preserves `x18` when the
  generated code does not reference it.
- **FACT:** Direct `mprotect()` cannot maintain independent 4 KiB hardware
  protection states inside one 16 KiB Darwin host page.
- **FACT:** A syntactically successful 4 KiB-length request can affect
  neighboring guest subpages; effective access testing is required.

## What this does not prove

A2.5D does not prove:

- that Wine or any FEX component loads or runs on Darwin arm64;
- that the A2.5B PE artifact or A2.5C UnixLib works at runtime;
- that Wine's ARM64EC TEB value in `x18` is established or preserved;
- that `x18` survives signals, exceptions, callbacks, or cross-thread events;
- that a hardened Awiline product has its final JIT signing and entitlement
  policy;
- that FEX's code cache performs correct thread-local JIT transitions;
- that a 4 KiB shadow-protection design is complete or fast enough;
- that guard pages, write-watch, self-modifying code, or concurrent protection
  changes are correct;
- that Linux signal, futex, `prctl`, CPU-discovery, or UnixLib runtime blockers
  from A2.5C are solved;
- that any x86 or Windows instruction was translated or executed;
- that games run or that Rosetta can be removed.

## Impact on FEXCore Darwin port

**D1 impact:** The operating system provides a viable JIT primitive. A Darwin
backend still needs to replace FEX's current broad RWX assumption with
`MAP_JIT`, thread-scoped write windows, and instruction-cache invalidation. A
future hardened application also needs an explicit, reviewed entitlement and
callback policy.

**D2 impact:** FEX ARM64EC's existing exclusion of `x18` from generated-code
allocation is consistent with the successful standalone transition. The real
Wine/ARM64EC TEB transition remains a separate ABI problem.

**D3 impact:** A direct 4 KiB-to-`mprotect()` implementation is invalid on this
host. The Darwin integration must keep guest architectural state at 4 KiB while
coordinating host protection at 16 KiB. FEX's global guest page constants must
not be changed to 16 KiB.

**INFERENCE:** D3 is now the most important lower-level design constraint. It
does not require porting ordinary Linux FEXCore first, but it must be addressed
before claiming correct SMC and protection behavior for the Wine backend.

## Reproducibility commands

Platform queries:

```bash
sw_vers
uname -m
getconf PAGESIZE
sysctl -n hw.pagesize
/usr/bin/clang++ --version
```

Static inspection:

```bash
file /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test
file /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/page_protection_test
codesign -d --verbose=4 /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test
codesign -d --entitlements - /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test
otool -tvV /Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test
```

Permitted standalone native execution:

```bash
/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/jit_x18_test
/Users/alibi/Documents/Awiline/.awiline-dev/research/a2.5/darwin-primitives/page_protection_test
```

The programs resolve no project path from the current working directory. They
use no external input and return exit code 0 only when their harness checks
complete successfully.

## A2.5E recommendation

Do not execute Wine, FEX, or Windows PE as the next step.

Perform one isolated **4 KiB guest-protection model spike**:

1. represent four independent 4 KiB guest protection states inside one 16 KiB
   host-page record;
2. derive the effective host protection exactly as Wine does;
3. model write-watch, guard, and self-modifying-code decisions when neighboring
   guest pages differ;
4. determine whether coarse host faults plus metadata can preserve correctness
   without instrumenting every translated memory access.

Keep that model standalone and ignored. Proceed toward a FEXCore Darwin
integration only if the model identifies a bounded, testable fault-handling
contract.
