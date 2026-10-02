#!/usr/bin/env python3
"""Adopt an attested DEV Steam environment without copying Valve authentication."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from launcher.steam_adoption import adopt

parser = argparse.ArgumentParser()
parser.add_argument('--repository-root', required=True, type=Path)
parser.add_argument('--manifest', required=True, type=Path)
parser.add_argument('--manifest-sha256', required=True)
for name in ('prefix','runtime','libraries','home','temp'): parser.add_argument('--'+name, required=True, type=Path)
args = parser.parse_args()
raw = args.manifest.read_bytes()
if hashlib.sha256(raw).hexdigest() != args.manifest_sha256:
    raise SystemExit('Frozen manifest checksum mismatch')
config = adopt(args.repository_root,args.prefix,args.runtime,args.libraries,args.home,args.temp,json.loads(raw))
print(json.dumps({'status':'adopted', 'prefix':config['prefix'], 'runtime':config['runtime']}))
