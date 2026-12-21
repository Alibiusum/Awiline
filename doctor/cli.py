"""Public Doctor command; ordinary Awiline launch remains in the C++ path."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import signal
import sys
from uuid import uuid4
from .engine import run_program


def main(argv=None):
    """Keep cancellation handlers scoped to this invocation, including errors."""
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        return _main(argv)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root_parser = argparse.ArgumentParser(add_help=False)
    root_parser.add_argument('--repository-root', type=Path, required=True)
    # The bridge owns this prefix. Do not allow later options to replace it.
    root, rest = root_parser.parse_known_args(argv[:2])
    rest += argv[2:]
    def cancelled(signum, frame):
        # Allow finally blocks to finish after the first termination request.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, cancelled)
    signal.signal(signal.SIGINT, cancelled)
    if rest and rest[0] == 'benchmark':
        from .benchmark import main as benchmark_main
        return benchmark_main(root.repository_root, rest[1:])
    parser = argparse.ArgumentParser(prog='awiline doctor', description='Diagnose a Windows EXE using temporary bottle copies. Unknown evidence remains UNKNOWN.')
    parser.add_argument('executable', type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--source-prefix', type=Path)
    source.add_argument('--bottle')
    parser.add_argument('--catalog', type=Path)
    parser.add_argument('--baseline', help='runtime id, or graphics backend id with a graphics oracle')
    parser.add_argument('--oracle', type=Path, help='registered stdout_bytes, graphics or window_image JSON')
    parser.add_argument('--app-root', type=Path, help='dedicated companion-files folder for a standalone EXE')
    parser.add_argument('--output', type=Path, help='new directory for machine-readable report and evidence')
    parser.add_argument('--timeout', type=float, help='process bound in seconds (maximum 120; graphics uses fixed 60)')
    parser.add_argument('--baseline-only', action='store_true', help='one baseline; no providers, repair discovery or retries')
    split = rest.index('--') if '--' in rest else len(rest)
    args = parser.parse_args(rest[:split])
    arguments = rest[split + 1:]
    output = args.output or root.repository_root / '.awiline-dev/doctor/runs' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid4().hex[:8])
    try:
        result = run_program(args.executable, repository_root=root.repository_root, output=output, source_prefix=args.source_prefix,
                             bottle=args.bottle, catalog_path=args.catalog, baseline_id=args.baseline, oracle_path=args.oracle,
                             app_root=args.app_root, arguments=arguments, timeout=args.timeout,
                             baseline_only=args.baseline_only)
    except (OSError, ValueError) as error:
        print('Doctor: ' + str(error), file=sys.stderr)
        return 2
    print(json.dumps({'outcome': result.outcome.value, 'completed': result.completed, 'report': str(output.resolve() / 'report.json'),
                      'failure_class': result.baseline.failure.failure_class if result.baseline else 'UNKNOWN',
                      'candidate_status': result.candidate_status, 'selected': result.selected, 'errors': result.errors}))
    if any(e.startswith('Cancelled') for e in result.errors):
        return 130
    return 0 if result.completed and not result.errors else 2
