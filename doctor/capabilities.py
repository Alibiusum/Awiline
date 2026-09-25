"""Effective, architecture-aware capabilities. Presence is not usability."""
from pathlib import Path
import json
import hashlib
import re
import struct


def pe_layout(path):
    """Small bounded PE reader shared by CLR metadata and loaded-module mapping."""
    with Path(path).open('rb') as stream:
        data = stream.read(4096)
        if data[:2] != b'MZ':
            raise ValueError('not PE')
        off = struct.unpack_from('<I', data, 60)[0]
        if off > 1_000_000:
            raise ValueError('PE header out of bounds')
        stream.seek(off)
        header = stream.read(8192)
    if header[:4] != b'PE\0\0':
        raise ValueError('not PE')
    machine, count = struct.unpack_from('<HH', header, 4)
    opt_size = struct.unpack_from('<H', header, 20)[0]
    magic = struct.unpack_from('<H', header, 24)[0]
    if magic not in (0x10b, 0x20b) or count > 96:
        raise ValueError('unsupported PE')
    base = struct.unpack_from('<Q' if magic == 0x20b else '<I', header, 24 + (24 if magic == 0x20b else 28))[0]
    size = struct.unpack_from('<I', header, 24 + 56)[0]
    sections = [struct.unpack_from('<IIII', header, 24 + opt_size + i*40 + 8) for i in range(count)]
    return {'base': base, 'size': size, 'machine': machine, 'header': header, 'magic': magic,
            'sections': sections, 'optional_size': opt_size}


def clr_metadata(path):
    try:
        pe = pe_layout(path)
        directory = 24 + (112 if pe['magic'] == 0x20b else 96) + 14*8
        if pe['optional_size'] < directory + 8 - 24:
            return {}
        rva, size = struct.unpack_from('<II', pe['header'], directory)
        if not rva or size < 20:
            return {}
        def offset(address):
            for _, start, raw_size, raw in pe['sections']:
                if start <= address < start + raw_size:
                    return raw + address - start
            raise ValueError('unmapped CLR metadata')
        with Path(path).open('rb') as stream:
            stream.seek(offset(rva)); clr = stream.read(24)
            metadata_rva, _, flags = struct.unpack_from('<III', clr, 8)
            stream.seek(offset(metadata_rva)); metadata = stream.read(512)
        version = None
        if metadata[:4] == b'BSJB':
            length = struct.unpack_from('<I', metadata, 12)[0]
            if length <= 256:
                version = metadata[16:16+length].rstrip(b'\0').decode('ascii', errors='replace')
        return {'corflags': hex(flags), 'il_only': bool(flags & 1), 'requires_32bit': bool(flags & 2),
                'metadata_version': version, 'metadata_version_is_runtime_requirement': False}
    except (OSError, ValueError, struct.error):
        return {'metadata_unavailable': True}


def coff_function(path, rva):
    """Nearest function in the same PE code section, without an external debugger."""
    try:
        pe=pe_layout(path)
        offset,count=struct.unpack_from('<II',pe['header'],12)
        if not offset or not 0 < count <= 100_000:
            return None
        with Path(path).open('rb') as stream:
            stream.seek(offset); symbols=stream.read(count*18)
            length=struct.unpack('<I',stream.read(4))[0]
            if not 4 <= length <= 2_000_000:
                return None
            strings=stream.read(length-4)
        best=None;index=0
        while index<count:
            entry=symbols[index*18:(index+1)*18]
            value,section,typ,_,aux=struct.unpack_from('<IhHBB',entry,8)
            if 0<section<=len(pe['sections']) and typ & 0x20:
                virtual_size,start,_,_=pe['sections'][section-1]
                address=start+value
                if start<=rva<start+virtual_size and address<=rva and (best is None or address>best[0]):
                    if entry[:4]==b'\0'*4:
                        name_offset=struct.unpack_from('<I',entry,4)[0]-4
                        name=strings[name_offset:].split(b'\0',1)[0] if 0<=name_offset<len(strings) else b''
                    else:
                        name=entry[:8].rstrip(b'\0')
                    best=(address,name.decode('ascii',errors='replace').lstrip('_').split('@')[0])
            index+=1+aux
        return best[1] if best and best[1] else None
    except (OSError, ValueError, struct.error):
        return None


def dll_override(value, name):
    found = None
    for group in value.split(';'):
        names, sep, mode = group.partition('=')
        if sep and name.lower() in [n.strip().lower().removesuffix('.dll') for n in names.split(',')]:
            found = mode.strip().lower()
    return found


def effective_capabilities(runtime, prefix, pe, overrides='', incidents=()):
    features = runtime.get('features', {})
    prefix = Path(prefix)
    result = {}
    for capability, feature in [('TEXT_RASTERIZER','freetype'), ('AUDIO_ENDPOINTS','coreaudio'),
                                ('MANAGED_RUNTIME','mono'), ('VULKAN','vulkan')]:
        value = features.get(feature)
        result[capability] = {'state': 'AVAILABLE' if value is True else 'MISSING' if value is False else 'UNKNOWN',
                              'evidence': {'runtime_feature': feature, 'value': value},
                              'scope': 'manifest support; successful application use is not implied'}
    clr = pe.get('clr_metadata', {})
    native_clr = pe.get('clr_header') and clr.get('il_only') and not clr.get('requires_32bit')
    folder = 'system32' if pe.get('architecture') == 'x64' or native_clr else 'syswow64'
    dll = prefix / 'drive_c/windows' / folder / 'mscoree.dll'
    mode = dll_override(overrides, 'mscoree')
    # The process environment takes precedence over Wine registry load order.
    registry_mode = None
    for name in ('system.reg', 'user.reg'):
        path = prefix / name
        if not path.is_file():
            continue
        with path.open(errors='replace') as stream:
            text = stream.read(2_000_000)
        sections = re.findall(r'\[([^\n]+)\][^\n]*\n([^\[]*)', text)
        for key, values in sections:
            if key.endswith('Wine\\\\DllOverrides'):
                match = re.search(r'^"mscoree"="([^"]*)"', values, re.M | re.I)
                if match:
                    registry_mode = match[1]
    effective_mode = mode if mode is not None else registry_mode
    result['CLR_BOOTSTRAP'] = {'state': 'DISABLED' if effective_mode == '' else 'AVAILABLE' if dll.is_file() else 'MISSING',
                               'file_present': dll.is_file(), 'path': str(dll), 'architecture_directory': folder,
                               'environment_override': mode, 'registry_override': registry_mode,
                               'effective_override': effective_mode}
    installed=prefix/'.doctor-dependencies.json'
    providers=[]
    if installed.is_file() and installed.stat().st_size<=1_000_000:
        try:
            providers=json.loads(installed.read_text())
        except (ValueError,OSError):
            pass
    if not isinstance(providers,list) or len(providers)>64:
        providers=[]
    checked=[]
    for item in providers:
        if not isinstance(item,dict):
            continue
        path=(prefix/str(item.get('path',''))).resolve()
        valid=prefix.resolve() in path.parents and path.is_file() and path.stat().st_size<=64_000_000
        if valid:
            digest=hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):
                    digest.update(chunk)
            valid=digest.hexdigest()==item.get('sha256')
        checked.append({**item,'payload_verified':valid})
    result['DLL_PROVIDER']={'state':('AVAILABLE' if all(p['payload_verified'] for p in checked) else 'MISSING') if checked else 'UNKNOWN',
                            'installed_components':checked,'scope':'hash-verified isolated app-local installation'}
    result['GRAPHICS_RENDERER']={'state':'AVAILABLE' if features.get('wined3d') else 'UNKNOWN',
                                 'backend':runtime.get('graphics_backend'), 'scope':'renderer presence, not correct output'}
    result['SHADER_COMPILER']={'state':'UNKNOWN','scope':'compiler presence does not establish shader-language compatibility'}
    for incident in incidents:
        if incident.category=='MISSING_DEPENDENCY' and incident.terminal:
            result['DLL_PROVIDER'].update(state='MISSING',evidence_ref=incident.evidence_ref)
        if incident.required_capability == 'MANAGED_RUNTIME' and incident.terminal:
            result['MANAGED_RUNTIME'] = {'state': 'MISSING', 'evidence_ref': incident.evidence_ref}
        if incident.category == 'AUDIO_INIT' and incident.stage == 'audio-endpoints':
            result['AUDIO_ENDPOINTS'] = {'state': 'MISSING', 'evidence_ref': incident.evidence_ref,
                                         'scope': 'no usable endpoint observed in this run'}
    return result
