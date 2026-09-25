"""Reap detached Wine services whose cwd is proven to belong to this experiment.

Wine's prefix-scoped server shutdown remains the first cleanup mechanism. On
macOS a stopped server can leave detached host processes with disconnected
sockets. Never use process names alone to terminate them.
"""
import os
from pathlib import Path
import signal
import subprocess
import time


def owned_processes(prefix):
    prefix = Path(prefix).resolve(strict=True)
    rows = subprocess.run(['/bin/ps','-axo','pid=,lstart=,comm='],capture_output=True,text=True,check=True,timeout=5)
    candidates = {}
    for line in rows.stdout.splitlines():
        parts = line.strip().split(None,6)
        if len(parts) == 7 and (parts[6].lower().endswith('.exe') or Path(parts[6]).name in ('wine','wine64','wineserver','wine-preloader')):
            candidates[int(parts[0])] = {'started': ' '.join(parts[1:6]), 'command': parts[6]}
    if not candidates:
        return {}
    result = subprocess.run(['/usr/sbin/lsof','-a','-p',','.join(str(p) for p in candidates),'-d','cwd','-Fn'],
                            capture_output=True,text=True,timeout=10)
    if result.returncode not in (0,1):
        raise RuntimeError('Cannot establish prefix ownership for cleanup')
    owned, pid = {}, None
    for line in result.stdout.splitlines():
        if line.startswith('p'):
            pid = int(line[1:])
        elif line.startswith('n') and pid in candidates:
            cwd = Path(line[1:]).resolve()
            if cwd == prefix or prefix in cwd.parents:
                owned[pid] = {**candidates[pid], 'cwd':str(cwd)}
    return owned


def reap_detached(prefix):
    observed = owned_processes(prefix)
    terminated = []
    for sig in (signal.SIGTERM, signal.SIGKILL):
        current = owned_processes(prefix) if observed else {}
        for pid, identity in observed.items():
            if current.get(pid) == identity:
                try:
                    os.kill(pid, sig)
                    terminated.append({'pid':pid,'signal':sig.name,**identity})
                except ProcessLookupError:
                    pass
        if current:
            deadline = time.monotonic()+3
            while time.monotonic()<deadline:
                if not owned_processes(prefix):
                    break
                time.sleep(.1)
    remaining=owned_processes(prefix)
    result={'method':'prefix server shutdown, then cwd + host birth identity scoped orphan reap',
            'observed':observed,'signals':terminated,'remaining':remaining,'complete':not remaining}
    if remaining:
        raise RuntimeError('Owned Wine processes remain after cleanup: '+str(list(remaining)))
    return result
