# Official Steam integration (authorized design)

The verified Wine architecture requires Steam-dependent games to share the official
Windows Steam prefix/session. Existing registered isolated launches remain unchanged.
Steam owns opaque authentication state; Awiline records only discovery, capabilities,
process identities, and repair metadata. No game-name/AppID branches.

- [x] Freeze immutable known-good manifest, original diff, disk snapshot.
- [x] Generic read-only library/appmanifest detection with unresolved dependency state;
      tests first in launcher/steam_discovery.py and tests/scripts/test_steam_discovery.py.
- [x] Reversible WebHelper update-aware preparation; tests first, original Valve bytes retained.
- [x] Shared Steam manager, capability attestation, small launch views, process-local
      graphics, game-only cancellation and explicit managed Steam shutdown; focused tests.
- [x] Integrate generic registration/routing and minimal GUI states without changing
      established isolated bottles. Preserve all pre-task modifications.
- [x] Adopt existing runtime/prefix reversibly into stable managed state, estimate and
      measure disk delta; retain rollback aliases and original provenance.
- [x] Full Python, Swift, CTest, diff checks; independent specification then quality review.
- [x] Build signed DEV app, nested CLI first, outer app last; strict signature verification.
- [x] Physical ordinary-game smoke tests, then actual GUI Steam-game launch and user
      visual confirmation. Keep the relevant game and Steam open at the manual checkpoint.
All runtime gates passed. Show status/stat before the one cohesive commit; record
its hash and remaining pre-existing files in the final non-secret report.

Commands and runtime versions are recorded in the final non-secret integration report.
Public clean-machine runtime acquisition and performance optimization remain follow-ups.
