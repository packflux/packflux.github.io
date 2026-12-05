"""Unified Virtual / Disk Filesystem abstraction for PackForge.

Supports:
- DiskFS: Live read/write directly to Windows/Linux folders (with path traversal protection).
- MemoryFS: Pure in-memory FS for Browser/Pyodide sessions and unit tests.
- CompositeFS: Mounts separate prefixes ('datapack', 'resourcepack', '.mcide') to different
  underlying FS instances — enabling live editing of a datapack directly inside a Minecraft
  world folder alongside a resourcepack in another folder.
"""

from __future__ import annotations

import os
import posixpath
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def norm_rel(path: str) -> str:
    """Normalize a virtual relative POSIX path and reject path traversal."""
    cleaned = path.replace("\\", "/").strip()
    while cleaned.startswith("/"):
        cleaned = cleaned[1:]
    if not cleaned or cleaned == ".":
        return ""
    normed = posixpath.normpath(cleaned)
    if normed == ".":
        return ""
    if normed == ".." or normed.startswith("../") or "/../" in normed:
        raise ValueError(f"Invalid path (traversal rejected): {path!r}")
    return normed


class BaseFS:
    """Abstract filesystem interface using normalized relative POSIX paths."""

    def exists(self, path: str) -> bool:
        raise NotImplementedError

    def is_dir(self, path: str) -> bool:
        raise NotImplementedError

    def is_file(self, path: str) -> bool:
        raise NotImplementedError

    def read_bytes(self, path: str) -> bytes:
        raise NotImplementedError

    def read_text(self, path: str) -> str:
        return self.read_bytes(path).decode("utf-8", errors="replace")

    def write_bytes(self, path: str, data: bytes) -> None:
        raise NotImplementedError

    def write_text(self, path: str, text: str) -> None:
        self.write_bytes(path, text.encode("utf-8"))

    def mkdir(self, path: str) -> None:
        raise NotImplementedError

    def delete(self, path: str) -> None:
        raise NotImplementedError

    def rename(self, old_path: str, new_path: str) -> None:
        raise NotImplementedError

    def list_files(self, prefix: str = "") -> List[str]:
        """Return sorted list of all file paths under prefix."""
        raise NotImplementedError

    def list_dirs(self, prefix: str = "") -> List[str]:
        """Return sorted list of all directory paths under prefix."""
        raise NotImplementedError

    def describe(self) -> str:
        return self.__class__.__name__


class DiskFS(BaseFS):
    """Live local filesystem rooted at a directory on Windows or Linux."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, path: str) -> Path:
        rel = norm_rel(path)
        target = (self.root / rel).resolve() if rel else self.root
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"Path escapes workspace root: {path!r}") from exc
        return target

    def exists(self, path: str) -> bool:
        return self._resolve(path).exists()

    def is_dir(self, path: str) -> bool:
        return self._resolve(path).is_dir()

    def is_file(self, path: str) -> bool:
        return self._resolve(path).is_file()

    def read_bytes(self, path: str) -> bytes:
        target = self._resolve(path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        return target.read_bytes()

    def write_bytes(self, path: str, data: bytes) -> None:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def mkdir(self, path: str) -> None:
        self._resolve(path).mkdir(parents=True, exist_ok=True)

    def delete(self, path: str) -> None:
        rel = norm_rel(path)
        if not rel:
            raise ValueError("Cannot delete workspace root")
        target = self._resolve(rel)
        if not target.exists():
            return
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

    def rename(self, old_path: str, new_path: str) -> None:
        src = self._resolve(old_path)
        dst = self._resolve(new_path)
        if not src.exists():
            raise FileNotFoundError(f"Source not found: {old_path}")
        if dst.exists():
            raise FileExistsError(f"Destination already exists: {new_path}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)

    def list_files(self, prefix: str = "") -> List[str]:
        base = self._resolve(prefix)
        if not base.exists():
            return []
        result: List[str] = []
        for dirpath, dirnames, filenames in os.walk(base):
            # Ignore OS clutter and git internals
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__"}]
            for fname in filenames:
                if fname in {".DS_Store", "Thumbs.db"}:
                    continue
                full = Path(dirpath) / fname
                rel = full.relative_to(self.root).as_posix()
                result.append(rel)
        result.sort()
        return result

    def list_dirs(self, prefix: str = "") -> List[str]:
        base = self._resolve(prefix)
        if not base.exists():
            return []
        result: List[str] = []
        for dirpath, dirnames, _ in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__"}]
            for dname in dirnames:
                full = Path(dirpath) / dname
                rel = full.relative_to(self.root).as_posix()
                result.append(rel)
        result.sort()
        return result

    def describe(self) -> str:
        return str(self.root)


class MemoryFS(BaseFS):
    """In-memory filesystem for Browser/Pyodide sessions and unit tests."""

    def __init__(self) -> None:
        self._files: Dict[str, bytes] = {}
        self._dirs: set[str] = {""}

    def _ensure_parents(self, rel: str) -> None:
        parts = rel.split("/")
        for i in range(1, len(parts)):
            self._dirs.add("/".join(parts[:i]))

    def exists(self, path: str) -> bool:
        rel = norm_rel(path)
        return rel in self._files or rel in self._dirs

    def is_dir(self, path: str) -> bool:
        return norm_rel(path) in self._dirs

    def is_file(self, path: str) -> bool:
        return norm_rel(path) in self._files

    def read_bytes(self, path: str) -> bytes:
        rel = norm_rel(path)
        if rel not in self._files:
            raise FileNotFoundError(f"File not found: {path}")
        return self._files[rel]

    def write_bytes(self, path: str, data: bytes) -> None:
        rel = norm_rel(path)
        if not rel:
            raise ValueError("Cannot write to root directory")
        self._ensure_parents(rel)
        self._files[rel] = bytes(data)

    def mkdir(self, path: str) -> None:
        rel = norm_rel(path)
        if not rel:
            return
        self._ensure_parents(rel)
        self._dirs.add(rel)

    def delete(self, path: str) -> None:
        rel = norm_rel(path)
        if not rel:
            raise ValueError("Cannot delete workspace root")
        if rel in self._files:
            del self._files[rel]
            return
        prefix = rel + "/"
        for f in [k for k in self._files if k.startswith(prefix)]:
            del self._files[f]
        for d in [k for k in self._dirs if k == rel or k.startswith(prefix)]:
            self._dirs.discard(d)

    def rename(self, old_path: str, new_path: str) -> None:
        src = norm_rel(old_path)
        dst = norm_rel(new_path)
        if not self.exists(src):
            raise FileNotFoundError(f"Source not found: {old_path}")
        if self.exists(dst):
            raise FileExistsError(f"Destination already exists: {new_path}")
        if src in self._files:
            self._ensure_parents(dst)
            self._files[dst] = self._files.pop(src)
            return
        # Directory rename
        src_prefix = src + "/"
        self.mkdir(dst)
        moved_files = [(k, v) for k, v in list(self._files.items()) if k.startswith(src_prefix)]
        for k, v in moved_files:
            del self._files[k]
            self.write_bytes(dst + "/" + k[len(src_prefix):], v)
        moved_dirs = [d for d in list(self._dirs) if d == src or d.startswith(src_prefix)]
        for d in moved_dirs:
            self._dirs.discard(d)
            if d.startswith(src_prefix):
                self.mkdir(dst + "/" + d[len(src_prefix):])

    def list_files(self, prefix: str = "") -> List[str]:
        rel = norm_rel(prefix)
        if not rel:
            return sorted(self._files.keys())
        pfx = rel + "/"
        return sorted(k for k in self._files if k == rel or k.startswith(pfx))

    def list_dirs(self, prefix: str = "") -> List[str]:
        rel = norm_rel(prefix)
        if not rel:
            return sorted(d for d in self._dirs if d)
        pfx = rel + "/"
        return sorted(d for d in self._dirs if d.startswith(pfx))

    def describe(self) -> str:
        return "In-Memory Workspace"


class CompositeFS(BaseFS):
    """Mounts separate BaseFS roots under top-level prefixes (datapack, resourcepack, .mcide)."""

    def __init__(self, mounts: Dict[str, BaseFS]) -> None:
        self.mounts: Dict[str, BaseFS] = {norm_rel(k): v for k, v in mounts.items()}

    def _route(self, path: str) -> Tuple[Optional[str], Optional[BaseFS], str]:
        rel = norm_rel(path)
        if not rel:
            return None, None, ""
        parts = rel.split("/", 1)
        head = parts[0]
        tail = parts[1] if len(parts) > 1 else ""
        if head in self.mounts:
            return head, self.mounts[head], tail
        return None, None, rel

    def exists(self, path: str) -> bool:
        rel = norm_rel(path)
        if not rel:
            return True
        head, fs, tail = self._route(rel)
        if fs is None:
            return False
        return True if not tail else fs.exists(tail)

    def is_dir(self, path: str) -> bool:
        rel = norm_rel(path)
        if not rel:
            return True
        head, fs, tail = self._route(rel)
        if fs is None:
            return False
        return True if not tail else fs.is_dir(tail)

    def is_file(self, path: str) -> bool:
        head, fs, tail = self._route(path)
        if fs is None or not tail:
            return False
        return fs.is_file(tail)

    def read_bytes(self, path: str) -> bytes:
        head, fs, tail = self._route(path)
        if fs is None or not tail:
            raise FileNotFoundError(f"File not found: {path}")
        return fs.read_bytes(tail)

    def write_bytes(self, path: str, data: bytes) -> None:
        head, fs, tail = self._route(path)
        if fs is None or not tail:
            raise ValueError(f"Path outside mounted packs: {path}")
        fs.write_bytes(tail, data)

    def mkdir(self, path: str) -> None:
        head, fs, tail = self._route(path)
        if fs is None:
            raise ValueError(f"Path outside mounted packs: {path}")
        if tail:
            fs.mkdir(tail)

    def delete(self, path: str) -> None:
        head, fs, tail = self._route(path)
        if fs is None or not tail:
            raise ValueError(f"Cannot delete mount root: {path}")
        fs.delete(tail)

    def rename(self, old_path: str, new_path: str) -> None:
        h1, fs1, t1 = self._route(old_path)
        h2, fs2, t2 = self._route(new_path)
        if fs1 is None or fs2 is None or not t1 or not t2:
            raise ValueError("Invalid rename across mount roots")
        if h1 == h2:
            fs1.rename(t1, t2)
        else:
            if fs1.is_file(t1):
                fs2.write_bytes(t2, fs1.read_bytes(t1))
                fs1.delete(t1)
            else:
                raise ValueError("Cross-pack directory move is not supported")

    def list_files(self, prefix: str = "") -> List[str]:
        rel = norm_rel(prefix)
        if not rel:
            out: List[str] = []
            for name, fs in sorted(self.mounts.items()):
                for f in fs.list_files():
                    out.append(f"{name}/{f}")
            return sorted(out)
        head, fs, tail = self._route(rel)
        if fs is None:
            return []
        return [f"{head}/{f}" for f in fs.list_files(tail)]

    def list_dirs(self, prefix: str = "") -> List[str]:
        rel = norm_rel(prefix)
        if not rel:
            out: List[str] = []
            for name, fs in sorted(self.mounts.items()):
                out.append(name)
                for d in fs.list_dirs():
                    out.append(f"{name}/{d}")
            return sorted(out)
        head, fs, tail = self._route(rel)
        if fs is None:
            return []
        return [f"{head}/{d}" for d in fs.list_dirs(tail)]

    def describe(self) -> str:
        return ", ".join(f"{k}={v.describe()}" for k, v in self.mounts.items())
