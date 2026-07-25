# A3 Runtime Core

## Objective

Establish a small C++20 foundation for Awiline runtime work without starting runtime orchestration.

## A3.1 scope

A3.1 provides a CMake Makefile build, a version-only executable, a small non-exception Status error model, development-path centralization, and deterministic unit tests without third-party C++ libraries.

## Current module boundaries

- `awiline_core` is a static library containing `Status` and `Paths`.
- `awiline` is a version-only executable linked to `awiline_core`.
- `awiline_unit_tests` is a deterministic test executable linked to `awiline_core` and registered with CTest.
- `Paths` accepts an injected repository root for tests and derives the current development layout from it.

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
- ProcessRunner
- Doctor
- Wine invocation or prefix mutation
- Production application-support paths
- Wine Mono, Gecko, or add-on handling
- A real command system beyond `--version`
