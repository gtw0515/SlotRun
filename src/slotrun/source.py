"""One content hash over the files Git would track in the project directory."""
import hashlib
import os
import stat
import subprocess
from pathlib import PurePosixPath

from .config import canonical_bytes

MAX_FILE_BYTES = 10 * 1024**2
_PREFIX = b"slotrun-source-v1\0"


def digest(value):
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def hash_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"Expected a regular file: {path}")
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(root, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_LITERAL_PATHSPECS="1")
    # Use the explicitly supplied working tree even when called from a Git hook.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_PREFIX", "GIT_OBJECT_DIRECTORY"):
        env.pop(key, None)
    result = subprocess.run(
        ["git", "--no-pager", "-C", str(root), *args], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise ValueError(f"Git {args[0]} failed: {os.fsdecode(result.stderr).strip()}")
    return result.stdout


def _names(root, runs):
    """Tracked and untracked-but-not-ignored file names, relative to root."""
    output = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", ".")
    names = set()
    for item in output.split(b"\0"):
        if not item:
            continue
        name = os.fsdecode(item)
        if ".git" in PurePosixPath(name).parts:
            continue
        if (root / name).is_relative_to(runs):
            continue
        names.add(name)
    return sorted(names)


def hash_source(config):
    """Hash path and content of every file Git would track, excluding the record collection.

    Only project-relative paths enter the hash, so two identical trees at different
    absolute locations hash the same. Files above MAX_FILE_BYTES, symbolic links, and
    submodule directories are left out of the hash and reported in ``skipped``.
    The experiment file itself is left out because its parsed content already identifies
    the configuration; a formatting-only edit must not look like a source change.
    """
    root = config["project_root"]
    runs = config["runs_dir"].resolve()
    experiment = config["source_path"]
    experiment_name = (experiment.relative_to(root).as_posix()
                       if experiment.is_relative_to(root) else None)

    sha = hashlib.sha256(_PREFIX)
    files = []
    skipped = []
    total = 0
    for name in _names(root, runs):
        if name == experiment_name:
            continue
        path = root / name
        try:
            info = path.lstat()
        except (FileNotFoundError, NotADirectoryError):
            continue  # tracked but deleted from the working tree
        key = os.fsencode(name)
        if stat.S_ISLNK(info.st_mode):
            skipped.append({"path": name, "reason": "symlink"})
            continue
        if stat.S_ISDIR(info.st_mode):
            skipped.append({"path": name, "reason": "submodule"})
            continue
        if not stat.S_ISREG(info.st_mode):
            skipped.append({"path": name, "reason": "unsupported"})
            continue
        if info.st_size > MAX_FILE_BYTES:
            skipped.append({"path": name, "reason": "large", "size": info.st_size})
            continue
        sha.update(b"F\0" + key + b"\0" + str(info.st_size).encode("ascii") + b"\0")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError(f"Expected a regular file: {path}")
            read = 0
            while chunk := stream.read(1024 * 1024):
                sha.update(chunk)
                read += len(chunk)
            after = os.fstat(stream.fileno())
        if (read != before.st_size
                or (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns)):
            raise ValueError(f"Source changed while hashing: {name}")
        files.append(name)
        total += read
    return {"sha256": sha.hexdigest(), "file_count": len(files), "total_bytes": total,
            "files": files, "skipped": skipped}
