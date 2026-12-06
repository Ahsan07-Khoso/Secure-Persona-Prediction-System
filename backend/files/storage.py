"""
Private file storage. Files live under PROTECTED_FILES_ROOT (outside any web-served folder) as
<year>/<month>/<uuid4><ext>. The database stores only that relative path; every access resolves it
and checks it is still inside the root, so a tampered path can never reach other files.
"""
from __future__ import annotations

import hashlib
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Iterable

from common import crypto


class StorageError(Exception):
    pass


def resolve_inside(root: Path, relative: str) -> Path:
    root = Path(root).resolve()
    path = (root / relative).resolve()
    if root not in path.parents:
        raise StorageError("Stored path points outside the protected storage root.")
    return path


def save_stream(root: Path, chunks: Iterable[bytes], extension: str, *,
                data_key: bytes | None = None) -> tuple[str, str, str, int]:
    """
    Write chunks to a new random file. Returns (relative_path, secure_filename, sha256, size).
    With `data_key`, the bytes are AES-256-GCM encrypted on the way to disk (common/crypto.py);
    the SHA-256 and size always describe the original (plaintext) content.
    """
    now = datetime.now(timezone.utc)
    secure_name = f"{uuid.uuid4().hex}{extension}"
    relative = f"{now:%Y}/{now:%m}/{secure_name}"
    path = resolve_inside(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0

    def plaintext():
        nonlocal size
        for chunk in chunks:
            digest.update(chunk)
            size += len(chunk)
            yield chunk

    output = crypto.encrypt_chunks(data_key, plaintext(), context=secure_name) if data_key else plaintext()
    with open(path, "xb") as out:  # "x": never overwrite an existing file
        for block in output:
            out.write(block)
    try:
        os.chmod(path, 0o600)  # owner read/write only (no effect on Windows)
    except OSError:
        pass
    return relative, secure_name, digest.hexdigest(), size


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def remove(root: Path, relative: str) -> None:
    try:
        resolve_inside(root, relative).unlink(missing_ok=True)
    except StorageError:
        pass


def iter_file(stream: BinaryIO, chunk_size: int = 65536):
    stream.seek(0)
    while chunk := stream.read(chunk_size):
        yield chunk


def read_decrypted(root: Path, relative: str, *, data_key: bytes, context: str, max_bytes: int) -> tuple[bytes, str]:
    """Decrypt a stored file into memory. Returns (plaintext, sha256). Raises crypto.CryptoError if tampered."""
    path = resolve_inside(root, relative)
    digest = hashlib.sha256()
    parts: list[bytes] = []
    total = 0
    with open(path, "rb") as fh:
        for chunk in crypto.decrypt_stream(data_key, fh, context=context):
            total += len(chunk)
            if total > max_bytes:
                raise crypto.CryptoError("Decrypted file is larger than allowed.")
            digest.update(chunk)
            parts.append(chunk)
    return b"".join(parts), digest.hexdigest()
