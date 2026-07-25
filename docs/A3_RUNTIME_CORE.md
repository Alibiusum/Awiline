# A3 Runtime Core

## Objective

Establish a small C++20 foundation for Awiline runtime work without starting runtime orchestration.

## A3.1 scope

A3.1 provides a CMake Makefile build, a version-only executable, a small non-exception Status error model, development-path centralization, and deterministic unit tests without third-party C++ libraries.

## A3.2 scope

A3.2 adds the safe, low-level process execution layer used by future Awiline components. It provides:

- a minimal `StatusOr<T>` value-or-error result type;
- a deterministic `Environment` abstraction whose contents are the complete child environment;
- generic `IProcessRunner` and `PosixProcessRunner` interfaces with no Wine-specific policy;
- shell-free process creation through `posix_spawn()` with a required absolute executable path;
- direct, ordered `argv` construction without command strings or shell escaping;
- normal-exit results that preserve every child exit code, including non-zero codes;
- signal-termination results with a `-1` exit-code sentinel and the terminating signal;
- a test-only `FakeProcessRunner` for dependency injection; and
- a test-only process probe for observing arguments, environment, exit codes, and signals.

An empty `Environment` produces an empty child environment. The process runner does not inherit, merge, inspect, or mutate the parent environment.

## Current module boundaries

- `awiline_core` is a static library containing `Status`, `StatusOr<T>`, `Paths`, `Environment`, and the generic process runner.
- `awiline` is a version-only executable linked to `awiline_core`.
- `awiline_unit_tests` is a deterministic test executable linked to `awiline_core` and registered with CTest.
- `awiline_process_probe` is a test-only executable and is not part of `awiline_core`.
- `Paths` accepts an injected repository root for tests and derives the current development layout from it.
- `PosixProcessRunner` passes an exact executable path, ordered arguments, and the complete explicit environment to `posix_spawn()`, then waits synchronously with `waitpid()`.

## Build

```sh
cmake -S /Users/alibi/Documents/Awiline \
  -B /Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-a3 \
  -G "Unix Makefiles"
cmake --build /Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-a3
```

## Test

```sh
ctest --test-dir /Users/alibi/Documents/Awiline/.awiline-dev/build/awiline-a3 --output-on-failure
```

## Intentionally not implemented

- BottleManager
- RuntimeController
- Doctor
- Wine integration, invocation, or prefix mutation
- Production application-support paths
- Wine Mono, Gecko, or add-on handling
- A real command system beyond `--version`
- Asynchronous process control, cancellation, and timeouts
- Standard-output or standard-error capture and streaming
- Working-directory, PATH inheritance, or environment sanitization policy
