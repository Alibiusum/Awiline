# A2.5E 4 KiB Guest Memory Semantics on 16 KiB Darwin Pages

Verification date: 2026-07-26

Research baselines:

- A2.5C: `535daca162dc8dae68ae38bb55f238aeea7f6e23`
- A2.5D: `e4072b788ff7c33efb51ca2786ace228d7a2aa02`
- Inspected FEX revision: `7a3fdefafba15c4856a6e1cbaf0cfdb236369515`
- Wine source: Wine 11.0 under `.awiline-dev/sources/wine-11.0`

## Evidence labels

- **FACT** — directly established by source, version control, or static
  inspection.
- **OBSERVATION** — output from the standalone A2.5E prototype.
- **INFERENCE** — a bounded conclusion drawn from facts and observations.
- **UNKNOWN** — not established by A2.5E.

## Executive conclusion

Classification: **YELLOW**

| Result | Status |
|---|---|
| E1 — 4K shadow metadata | PASS |
| E2 — uniform-page hardware fast path | PASS |
| E3 — mixed-page software enforcement | PASS |
| E4 — SMC feasibility | PARTIAL |
| E5 — guard/noaccess feasibility | PARTIAL |
| E6 — write-watch feasibility | PARTIAL |
| E7 — practical FEX JIT integration | PARTIAL |

**FACT:** Wine already separates the Windows page size from the host page
size. Windows pages are fixed at 4,096 bytes, while `host_page_size` is read
from `sysconf(_SC_PAGESIZE)`. Wine stores one logical protection byte per
4 KiB page, but `get_host_page_vprot()` unions all protection bytes contained
by a host page before `mprotect_range()` applies host protection.

**OBSERVATION:** The A2.5E standalone model preserved independent READ, WRITE,
EXECUTE, NOACCESS, GUARD, WRITE_WATCH, and CODE state for four 4 KiB guest
pages within one 16 KiB host page. All deterministic tests passed.

**INFERENCE:** Correct translated-x86 behavior is technically achievable
without turning every uniform-page access into a full 4 KiB permission lookup.
A compact host-page classification can send uniform pages directly to native
memory access and send only mixed pages to exact guest-subpage validation.
Dynamic guest addresses still require a cheap host-page mixed-state test in
generated code unless a stronger safe classification is proven.

**INFERENCE:** This is not GREEN because FEX does not have one universal memory
operand hook. The AArch64 backend contains 28 guest-memory handlers in
`MemoryOps.cpp` and 10 in `AtomicOps.cpp`; the three shared address-operand
builders cover only a subset. In addition, native ARM64EC/Wine code can access
the same Windows address space without passing through FEX's x86 JIT. Exact
mixed-page behavior for that native path, concurrency during protection
changes, atomics, and Windows exception delivery has not been proven.

**UNKNOWN:** The frequency of mixed 16 KiB pages in real games and the cost of
the generated mixed-state test are not measured.

No Wine, FEX component, Windows PE file, prior research library, or Wine prefix
was executed or changed.

## FEX 4 KiB dependency map

The inspected uses divide into guest architectural semantics and unrelated
internal allocation granularity. A `4096` constant was not treated as host VM
granularity merely because it appeared in allocator or code-buffer code.

| Mechanism | Source evidence | Exact 4 KiB hardware required today? | Metadata substitute | Performance / Wine input |
|---|---|---|---|---|
| Architectural page constants | `FEXCore/include/FEXCore/Utils/TypeDefines.h:9-11` defines size 4096, shift 12, and mask | No; these define guest granularity | Keep unchanged | Hot indexing/alignment primitive |
| Wine logical protection | Wine `dlls/ntdll/ntdll_misc.h:52`; `dlls/ntdll/unix/virtual.c:1094-1113` | No for state storage | Already one protection byte per 4 KiB guest page | Wine owns READ/WRITE/EXEC/GUARD/WRITEWATCH state |
| Host protection | Wine `dlls/ntdll/unix/virtual.c:1942-1967` | Yes for current fault-only enforcement | Uniform/mixed classification plus slow path can replace exact host protection on mixed pages | Host `mprotect` stays fast for uniform pages |
| Virtual allocation/protection notifications | Wine `dlls/ntdll/signal_arm64ec.c:602-646,683-699,760-780`; FEX `Source/Windows/ARM64EC/Module.cpp:781-825` | No | Notifications can update shadow classification | Not per memory access; Wine already supplies address, size, and protection |
| Executable-range permission | FEX `Frontend.cpp:91-109`; `Module.cpp:556-558`; `InvalidationTracker.cpp:251-264` | No | Interval metadata already answers logical executability | Checked during decode/translation, not every data access |
| Guest code-page tracking | FEX `Frontend.cpp:1414-1485`; `Core.cpp:919-929` | No | Existing 4 KiB code-page sets and lookup ranges remain valid | Compilation/invalidation path |
| JIT lookup/invalidation | FEX `LookupCache.cpp:27-56`; `LookupCache.h:144,278-284,456` | No | Existing 4 KiB indexing is logical | Hot lookup, but independent of Darwin `mprotect` granularity |
| SMC write trapping | FEX `InvalidationTracker.cpp:219-245,314-375`; `Module.cpp:681-710` | Yes for the current trap-before-write implementation | Mixed-page JIT write checks can identify the exact 4 KiB code page | Writes are hot; slow path should apply only on mixed/code pages |
| Explicit dirty/cache notifications | Wine `signal_arm64ec.c:668-680,988-998`; FEX `Module.cpp:857-881` | No | Existing aligned invalidation accepts exact address/size | Event driven |
| GUARD | Wine `virtual.c:1353-1363,4538-4567` | Yes for current host-fault trigger | Shadow GUARD bit plus pre-access check can select exact 4 KiB page | Rare fault path; exception delivery still required |
| WRITE_WATCH | Wine `virtual.c:1353-1363,2044-2065,4569-4590,6600-6638` | Yes for current write-fault trigger | Per-4 KiB dirty bit is sufficient logically | First write can be slow; reset/query synchronization remains |
| NOACCESS | Wine logical protection plus `get_unix_prot()` at `virtual.c:1353-1363` | Yes for current host-fault enforcement | Mixed-page pre-access denial is logically sufficient | Ordinary accesses to uniform NOACCESS remain hardware faults |
| Fault handling | Wine `virtual.c:4538-4594`; FEX `Module.cpp:665-710` | Current code assumes a useful host fault | Fault address identifies a guest subpage, but allowed native accesses on restrictive mixed mappings need a resume mechanism | Correctness-critical, slow-path only |
| Internal FEX/JIT allocation pages | Examples include `Dispatcher.cpp:37`, `SharedCodeBufferManager.cpp:25-26`, and `JIT.cpp:856-862` | Host-porting issue, not Windows guest permission state | Use host-page-aware allocator helpers | Out of scope for the guest semantic model |

### Guest versus host page size

**FACT:** `FEX_PAGE_SIZE = 4096` is used to align decoded code pages, executable
ranges, and invalidations. Those uses describe x86/Windows guest semantics and
must remain 4 KiB.

**FACT:** On this Mac, `getconf PAGESIZE` returns 16384. A2.5D demonstrated that
Darwin cannot assign independent hardware permissions to the four 4 KiB
subregions of that host page.

**FACT:** Wine's `get_host_page_vprot()` is already a host-granularity adapter,
but it takes a bitwise union. A union is useful for choosing a host mapping; it
does not enforce stricter permissions of individual guest subpages.

## Shadow metadata design

The standalone model uses one host-page record containing four guest-page
records:

```text
HostPage[16 KiB]
  classification: UNIFORM | MIXED
  guest[0]: READ WRITE EXECUTE NOACCESS GUARD WRITE_WATCH CODE dirty
  guest[1]: READ WRITE EXECUTE NOACCESS GUARD WRITE_WATCH CODE dirty
  guest[2]: READ WRITE EXECUTE NOACCESS GUARD WRITE_WATCH CODE dirty
  guest[3]: READ WRITE EXECUTE NOACCESS GUARD WRITE_WATCH CODE dirty
```

The production representation need not copy Wine's full protection state.
Because Wine already owns per-4 KiB protection bytes, a FEX-facing structure
could contain a sparse mixed-host-page bitmap/table, the four effective access
classes, SMC/write-watch flags, and a generation used to synchronize compiled
checks with protection updates.

Required update sequence:

1. Wine completes a successful allocate/protect/free/map operation.
2. Existing ARM64EC callbacks publish the exact address, length, and new
   protection.
3. The 4 KiB logical entries are updated.
4. The containing 16 KiB records are reclassified.
5. Uniform records receive their common Darwin protection.
6. Mixed records receive a documented coarse protection and software
   enforcement policy.
7. Any compiled assumption that changed is invalidated or guarded by a current
   generation/classification lookup.

**UNKNOWN:** The ownership and locking boundary between Wine's `pages_vprot`
and FEX's future classification has not been designed. Duplicating mutable
protection state without a generation protocol would be unsafe.

## Uniform host-page fast path

A host page is uniform when all four guest entries can safely share the same
hardware behavior for the access in question.

Examples:

| Guest entries | Coarse Darwin protection | Fast behavior |
|---|---|---|
| `RW RW RW RW` | `PROT_READ | PROT_WRITE` | Direct reads and writes |
| `R R R R` | `PROT_READ` | Direct reads; hardware-denied writes |
| `RX RX RX RX` | `PROT_READ | PROT_EXEC` | Direct reads/native execute; hardware-denied writes |
| `NOACCESS` × 4 | `PROT_NONE` | Hardware fault |

For translated x86 memory operations with dynamic addresses, the proposed fast
sequence is:

```text
guest address
  -> lookup/test containing host page's MIXED classification
  -> not mixed: issue the original generated ARM64 access
  -> mixed: branch to exact 4 KiB validation
```

There is no per-4 KiB permission lookup on the uniform branch. There is still a
host-page classification test unless the compiler can prove a stable uniform
target. The prototype proves the decision logic, not the cost or code sequence.

Uniform GUARD, WRITE_WATCH, and writable CODE pages are special. Coarse
hardware protection can trigger the first exceptional access, but the handler
must update only the faulting 4 KiB logical entry. After that update, the host
page may become mixed.

## Mixed host-page slow path

For:

```text
guest0 = RW
guest1 = R
guest2 = NOACCESS
guest3 = RX
```

the host mapping may need permissions broad enough for allowed accesses, but
the JIT must validate the exact guest subpage before issuing the native memory
operation:

```text
address + access size
  -> determine every touched 4 KiB guest page
  -> check READ / WRITE / EXECUTE
  -> check GUARD and WRITE_WATCH state
  -> check CODE/SMC state for writes
  -> allow the native operation or dispatch a typed slow result
```

The model produced the required results:

| Access | Result |
|---|---|
| read guest0 | ALLOW |
| write guest0 | ALLOW |
| read guest1 | ALLOW |
| write guest1 | DENY |
| read guest2 | DENY |
| write guest2 | DENY |
| execute guest3 | ALLOW |
| write guest3 | DENY |

An access can straddle a 4 KiB boundary. The prototype validates every touched
guest page before applying write-watch or SMC side effects. Production code must
also cover accesses crossing a 16 KiB host-page boundary and preserve the
architectural atomicity/fault behavior of scalar, vector, gather/scatter, pair,
bulk, and atomic operations.

Taking the union `RWX` and executing without the software check is explicitly
incorrect.

## FEX JIT integration points

### Existing shared helpers

`FEXCore/Source/Interface/Core/JIT/JITClass.h:319-333` declares:

- `GenerateMemOperand`
- `ApplyMemOperand`
- `GenerateSVEMemOperand`

Their implementations are in `MemoryOps.cpp:587-702`.

**FACT:** These helpers form addresses/operands; they do not provide access
permission checks. There are 11 calls to the two used generators in
`MemoryOps.cpp`, while many handlers directly emit pair, TSO, masked,
gather/scatter, stack, bulk, non-temporal, and cache-line accesses.
`ApplyMemOperand` has no call in the inspected file.

### Code-generation surface

Two backend implementation files concentrate the guest memory operations:

- `FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp`
  - 28 guest-memory opcode handlers from `LoadMem` at line 704 through
    `VLoadNonTemporal` at line 2546.
- `FEXCore/Source/Interface/Core/JIT/AtomicOps.cpp`
  - 10 guest-memory atomic handlers from `CASPair` at line 13 through
    `AtomicFetchNeg` at line 298.

The total audit/instrumentation surface is therefore approximately 38 opcode
handlers in two files, not hundreds of unrelated instruction implementations.
Some handlers can share a new effective-address/check emitter, but each handler
family must still supply access width, read/write intent, lane behavior, and
atomic semantics.

An alternative is one IR instrumentation pass over all guest-memory IR
operations. That could centralize policy, but A2.5E did not prove that it can
represent gather/scatter, REP/bulk operations, cache-line operations, or
atomics without semantic loss.

**INFERENCE:** The integration surface is bounded but meaningful. Hooking only
the three existing address helpers would be incomplete. This supports E7
PARTIAL rather than PASS.

No optional native JIT micro-proof was run. The source audit did not reveal a
single insertion point that covers all guest memory operations, so a toy
generated branch would not resolve the actual coverage risk.

## SMC analysis

Current FEX flow:

1. Wine's allocate/protect callbacks call
   `InvalidationTracker::HandleMemoryProtectionNotification()`.
2. That function aligns intervals to 4 KiB and tracks executable and writable
   executable regions (`InvalidationTracker.cpp:46-84`).
3. Compiled code pages are tracked in 4 KiB units
   (`Frontend.cpp:1414-1485`, `Core.cpp:919-929`).
4. `ProtectRWXIntervalsInternal()` uses `NtProtectVirtualMemory()` to remove
   write permission and provoke a host fault (`InvalidationTracker.cpp:341-375`).
5. `HandleRWXAccessViolation()` invalidates exactly the 4 KiB page containing
   the fault (`InvalidationTracker.cpp:219-245`).
6. `ResetToConsistentStateImpl()` handles inline SMC and can force a
   single-instruction re-entry (`Module.cpp:681-710`).

The 4 KiB interval and invalidation machinery is already logically precise.
The failing part on 16 KiB Darwin pages is using host write protection as the
only detector.

The model used:

```text
guest0 = RWX + CODE
guest1 = RW data
```

A write to guest0 allowed the write and marked only guest0 for invalidation. A
write to guest1 allowed the write and did not invalidate guest0.

**INFERENCE:** A mixed-page write check can preserve exact SMC invalidation for
translated x86 stores even when the host page must remain writable for guest1.
It can call the existing 4 KiB invalidation path before the write.

**UNKNOWN:** Inline SMC re-entry, concurrent writers, atomic writes, writes made
by native ARM64EC/Wine code, and protection changes racing compiled checks are
not proven. E4 is PARTIAL.

## Guard / NoAccess analysis

The model checks the exact guest subpage before a native access:

- NOACCESS denies reads, writes, and execution.
- GUARD returns a distinct first-access result and clears only the touched
  guest page's GUARD bit.
- The next access uses the underlying permission.

That proves the logical distinction is representable.

Current Wine behavior is host-page coarse. In
`dlls/ntdll/unix/virtual.c:4558-4567`, a guard fault clears GUARD using
`host_page_size`, which is 16 KiB here. The future slow path must instead clear
one 4 KiB logical entry and deliver `STATUS_GUARD_PAGE_VIOLATION` through
Wine's exception machinery.

NOACCESS on a mixed page can be rejected before the translated native access.
The slow result must reconstruct the x86 access type/address and enter Wine's
normal access-violation delivery without performing the denied ARM64 access.

**UNKNOWN:** Native ARM64EC/Wine memory operations do not pass through FEX's
x86 memory handlers. If a mixed host page is mapped permissively, those native
accesses will not fault on a stricter guest subpage. If it is mapped
restrictively, an allowed native access needs a safe resume mechanism, such as
a carefully synchronized trap/single-step/reprotect path. That path is not
proven and is the main reason E5 is PARTIAL.

## Write-watch analysis

Wine already represents WRITE_WATCH in per-4 KiB protection bytes. Its Unix
protection conversion removes host write permission while the bit is set.
Current fault handling clears WRITE_WATCH with `host_page_size`
(`virtual.c:4571-4589`), so it is coarse on this host.

The prototype marks only the written guest page dirty:

```text
write guest2
  -> guest2.dirty = true
  -> guest0/guest1/guest3 remain clean
```

A uniform, fully write-watched host page may initially use coarse read-only
hardware protection. After the first guest-subpage write, its logical state can
become mixed. Subsequent enforcement needs the mixed write path until all
subpages have compatible state or the watch is reset.

**UNKNOWN:** Integration with `NtGetWriteWatch`, reset races, native
ARM64EC/Wine writers, atomics, and Wine's optional kernel write-watch path was
not executed. E6 is PARTIAL.

## Aliasing analysis

Aliasing does not remove the granularity mismatch:

- Four aliases can map the same physical storage at four different
  host-page-aligned virtual addresses and assign different protections there.
- The original guest pointer still names one address inside one 16 KiB mapping.
- Darwin cannot attach four independent page-table permissions to four 4 KiB
  offsets at that original address.
- Redirecting each 4 KiB guest pointer to a different alias changes pointer
  values and breaks Wine/FEX's direct-address model, pointer arithmetic,
  comparisons, callbacks, and native ARM64EC access.

**INFERENCE:** Aliases could be implementation detail for copying or a slow
helper, but cannot be the transparent primary solution while preserving the
original guest virtual address. A2.5E rejects aliasing as the answer.

## Prototype results

Ignored research workspace:

```text
.awiline-dev/research/a2.5/guest-page-model/
```

Files:

```text
guest_page_model.h
guest_page_model.cpp
guest_page_model_test.cpp
guest_page_model_test
```

The source totals 336 lines. It uses only the C++20 standard library.

Test-driven sequence:

1. The test was compiled before the model existed.
2. Compilation failed with:

   ```text
   fatal error: 'guest_page_model.h' file not found
   ```

3. The minimum model was implemented.
4. It compiled with Apple Clang 21.0.0 and
   `-Wall -Wextra -Wpedantic` without diagnostics.
5. The test executable returned exit code 0:

   ```text
   PASS: 4 KiB guest-page shadow metadata model
   ```

Covered cases:

- uniform RW direct path;
- uniform read-only and NOACCESS hardware-denial classification;
- required `RW | R | NOACCESS | RX` matrix;
- exact CODE/SMC invalidation;
- exact one-shot GUARD state;
- exact WRITE_WATCH dirty bit;
- access spanning two guest pages.

This executable is a semantic metadata test. It does not issue `mprotect()`,
generate code, deliver Windows exceptions, or simulate acceptable game
performance.

## Estimated implementation scope

Approximate production scope, excluding the broader Darwin FEX port:

| Area | Estimated new/changed implementation |
|---|---:|
| Host-page classification and metadata/generation | 150-250 lines |
| Wine notification/classification bridge | 100-200 lines |
| Shared JIT check/slow-dispatch emitter | 150-250 lines |
| Coverage across 38 memory handlers | 150-300 lines |
| SMC, guard, noaccess, write-watch slow results | 200-350 lines |
| Production tests | 400-700 lines |

The implementation-only estimate is approximately 750-1,350 lines before
tests, with a plausible sub-1,000-line path only if Wine's existing protection
metadata and FEX's invalidation machinery are reused directly. This estimate is
near the milestone's stop threshold; A2.5E does not establish that more than
1,000 implementation lines are necessarily required, but neither does it
validate the lower bound.

Complexity is medium-to-high because the core data structure is small while
coverage, exceptions, concurrency, and native bypass are not.

## Performance-risk discussion

Largest translated-code risk:

- Dynamic memory operations need at least a host-page mixed-state test.
- That test occurs on virtually every translated guest memory operation, but
  the uniform branch avoids the more expensive per-4 KiB lookup and helper.
- Mixed accesses add exact range validation and may branch out of line.
- Gather/scatter, REP/bulk, pair, cross-page, and atomic operations may touch
  several guest pages and amplify slow-path cost.

The practical fast-path classification is a positive result: one sparse
bitmap/table test can distinguish normal uniform pages. The study did not
measure cache pressure, branch prediction, register pressure, code size, or
real mixed-page frequency.

Largest non-JIT risk:

- Native ARM64EC/Wine accesses bypass the generated check. Handling valid and
  invalid accesses on a restrictively protected mixed host page without unsafe
  process-wide unprotection may be more expensive and more complex than the x86
  JIT path.

## What this proves

- Four independent 4 KiB logical states fit cleanly in metadata for one 16 KiB
  host page.
- Uniform normal pages can retain direct hardware-backed memory access.
- Mixed translated accesses can enforce the required permission matrix before
  issuing a native access.
- Exact 4 KiB SMC invalidation, one-shot guard state, NOACCESS denial, and
  write-watch dirtiness are logically representable.
- Wine already supplies much of the protection and dirty/invalidation input.
- FEX memory code generation is bounded to two main backend files rather than
  hundreds of instruction implementations.

## What remains unknown

- Complete behavior for native ARM64EC/Wine accesses to mixed pages.
- The safe synchronization protocol for metadata, host protection, compiled
  checks, and concurrent threads.
- Exact Windows fault ordering for cross-page and partially completed
  operations.
- Atomic and memory-ordering semantics when a slow check precedes an operation.
- Complete coverage of vector masked/gather/scatter, bulk, cache-line,
  prefetch, non-temporal, pair, and TSO handlers.
- How guest execute state interacts with mixed pages containing native ARM64EC
  code.
- Real mixed-page frequency and fast-path overhead.
- Wine exception delivery and write-watch API integration.
- Whether the lower implementation-size estimate survives integration.

## A2.5F recommendation

Perform one bounded **compile-and-standalone-test integration design spike**,
not a FEX port:

1. Specify one access descriptor shared by scalar, vector, bulk, and atomic
   handlers.
2. Prove compile-time coverage of all 38 AArch64 guest-memory handlers.
3. Add a small generated-code check only for scalar load/store in the ignored
   research clone, without executing FEX or Wine.
4. Separately prototype the native ARM64EC mixed-page fault/resume policy in a
   standalone native process.
5. Gate continuation on exact exception behavior, race safety, and a measured
   fast-path instruction count.

The decisive A2.5F question should be the native-access bypass, not another
shadow-metadata data structure.

## Verification commands

The significant commands executed for A2.5E were:

```bash
git status --short --branch
git log -2 --format='%H %s'
git status --short
git diff --stat
git diff --check
git rev-parse HEAD

rg -n 'FEX_PAGE_SIZE|FEX_PAGE_MASK|FEX_PAGE_SHIFT' \
  FEXCore/Source/Interface/Core \
  FEXCore/include/FEXCore/Utils/TypeDefines.h \
  Source/Windows/Common Source/Windows/ARM64EC
rg -n '^DEF_OP\(' \
  FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp \
  FEXCore/Source/Interface/Core/JIT/AtomicOps.cpp
rg -n 'GenerateMemOperand|ApplyMemOperand|GenerateSVEMemOperand' \
  FEXCore/Source/Interface/Core/JIT/JITClass.h \
  FEXCore/Source/Interface/Core/JIT/MemoryOps.cpp \
  FEXCore/Source/Interface/Core/JIT/AtomicOps.cpp
rg -n 'QueryGuestExecutableRange|ExecutableRangeInfo|NoExec' \
  FEXCore/Source Source/Windows
rg -n 'VPROT_(READ|WRITE|EXEC|GUARD|WRITEWATCH)|get_host_page_vprot|\
get_unix_prot|mprotect_range|writewatch' dlls/ntdll/unix/virtual.c
rg -n 'NotifyMemoryAlloc|NotifyMemoryFree|NotifyMemoryProtect|\
NotifyMapViewOfSection|NotifyUnmapViewOfSection|\
BTCpu64NotifyMemoryDirty|BTCpu64FlushInstructionCache' \
  dlls/ntdll/signal_arm64ec.c

clang++ -std=c++20 -Wall -Wextra -Wpedantic \
  guest_page_model_test.cpp -o guest_page_model_test
clang++ -std=c++20 -Wall -Wextra -Wpedantic \
  guest_page_model.cpp guest_page_model_test.cpp \
  -o guest_page_model_test
./guest_page_model_test

wc -l guest_page_model.h guest_page_model.cpp guest_page_model_test.cpp
clang++ --version
getconf PAGESIZE
git check-ignore -v \
  .awiline-dev/research/a2.5/guest-page-model/guest_page_model.cpp \
  .awiline-dev/research/a2.5/guest-page-model/guest_page_model_test.cpp
```

Source inspection also used `nl -ba ... | sed -n ...` over the exact line ranges
cited in this report. No package-management, Wine, FEX, PE, prefix, security,
or system-configuration command was run.
