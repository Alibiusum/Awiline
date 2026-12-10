"""Resolve immutable app resources separately from owned, mutable user state."""
import os
from pathlib import Path

MARKER = b'awiline-standalone-v1\n'

class Layout:
    def __init__(self, root=None, *, anchor=None):
        anchor = Path(anchor or __file__).resolve()
        candidates = [p for p in anchor.parents if p.name == 'Contents' and p.parent.suffix == '.app']
        self.contents = candidates[0] if candidates else None
        if self.contents is not None:
            marker = self.contents/'Resources/standalone-layout'
            if marker.is_symlink() or not marker.is_file() or marker.stat().st_size != len(MARKER):
                raise ValueError('Invalid standalone layout marker')
            with marker.open('rb') as stream: marker_bytes=stream.read(len(MARKER)+1)
            if marker_bytes != MARKER: raise ValueError('Invalid standalone layout marker')
            self.code_root = self.contents/'Resources/app'
            if not anchor.is_relative_to(self.code_root):
                raise ValueError('Code is outside the standalone application resources')
            raw = root if root is not None else os.environ.get('AWILINE_DATA_ROOT', str(Path.home()/'Library/Application Support/Awiline'))
            raw = Path(raw)
            if not raw.is_absolute(): raise ValueError('Awiline data root must be absolute')
            self.root = raw.resolve()
            if self.root.is_relative_to(self.contents.parent) or self.root == Path('/'):
                raise ValueError('Awiline data root must be outside the application')
            for parent in (raw, *raw.parents):
                if parent.exists():
                    if parent.is_symlink() or parent.stat().st_uid != os.getuid():
                        raise ValueError('Awiline data root must be owned by the current user')
                    break
            self.dev_root = self.root
            self.runtime_root = self.contents/'Frameworks/Wine'
        else:
            self.root = Path(root).resolve() if root is not None else anchor.parents[1]
            self.code_root = self.root
            self.dev_root = self.root/'.awiline-dev'
            self.runtime_root = self.dev_root/'build/wine-11.0-rosetta'
        self.packaged = self.contents is not None

    def bundle_path(self, relative):
        if self.contents is None: raise ValueError('Standalone application required')
        relative = Path(relative)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Bundle path must be contained and relative')
        path = (self.contents/relative).resolve()
        if not path.is_relative_to(self.contents): raise ValueError('Bundle path escapes application')
        return path

    def managed(self, path):
        return Path(path).resolve().is_relative_to(self.dev_root)

    def accepts_runtime(self, path):
        path = Path(path).resolve()
        return path == self.runtime_root.resolve() if self.packaged else path.is_relative_to(self.dev_root)


def dev_root(root): return Layout(root).dev_root
def code_root(root): return Layout(root).code_root
def runtime_root(root): return Layout(root).runtime_root
