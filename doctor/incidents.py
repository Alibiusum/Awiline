"""Bounded local evidence ingestion and conservative causal ordering.

Line order belongs to one stream; Wine thread IDs are never invented PIDs.
First-chance exceptions alone and black captures are not diagnoses.
"""
import json
import hashlib
from pathlib import Path
import re
import shutil
import struct
import subprocess
from .capabilities import pe_layout, coff_function
from .models import Incident, SUPPORTED_FAILURES

MAX_SOURCE_BYTES = 2_000_000
MAX_TOTAL_BYTES = 12_000_000
MAX_SOURCES = 64
MAX_INCIDENTS = 512
SYMBOL_TOOLS = ('i686-w64-mingw32-addr2line', 'x86_64-w64-mingw32-addr2line', 'i686-w64-mingw32-objdump')
HEX = r'(?:0x)?([0-9a-fA-F]{6,16})'
FAULT = re.compile(r'(?:Faulting IP:\s*|(?:Occured )?at address\s*|addr=)' + HEX, re.I)
THREAD = re.compile(r'^(?:([0-9a-fA-F]{4,8}):)?([0-9a-fA-F]{4,8}):')


def ownership(line):
    match=THREAD.match(line)
    if match:
        return match.group(1),match.group(2)
    match=re.search(r'\(thread ([0-9a-fA-F]+)\)',line)
    return None,match.group(1) if match else None


def symbol_tools():
    return {name: str(Path(shutil.which(name)).resolve()) if shutil.which(name) else None for name in SYMBOL_TOOLS}


def collect_sources(raw):
    from .evidence import open_regular, EXTENSIONS
    import os
    paths = [(raw[k], k) for k in ('wine_log', 'stdout') if raw.get(k)]
    prefix = Path(raw.get('prefix', '/nonexistent')).absolute()
    prior_hashes = {item.get('sha256') for item in raw.get('diagnostic_files_before', {}).values()
                    if item.get('sha256')}
    for relative in sorted(raw.get('new_artifacts', [])):
        path = prefix / 'drive_c' / relative
        scopes = raw.get('diagnostic_scopes')
        scoped = scopes is None or any(Path(relative).is_relative_to(Path(scope)) for scope in scopes)
        if scoped and path.suffix.lower() in EXTENSIONS and '..' not in path.parts and path.is_relative_to(prefix / 'drive_c'):
            paths.append((str(path), 'fresh_artifact'))
    for crash in raw.get('crash_artifacts', []):
        path = Path(crash['path']).absolute()
        if path.suffix.lower() not in ('.dmp', '.mdmp') and path.is_relative_to(prefix):
            paths.append((str(path), 'crash_artifact'))
    sources, notes, seen, total = [], [], set(), 0
    for name, origin in paths:
        if name in seen:
            continue
        seen.add(name)
        if len(sources) >= MAX_SOURCES or total >= MAX_TOTAL_BYTES:
            notes.append('INCOMPLETE_EVIDENCE: ingestion limit reached; raw files retained.')
            break
        path = Path(name)
        offset, freshness = 0, 'CAPTURED'
        owner = 'CAPTURED_STREAM'
        try:
            with open_regular(path) as stream:
                metadata = os.fstat(stream.fileno())
                if origin in ('fresh_artifact', 'crash_artifact'):
                    owner, freshness = 'FRESH_SCOPED_FILE', 'NEW'
                    previous = raw.get('diagnostic_files_before', {}).get(str(path.relative_to(prefix/'drive_c')))
                    if previous:
                        freshness = 'UNRESOLVED'
                        size = previous.get('size', MAX_SOURCE_BYTES+1)
                        if previous.get('sha256') is not None and size <= MAX_SOURCE_BYTES:
                            old_part = stream.read(size)
                            if hashlib.sha256(old_part).hexdigest() == previous['sha256']:
                                offset, freshness = size, 'APPENDED'
                            else:
                                freshness = 'REWRITTEN'
                        if freshness == 'REWRITTEN' and raw.get('isolated_run') is True:
                            # The source prefix was cloned and this is the only
                            # process experiment allowed to write its clone.
                            freshness = 'REPLACED_IN_ISOLATED_RUN'
                        if freshness in ('UNRESOLVED', 'REWRITTEN'):
                            owner = 'UNATTRIBUTED'
                stream.seek(offset)
                data = stream.read(min(MAX_SOURCE_BYTES, MAX_TOTAL_BYTES-total))
            total += len(data)
            truncated = metadata.st_size > offset+len(data)
            if (origin == 'fresh_artifact' and freshness == 'NEW' and not truncated
                    and hashlib.sha256(data).hexdigest() in prior_hashes):
                # Rotated log copies describe the previous launch, even though
                # the copy itself is new in this run.
                freshness, owner = 'COPIED_FROM_PRIOR_RUN', 'UNATTRIBUTED'
            if truncated:
                notes.append('INCOMPLETE_EVIDENCE: text truncated: ' + name)
            if b'\0' in data:
                notes.append('Binary diagnostic skipped: ' + name)
                continue
            sources.append({'path': name, 'text': data.decode('utf-8', errors='surrogateescape'), 'origin': origin,
                            'byte_offset': offset, 'byte_range': [offset, offset+len(data)],
                            'freshness': freshness, 'ownership': owner, 'truncated': truncated})
        except (OSError, ValueError) as error:
            notes.append('Cannot read evidence: ' + str(error))
    return sources, notes


def module_map(text, runtime):
    mappings = []
    for base, size, name in re.findall(r'(?m)^Module:\s*([0-9a-f]+)\s+([0-9a-f]+)\s+(\S+)', text, re.I):
        mappings.append((int(base,16), int(size,16), name.lower(), None))
    for base, end, name in re.findall(r'(?m)^([0-9a-f]+)-([0-9a-f]+):\s+([^\r\n]+)', text, re.I):
        mappings.append((int(base,16), int(end,16)-int(base,16), name.strip().replace('\\','/').split('/')[-1].lower(), None))
    build = Path(runtime.get('wine_path', '/nonexistent/wine')).parent
    for name, base in re.findall(r'Loaded L?"([^"\n]+)" at ([0-9a-f]+):', text, re.I):
        name = name.replace('\\','/').split('/')[-1].lower()
        if not re.fullmatch(r'[a-z0-9_.-]+', name):
            continue
        for arch in ('x86_64-windows','i386-windows'):
            binary = build/'dlls'/name.rsplit('.',1)[0]/arch/name
            try:
                layout = pe_layout(binary)
                # A 32-bit DLL is not mapped into the 64-bit high address range.
                if int(base,16) > 0xffffffff and layout['machine'] != 0x8664:
                    continue
                if int(base,16) <= 0xffffffff and layout['machine'] == 0x8664:
                    continue
                mappings.append((int(base,16), layout['size'], name, str(binary)))
                break
            except (OSError, ValueError, struct.error):
                continue
    return mappings


def locate(address, mappings, runtime, cache):
    # Wine PE debug sections can inflate SizeOfImage beyond the next mapped DLL.
    # Prefer the nearest mapped base; never let an earlier DLL's debug tail own it.
    for base, size, module, binary in sorted(mappings, key=lambda row: row[0], reverse=True):
        if base <= address < base+size:
            rva = address-base
            symbol = None
            if not binary:
                build=Path(runtime.get('wine_path','/nonexistent/wine')).parent
                arch='x86_64-windows' if address>0xffffffff else 'i386-windows'
                p=build/'dlls'/module.removesuffix('.dll')/arch/module
                binary=str(p) if p.is_file() else None
            key=(binary,rva)
            if key not in cache:
                cache[key] = coff_function(binary,rva) if binary and len(cache)<32 else None
                if binary and cache[key] is None and len(cache) <= 32:
                    tool=shutil.which('x86_64-w64-mingw32-addr2line' if address>0xffffffff else 'i686-w64-mingw32-addr2line')
                    if tool:
                        try:
                            preferred=pe_layout(binary)['base']+rva
                            out=subprocess.run([tool,'-f','-C','-e',binary,hex(preferred)], capture_output=True,text=True,timeout=2)
                            name=out.stdout.splitlines()[0] if out.stdout else ''
                            if name not in ('','??'):
                                cache[key]=name.split('@')[0]
                        except (OSError, ValueError, subprocess.TimeoutExpired):
                            pass
            symbol=cache[key]
            return module, hex(rva), symbol
    return None, None, None


def normalize_sources(sources, *, pe=None, runtime=None, oracle_passed=False, failed=None, target_process_id=None):
    pe, runtime = pe or {}, runtime or {}
    incidents, cache = [], {}
    # Address spaces remain local to a source and (when known) guest process.
    # Crash reports with no guest PID are never merged into a Wine process map.
    source_maps={s['path']:module_map(s['text'],runtime) for s in sources if not any(THREAD.match(l) for l in s['text'].splitlines())}
    structured = []
    for source in sources:
        try:
            data=json.loads(source['text'])
        except (ValueError, RecursionError):
            continue
        if not isinstance(data,dict) or not data.get('crash') or not isinstance(data.get('stacktrace'),list):
            continue
        # A structured fatal report's first stack frame supplies direct ownership.
        frames=data['stacktrace'][:64]
        if frames and isinstance(frames[0],str):
            frame=re.match(r'(\S+)\s+([0-9a-fA-F]{6,16})(?:\s+(.*))?',frames[0])
            if frame:
                address=int(frame[2],16)
                module,rva,symbol=locate(address,source_maps.get(source['path'],[]),runtime,cache)
                symbol=symbol or frame[3]
                category=('AUDIO_INIT' if re.search(r'(?:FAudio|XAudio).*?(?:Voice|Device)',symbol or '',re.I) else
                          'TEXT_FONT' if re.search(r'ScriptString|FontFamily|Glyph',symbol or '',re.I) else 'EXCEPTION')
                structured.append(Incident('json%d'%len(structured),category,source['path'],source['path']+'#/stacktrace/0',0,
                    frames[0],timestamp=data.get('date'),module=module or frame[1],address=hex(address),rva=rva,symbol=symbol,
                    stage='audio-voice' if category=='AUDIO_INIT' else 'text' if category=='TEXT_FONT' else 'unknown',
                    terminal=True,confidence='DIRECT',required_capability={'AUDIO_INIT':'AUDIO_ENDPOINTS','TEXT_FONT':'TEXT_RASTERIZER'}.get(category)))
    for source in sources:
        text = source['text']
        lines = text.splitlines()
        groups={}
        for line in lines:
            pid,tid=ownership(line)
            owner=('pid',pid) if pid else ('thread',tid) if tid else ('source',source['path'])
            groups.setdefault(owner,[]).append(line)
        scoped_maps={owner:module_map('\n'.join(group),runtime) for owner,group in groups.items()}
        stages={}
        for n,l in enumerate(lines,1):
            p,t=ownership(l)
            key=('pid',p) if p else ('thread',t) if t else ('source',source['path'])
            stages.setdefault(key,{'context':[],'stop':[],'progress':[]})
            if re.search(r'(?:OpenGL|GL|graphics|D3D).*?(?:context.*created|renderer init OK|device.*created)',l,re.I):
                stages[key]['context'].append(n)
            if re.search(r'(?:render(?:er| thread).*?(?:init failed|failed to start)|rendering.*aborted)',l,re.I):
                stages[key]['stop'].append(n)
            if re.search(r'(?:frames_presented|frames rendered)\s*[=:]\s*[1-9]\d*',l,re.I):
                stages[key]['progress'].append(n)
        repeated_observations = {}
        debugger_started=False
        console_failure_threads=set()
        for order, line in enumerate(lines,1):
            if len(incidents) >= MAX_INCIDENTS:
                break
            category, capability, stage, terminal = None, None, 'unknown', False
            address, module, rva, symbol = None, None, None, None
            pid,tid=ownership(line)
            if 'start_debugger Starting debugger' in line:
                debugger_started=True
            if debugger_started and 'console:set_first_font Unable to find' in line:
                console_failure_threads.add(tid)
            owner=('pid',pid) if pid else ('thread',tid) if tid else ('source',source['path'])
            match=FAULT.search(line)
            if match:
                address=int(match.group(1),16)
                maps=scoped_maps.get(owner,[])
                # Wine unhandled lines expose only the guest thread; find its unique process map.
                if not maps and tid:
                    owners={ownership(l)[0] for l in lines if ownership(l)[1]==tid and ownership(l)[0]}
                    if len(owners)==1:
                        pid=next(iter(owners));maps=scoped_maps.get(('pid',pid),[])
                module,rva,symbol=locate(address,maps,runtime,cache)
                terminal = bool(re.search(r'Faulting IP:|Occured at address|Unhandled',line,re.I))
                if module and (module.startswith('xaudio2') or module.startswith('faudio')):
                    category, capability, stage = 'AUDIO_INIT','AUDIO_ENDPOINTS','audio-voice'
                elif module in ('gdi32.dll','gdiplus.dll','usp10.dll','dwrite.dll'):
                    text_symbol = symbol and re.search(r'Script|Font|Glyph|Text|Char',symbol,re.I)
                    if text_symbol or re.search(r'ScriptString|FontFamily|GetGlyph',line):
                        category, capability, stage = 'TEXT_FONT','TEXT_RASTERIZER','text'
                if category is None:
                    category = 'EXCEPTION'
                if debugger_started and tid in console_failure_threads:
                    stage='diagnostic-cascade'
            if re.search(r'FontFamilyNotFound',line,re.I):
                category,capability,stage='TEXT_FONT','TEXT_RASTERIZER','text'
                terminal=bool(re.search(r'fatal|Unhandled|ShowFatal','\n'.join(groups[owner]),re.I))
            elif re.search(r'(?:no (?:usable )?(?:audio )?(?:endpoints|driver selected)|No driver .*could be initialized|driver.*selected.*(?:none|\(null\))|(?:endpoint|device).*count\s*[=:]\s*0)',line,re.I):
                category,capability,stage,terminal='AUDIO_INIT','AUDIO_ENDPOINTS','audio-endpoints',False
            elif re.search(r'(?:CreateMasteringVoice|CreateSourceVoice|FAudio).*?(?:failed|88960001|E_INVALID_CALL)',line,re.I):
                category,capability,stage,terminal='AUDIO_INIT','AUDIO_ENDPOINTS','audio-voice',True
            elif re.search(r'(?:D3D11-compatible GPU.*Feature Level\s*11[._]0.*required|'
                           r'(?:D3D11|D3D10).*?(?:device creation|CreateDevice).*?(?:failed|failure)|'
                           r'(?:failed|unable).*?(?:create|creating).*?D3D11 device)', line, re.I):
                category,capability,stage,terminal=('GRAPHICS_INIT','D3D11_FEATURE_LEVEL_11_0','graphics-init',True)
            elif re.search(r'\bd3d11:\s*failed to create device and context\b', line, re.I):
                # A failed API probe alone may fall back. Require a subsequent
                # explicit graphics initialization failure in the same stream.
                stopped = any(re.search(r'Failed to initialize graphics', later, re.I)
                              for later in lines[order:order+20])
                category,capability,stage,terminal=('GRAPHICS_INIT','D3D11_FEATURE_LEVEL_11_0','graphics-init',stopped)
            elif re.search(r'wined3d_select_feature_level None of the requested D3D feature levels is supported', line, re.I):
                # Wine can emit this probe warning and still run the game through another path.
                category,capability,stage,terminal=('GRAPHICS_INIT','D3D11_FEATURE_LEVEL_11_0','graphics-init',False)
            elif re.search(r'(?:pixel|fragment|vertex|shader).*?shader.*?(?:error|compilation failed)|shader (?:error|compilation failed)',line,re.I):
                category,capability,stage='GRAPHICS_SHADER_COMPILE','SHADER_COMPILER','shader'
                signals=stages[owner]
                terminal=(any(n<order for n in signals['context']) and any(n>order for n in signals['stop'])
                          and not any(n>order for n in signals['progress']))
            elif pe.get('clr_header') and re.search(r'fixup_imports_ilonly.*cannot be loaded|mscoree.*(?:not found|disabled)',line,re.I):
                category,capability,stage,terminal='MANAGED_BOOTSTRAP','CLR_BOOTSTRAP','loader',True
            elif re.search(r'(?:Wine Mono is not installed|failed to load.*(?:mono|CLR runtime)|managed runtime.*missing)',line,re.I):
                category,capability,stage,terminal='MANAGED_BOOTSTRAP','MANAGED_RUNTIME','managed-runtime',True
            elif re.search(r'import_dll Library .* not found|LoadLibrary.*failed.*(?:126|0x7e)',line,re.I):
                category,capability,stage,terminal='MISSING_DEPENDENCY','DLL_PROVIDER','loader',True
            if category:
                # Retain one observation per scoped handled fault, with a count.
                # The complete bounded stream is still scanned for terminal lines.
                key = (category, pid, tid, address, stage)
                if category == 'EXCEPTION' and not terminal:
                    if key in repeated_observations:
                        item = repeated_observations[key]
                        item.details['observation_count'] = item.details.get('observation_count', 1) + 1
                        continue
                stamp=re.match(r'(\d{4}[/.-]\d{1,2}[/.-]\d{1,2}[@T ][\d:.]+)',line)
                reference=source['path']+':'+str(order)
                if source.get('byte_offset'):
                    reference=source['path']+'#byte=%d;line-in-segment=%d'%(source['byte_offset'],order)
                incidents.append(Incident('i%d'%len(incidents),category,source['path'],reference,order,
                    line[:4096], timestamp=stamp.group(1) if stamp else None, process_id=pid,thread_id=tid,
                    module=module, address=hex(address) if address is not None else None,rva=rva,symbol=symbol,
                    required_capability=capability,stage=stage,terminal=terminal,
                    confidence='DIRECT' if terminal else 'OBSERVED', ownership=source.get('ownership', 'UNATTRIBUTED')))
                if category == 'EXCEPTION' and not terminal:
                    repeated_observations[key] = incidents[-1]
    incidents.extend(structured)
    # A supplied functional oracle can contradict a compiler probe failure/fallback.
    if oracle_passed:
        for incident in incidents:
            if incident.category == 'GRAPHICS_SHADER_COMPILE':
                incident.terminal = False
                incident.contradictions.append('Supplied functional oracle passed; shader error may belong to a fallback/probe.')
    from .application import application_incidents
    incidents = application_incidents(sources, incidents, failed=failed, oracle_passed=oracle_passed,
                                     target_process_id=target_process_id, limit=MAX_INCIDENTS)
    return incidents


def primary_failure(incidents):
    def same_owner(a,b):
        if a.source != b.source:
            return False
        if a.process_id is not None or b.process_id is not None:
            return a.process_id is not None and a.process_id==b.process_id
        return a.thread_id==b.thread_id
    for item in incidents:
        if item.stage=='diagnostic-cascade':
            item.causal_role='SECONDARY'
            item.contradictions.append('Follows debugger launch and a same-thread console font failure; diagnostic cascade, not the initial blocker.')
    candidates=[i for i in incidents if i.terminal and i.stage!='diagnostic-cascade' and i.target_scope != 'CHILD' and i.category in SUPPORTED_FAILURES | {'EXCEPTION', 'APPLICATION_FATAL', 'MANAGED_EXCEPTION', 'NATIVE_EXCEPTION'}]
    if not candidates:
        return None
    # A PID-less scoped crash report can corroborate a directly owned fault.
    # Keep its evidence and unknown PID; never merge two known address spaces.
    corroborated = set()
    for item in candidates:
        if item.ownership != 'FRESH_SCOPED_FILE' or item.process_id is not None or not item.address:
            continue
        matches = [other for other in candidates if other.ownership in ('PROCESS_ATTRIBUTED', 'CAPTURED_STREAM') and other.address == item.address
                   and (item.module is None or item.module == other.module)
                   and (item.category == 'EXCEPTION' or item.category == other.category)]
        if matches and len({other.process_id or ('stream',other.source) for other in matches}) == 1:
            item.causal_role = 'SECONDARY'
            item.details['corroborates'] = [other.id for other in matches]
            corroborated.add(item.id)
    candidates = [item for item in candidates if item.id not in corroborated]
    if not candidates:
        return None
    # A fresh application log can state the failed graphics capability before
    # Wine's crash reporter faults in a text API. Require the same target Wine
    # process to have reported a graphics feature probe before that font fault;
    # otherwise the two streams remain causally ambiguous.
    direct_graphics = [item for item in candidates
                       if item.category == 'GRAPHICS_INIT' and item.ownership == 'FRESH_SCOPED_FILE'
                       and item.evidence.get('freshness') in ('NEW', 'APPENDED', 'REPLACED_IN_ISOLATED_RUN')]
    if direct_graphics:
        first = direct_graphics[0]
        def corroborates_graphics(item):
            return (item.category == first.category
                    and item.required_capability == first.required_capability
                    and item.raw_message == first.raw_message
                    and item.ownership == 'FRESH_SCOPED_FILE')
        def crash_report_fault(item):
            return (item.category == 'TEXT_FONT' and item.process_id is not None
                    and any(probe.category == 'GRAPHICS_INIT' and not probe.terminal
                            and probe.source == item.source and probe.process_id == item.process_id
                            and probe.order < item.order for probe in incidents))
        if all(corroborates_graphics(item) or crash_report_fault(item) for item in candidates):
            first.causal_role = 'PRIMARY'
            for item in candidates:
                if item is not first:
                    item.causal_role = 'SECONDARY'
            return first
    # Multiple records of one fault are corroboration, not competing failures.
    direct = []
    for item in candidates:
        if any(same_owner(item,old) and ((item.address and item.address==old.address and item.module==old.module) or
               (item.category == old.category and item.required_capability == old.required_capability)) for old in direct):
            continue
        direct.append(item)
    primary=direct[0]
    conflicts=[]
    for other in direct[1:]:
        # Only a shared ordered stream/owner permits a cascade attribution.
        if same_owner(primary,other):
            if other.order < primary.order:
                primary=other
        else:
            conflicts.append(other)
    if conflicts:
        for item in [primary,*conflicts]:
            item.contradictions.append('Competing terminal incident without proven cross-stream/process causal ordering.')
        return None
    if primary.category not in SUPPORTED_FAILURES | {'APPLICATION_FATAL', 'MANAGED_EXCEPTION', 'NATIVE_EXCEPTION'}:
        return None
    primary.causal_role='PRIMARY'
    for item in incidents:
        if item is primary:
            continue
        if same_owner(item,primary) and item.order>=primary.order:
            item.causal_role='SECONDARY'
    return primary


def process_incidents(raw, offset):
    items=[]
    for process in raw.get('subprocesses',[])[:64]:
        items.append(Incident('i%d'%(offset+len(items)), 'PROCESS_OBSERVED', 'process_sampler',
                    'run.json#/subprocesses',len(items), process.get('command',''),process_id=process.get('pid'),
                    parent_id=process.get('parent_pid'),process=process.get('command'),confidence='SAMPLED'))
    items.append(Incident('i%d'%(offset+len(items)), 'PROCESS_RESULT','runner','run.json',len(items),
                         json.dumps({k:raw.get(k) for k in ('exit_code','signal','timed_out')}),confidence='DIRECT'))
    return items
