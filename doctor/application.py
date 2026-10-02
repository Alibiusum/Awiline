"""Generic observations, separate from validated repair classes and capabilities."""
import re
from .models import Incident

MANAGED = re.compile(r'(?P<type>[\w.]+Exception):\s*(?P<message>.*)')
NATIVE = [('DIVIDE_BY_ZERO', r'division by zero|divide.by.zero|0xc0000094'),
          ('ACCESS_VIOLATION', r'access violation|page fault|0xc0000005'),
          ('ILLEGAL_INSTRUCTION', r'illegal instruction|0xc000001d'),
          ('STACK_OVERFLOW', r'stack overflow|0xc00000fd'),
          ('ABORT', r'assertion .*failed|abort(?:ed|ing)')]


def application_incidents(sources, incidents, *, failed, oracle_passed, target_process_id, limit):
    from .incidents import ownership
    by_line = {(i.source, i.order): i for i in incidents}
    for source in sources:
        path, text = source['path'], source['text']
        lines = text.splitlines(keepends=True)
        origin = source.get('origin', '')
        source_owner = source.get('ownership', 'CAPTURED_STREAM' if origin in ('stdout', 'wine_log') else 'UNATTRIBUTED')
        freshness = source.get('freshness', 'CAPTURED' if source_owner == 'CAPTURED_STREAM' else 'UNKNOWN')
        # Runtime state is observed, never inferred from a native apphost's PE bit.
        coreclr = 'LOADED' if re.search(r'CoreCLR Version:|Loaded .*coreclr.dll', text, re.I) else 'UNKNOWN'
        mono = 'LOADED' if re.search(r'Loaded .*mono.*\.dll', text, re.I) else 'UNKNOWN'
        byte = source.get('byte_offset', 0)
        debugger_at = next((n for n,l in enumerate(lines,1) if 'start_debugger Starting debugger' in l), None)
        backends = []
        managed_at = None
        for order, line in enumerate(lines, 1):
            existing = by_line.get((path, order))
            pid, tid = ownership(line)
            if existing:
                pid, tid = existing.process_id, existing.thread_id
            owner = 'PROCESS_ATTRIBUTED' if pid else source_owner
            evidence = {'source': path, 'byte_range': [byte, byte+len(line.encode('utf-8', errors='surrogateescape'))],
                        'freshness': freshness, 'ownership': owner, 'truncated': source.get('truncated', False)}
            byte = evidence['byte_range'][1]
            if existing:
                existing.evidence, existing.ownership = evidence, owner
            scope = ('TARGET' if pid == target_process_id else 'CHILD') if target_process_id and pid else 'UNKNOWN'
            if existing:
                existing.target_scope = scope
            trusted = source_owner == 'CAPTURED_STREAM' or (source_owner == 'FRESH_SCOPED_FILE' and freshness in ('NEW', 'APPENDED', 'REPLACED_IN_ISOLATED_RUN', 'REPLACED_IN_LAUNCH'))
            # Explicit line PID alone cannot make a rewritten/unattributed file causal.
            after_debugger = debugger_at is not None and order > debugger_at
            category, details, disposition = None, {}, 'UNKNOWN'
            match = MANAGED.search(line)
            if match and re.search(r'Unhandled exception|unhandled.*exception|\[FATAL\]', line, re.I):
                category = 'MANAGED_EXCEPTION'
                nearby = ''.join(lines[order-1:order+16])
                nested = [MANAGED.search(l) for l in nearby.splitlines() if re.match(r'\s*--->', l)]
                nested = [m for m in nested if m]
                requested = re.search(r"(?:Could not load file or assembly|File name:)\s*['\"]([^'\"]+)['\"]", nearby, re.I)
                details = {'exception_type':match['type'], 'message':match['message'].strip(),
                           'requested_identity': requested[1] if requested else None,
                           'inner_exceptions':[{'exception_type':m['type'],'message':m['message'].strip()} for m in nested if 'Exception' in m['type']],
                           'stack':[l.strip() for l in nearby.splitlines() if re.match(r'\s+at ',l)],
                           'coreclr':coreclr, 'mono':mono, 'main_reached':'UNKNOWN',
                           'physical_file':'UNKNOWN'}
                if any(re.search(r'\b[\w.]+\.Main\(', frame) for frame in details['stack']):
                    details['main_reached'] = 'YES'
                disposition = 'TERMINAL' if trusted else 'UNKNOWN'
                managed_at = order
            elif re.search(r'Unhandled|assertion .*failed.*(?:abort|terminat)',line,re.I):
                kind = next((name for name,pattern in NATIVE if re.search(pattern,line,re.I)),None)
                if kind and (existing is None or existing.category == 'EXCEPTION'):
                    category, details = 'NATIVE_EXCEPTION', {'exception_type':kind, 'message':line.strip()}
                    code = re.search(r'\b0x[cC][0-9a-fA-F]{7}\b',line)
                    details['fault_code'] = code[0] if code else None
                    disposition = 'TERMINAL' if trusted else 'UNKNOWN'
            fatal = re.search(r'(?:^|\s)\[FATAL\]\s*(.+)|^(?:[0-9a-f]{4,8}:){0,2}(?:Fatal error:|Aborting:)\s*(.+)',line,re.I)
            if category is None and existing is None and fatal:
                message = next(g for g in fatal.groups() if g)
                category, details = 'APPLICATION_FATAL', {'message':message.strip(), 'mechanism':'EXPLICIT_APPLICATION_TERMINATION'}
                if re.search(r'(?:file|resource|path|level).*?(?:illegal|insecure|reject|cannot|couldn.t)|(?:cannot|couldn.t|could not) open (?:file|resource)', message,re.I):
                    details['mechanism'] = 'RESOURCE_OR_PATH_REJECTION'
                disposition = 'TERMINAL' if trusted and failed is True and not oracle_passed else 'UNKNOWN'
            backend = re.search(r'Initialization of (\w+) failed:\s*(.*)',line,re.I)
            if backend and existing is None:
                category, details = 'BACKEND_INITIALIZATION', {'backend':backend[1], 'message':backend[2].strip()}
            if category:
                if len(incidents) >= limit and existing is None:
                    continue
                item = existing if existing and existing.category == 'EXCEPTION' else Incident(
                    'app%d'%len(incidents), category, path, path+':'+str(order), order, line[:4096], process_id=pid, thread_id=tid)
                item.category, item.details, item.disposition = category, details, disposition
                item.evidence, item.ownership, item.target_scope = evidence, owner, scope
                item.confidence = 'DIRECT' if item.terminal else 'OBSERVED'
                if category == 'MANAGED_EXCEPTION':
                    item.stage = 'ASSEMBLY_RESOLUTION_OR_STARTUP' if details.get('requested_identity') else 'unknown'
                if after_debugger:
                    item.stage, item.causal_role = 'diagnostic-cascade', 'SECONDARY'
                if existing is not item:
                    incidents.append(item)
                if backend:
                    backends.append(item)
            # CLR RaiseException is the transport for the managed envelope.
            if existing and existing.category == 'EXCEPTION' and managed_at and re.search(r'0xe0434352',line,re.I):
                existing.stage, existing.causal_role = 'diagnostic-cascade', 'SECONDARY'
            fallback = re.search(r'(?:falling back to|trying fallback)\s+(\w+)',line,re.I)
            success = re.search(r'(\w+)\s+(?:renderer init OK|context created|backend initialized successfully)',line,re.I)
            for attempt in backends:
                if attempt.order >= order or (attempt.process_id,attempt.thread_id) != (pid,tid):
                    continue
                if fallback:
                    attempt.details['fallback_backend'] = fallback[1].lower()
                    attempt.disposition = 'RECOVERABLE'
                if success and attempt.details.get('fallback_backend') == success[1].lower():
                    attempt.disposition = 'SUPERSEDED'
        # Keep source order; input-file order and mtimes never become causal order.
    by_source = {s['path']:s for s in sources}
    for item in incidents:
        provenance = by_source.get(item.source, {})
        if provenance.get('origin') in ('fresh_artifact','crash_artifact') and provenance.get('ownership') == 'UNATTRIBUTED':
            item.disposition = 'UNKNOWN'
            item.capability_inference = 'SUSPECTED' if item.required_capability else 'UNKNOWN'
        if oracle_passed and item.terminal and item.target_scope != 'CHILD' and item.stage != 'diagnostic-cascade':
            item.contradictions.append('CONTRADICTION: terminal process evidence and functional PASS.')
    return sorted(incidents, key=lambda i: (i.source, i.order, i.id))
