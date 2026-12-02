"""Install, update and remove HaqEngine from a pinned, checksum-verified release.

Only `libhaqengine.so` and the layer manifest template are taken from the archive; nothing in it is
executed. Files are swapped in by rename, so a running game keeps the old library and a failed update
leaves the previous version in place. Files at the install paths that are not HaqEngine's are never
replaced or removed.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Callable, NamedTuple

from .fsutil import atomic_write, clear_path
from .install import InstallResult, _names, _sha256, extract_archive
from .manifest import forget_paths, load_manifest, record_paths

LAYER_NAME = "VK_LAYER_ENOTHERMS_haqengine"
LIB_NAME = "libhaqengine.so"
TEMPLATE_NAME = "haqengine.json.in"


def lib_path(local_dir: Path) -> Path:
    return Path(local_dir) / "lib" / LIB_NAME


def layer_manifest_path(local_dir: Path) -> Path:
    return Path(local_dir) / "share" / "vulkan" / "implicit_layer.d" / "haqengine.json"


def version_path(data_dir: Path) -> Path:
    return Path(data_dir) / "haqengine-version"


def is_haqengine_manifest(path: Path) -> bool:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data["layer"]["name"] == LAYER_NAME
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _read_version(data_dir: Path) -> str | None:
    try:
        text = version_path(data_dir).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def is_installed(local_dir: Path) -> bool:
    return lib_path(local_dir).is_file() and is_haqengine_manifest(layer_manifest_path(local_dir))


def engine_status(local_dir: Path, data_dir: Path, pinned: str) -> dict:
    installed = is_installed(local_dir)
    version = _read_version(data_dir) if installed else None
    return {"installed": installed, "version": version, "pinned": pinned, "update_available": installed and version != pinned}


def _ownership_problem(local_dir: Path, record_to: Path | None) -> str | None:
    """Why the files at the install paths may not be touched, or None when they are absent or HaqEngine's."""
    manifest = layer_manifest_path(local_dir)
    lib = lib_path(local_dir)
    manifest_ours = is_haqengine_manifest(manifest)
    if os.path.lexists(manifest) and not manifest_ours:
        return f"{manifest} belongs to another layer"
    if os.path.lexists(lib) and not manifest_ours:
        recorded = record_to is not None and str(lib) in load_manifest(record_to).paths
        if not recorded:
            return f"{lib} exists but is not a HaqEngine install"
    if os.path.islink(lib) or os.path.islink(manifest):
        return "refusing to replace a symbolic link"
    return None


def _member(names: list[Path], file_name: str) -> Path:
    found = [n for n in names if n.name == file_name]
    if len(found) != 1:
        raise ValueError(f"release must contain exactly one {file_name}")
    return found[0]


def _render(template: str, lib: Path) -> str:
    text = template.replace("@LIBRARY_PATH@", json.dumps(str(lib))[1:-1])
    data = json.loads(text)
    if data.get("layer", {}).get("name") != LAYER_NAME or data["layer"].get("library_path") != str(lib):
        raise ValueError("release manifest template is not HaqEngine's")
    return text


def _replace_file(src: Path, dest: Path, mode: int) -> None:
    tmp = dest.with_name(dest.name + ".haqgen-new")
    clear_path(tmp)
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode)
        with os.fdopen(fd, "wb") as out, open(src, "rb") as data:
            shutil.copyfileobj(data, out)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def install_haqengine(
    local_dir: Path,
    data_dir: Path,
    record_to: Path,
    fetch: Callable[[str, Path], None],
    url: str,
    sha256: str,
    version: str,
) -> InstallResult:
    local_dir, data_dir = Path(local_dir), Path(data_dir)
    archive = data_dir / ".haqengine-download.tmp"
    unpack = data_dir / ".haqengine-unpack"
    lib, manifest = lib_path(local_dir), layer_manifest_path(local_dir)
    try:
        problem = _ownership_problem(local_dir, record_to)
        if problem:
            raise FileExistsError(problem)
        data_dir.mkdir(parents=True, exist_ok=True)
        clear_path(archive)
        clear_path(unpack)
        fetch(url, archive)
        if _sha256(archive) != sha256.lower():
            raise ValueError("Checksum mismatch: the downloaded file is not the expected release")
        names = _names(archive)
        lib_member = _member(names, LIB_NAME)
        template_member = _member(names, TEMPLATE_NAME)
        unpack.mkdir()
        extract_archive(archive, unpack)
        rendered = _render((unpack / template_member).read_text(encoding="utf-8"), lib)
        problem = _ownership_problem(local_dir, record_to)
        if problem:
            raise FileExistsError(problem)
        lib.parent.mkdir(parents=True, exist_ok=True)
        manifest.parent.mkdir(parents=True, exist_ok=True)
        record_paths(record_to, [lib, manifest])
        _replace_file(unpack / lib_member, lib, 0o755)
        atomic_write(manifest, rendered)
        atomic_write(version_path(data_dir), version + "\n")
        return InstallResult(True, None, [lib, manifest])
    except Exception as exc:
        return InstallResult(False, str(exc) or exc.__class__.__name__, [])
    finally:
        for leftover in (archive, unpack):
            try:
                clear_path(leftover)
            except OSError:
                pass


class RemoveResult(NamedTuple):
    ok: bool
    error: str | None
    detail: str | None


def remove_haqengine(local_dir: Path, data_dir: Path, record_to: Path | None = None) -> RemoveResult:
    """Removes the manifest first, so a failure part-way leaves the engine installed and retryable.
    `error` is "not_haqengine" when the files are not HaqEngine's, "remove_failed" on an I/O error."""
    problem = _ownership_problem(local_dir, record_to)
    if problem:
        return RemoveResult(False, "not_haqengine", problem)
    lib, manifest = lib_path(local_dir), layer_manifest_path(local_dir)
    try:
        manifest.unlink(missing_ok=True)
        lib.unlink(missing_ok=True)
        version_path(data_dir).unlink(missing_ok=True)
    except OSError as exc:
        return RemoveResult(False, "remove_failed", str(exc) or exc.__class__.__name__)
    if record_to is not None:
        try:
            forget_paths(record_to, [lib, manifest])
        except OSError:
            pass
    return RemoveResult(True, None, None)
