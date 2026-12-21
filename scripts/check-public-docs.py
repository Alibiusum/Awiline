#!/usr/bin/env python3
"""Check local link targets, image headers, and fence balance in public guides.

No external packages are needed. Historical research archives are deliberately
outside this check; their machine-specific evidence is retained unchanged.
Mermaid syntax requires a Mermaid renderer and is validated separately.
"""
from pathlib import Path
import re
import struct
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ['README.md', 'CONTRIBUTING.md', 'SECURITY.md',
          'docs/architecture.md', 'docs/installation.md',
          'docs/compatibility.md', 'docs/development.md',
          'docs/testing.md', 'docs/roadmap.md', 'docs/assets/README.md']
errors = []
links = 0
for name in GUIDES:
    path = ROOT / name
    body = path.read_text()
    if len(re.findall(r'^```', body, re.M)) % 2:
        errors.append(f'{name}: unbalanced fenced code block')
    targets = re.findall(r'!?\[[^\]]*\]\(([^)]+)\)', body)
    targets += re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', body)
    for target in targets:
        parsed = urlsplit(target)
        if parsed.scheme or target.startswith('#'):
            continue
        links += 1
        destination = (path.parent / unquote(parsed.path)).resolve()
        if not destination.is_relative_to(ROOT) or not destination.exists():
            errors.append(f'{name}: missing/outside target {target}')
for path in (ROOT / 'docs/assets/screenshots').glob('*.png'):
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n' or len(data) < 24:
        errors.append(f'{path.name}: invalid PNG header')
    else:
        width, height = struct.unpack('>II', data[16:24])
        if not width or not height:
            errors.append(f'{path.name}: empty image')
for path in (ROOT / 'docs/assets/screenshots').glob('*.jpg'):
    data = path.read_bytes()
    if not data.startswith(b'\xff\xd8\xff') or not data.endswith(b'\xff\xd9'):
        errors.append(f'{path.name}: invalid JPEG markers')
if errors:
    raise SystemExit('\n'.join(errors))
print(f'Public guides: {len(GUIDES)}; local targets checked: {links}; PASS')
