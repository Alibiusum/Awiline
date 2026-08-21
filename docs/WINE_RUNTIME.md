# Awiline Wine Runtime

## Production runtime

New development bottles use this logical runtime by default:

```text
runtime_id: wine-11.0-rosetta
Wine: .awiline-dev/build/wine-11.0-rosetta/wine
host: arm64
Wine host: x86_64
guest PE architectures: i386,x86_64
CPU translation: Rosetta 2
```

This Wine 11.0 runtime includes Gcenx/CrossOver Wine change 20760,
`wow64cpu: rosetta2 thunks`. The tracked patch changes only
`dlls/wow64cpu/cpu.c` and has no prerequisite source patches.

Patch provenance:

- Gcenx macOS Wine 11.0 patch list: <https://github.com/Gcenx/macOS_Wine_builds/releases/tag/11.0>
- public source: <https://github.com/realmaitreal/CheeseWine/commit/f08bfbc61cd546ceb11163fd7b1fb814cbd70f11>
- tracked file: `patches/wine/11.0/20760-wow64cpu-rosetta2-thunks.patch`
- tracked patch SHA-256: `53cfb45e0dd147be824a90a8dea2b036468d50cadf230e79095aaf166b8f5cef`
- target Wine source license: LGPL-2.1-or-later, retained in the patched source file

## Reproducible build recipe

The recipe uses the existing verified official WineHQ archive and existing
local toolchain. It does not download or install anything:

```sh
cd /Users/alibi/Documents/Awiline
./scripts/build-wine-runtime.sh
```

Inputs and integrity checks:

```text
archive: .awiline-dev/cache/wine-11.0.tar.xz
archive SHA-256: c07a6857933c1fc60dff5448d79f39c92481c1e9db5aa628db9d0358446e0701
patched cpu.c SHA-256: 9c1ecacf5149ad5cd0d556e5a5da75147adc9d58e9cc6a37b5037cf127ff4b90
```

Outputs:

```text
source: .awiline-dev/sources/wine-11.0-rosetta
build: .awiline-dev/build/wine-11.0-rosetta
```

The configure flags are recorded directly in `scripts/build-wine-runtime.sh`.
They preserve the Wine 11.0 baseline's x86_64 macOS-side build through
Rosetta 2, `--enable-archs=i386,x86_64`, and intentionally disabled optional
features. The recipe refuses to overwrite either output directory.

## Legacy reference runtime

The original unpatched upstream build remains catalogued for existing bottles
and reference only:

```text
runtime_id: wine-11.0-rosetta-baseline
Wine: .awiline-dev/build/wine-11.0-minimal/wine
```

It is not the default for newly created bottles. Existing bottle metadata is
not migrated or rewritten automatically.

## Promotion verification

Verified on 2026-08-21 with the freshly built production path. The runtime
reported `wine-11.0`.

New default bottle creation:

```text
Creating bottle 'runtime-promotion-smoke'
Runtime: wine-11.0-rosetta
Bottle ready.
```

One x86 PE run exited 0:

```text
Hello from Awiline Windows PE!
Compile-time target: i386 / PE32
```

One x86 D3D9 automated run exited 0:

```text
PASS: D3D9 device rendered and presented 120 frames (i386 / PE32)
```

Non-fatal output included the intentionally unavailable Vulkan backend,
Wine Bluetooth driver startup errors, Apple's unrecognized GL vendor fallback,
the known mapped-buffer copy warning, unsupported line patterns, and a
fixed-function GLSL varying warning.
