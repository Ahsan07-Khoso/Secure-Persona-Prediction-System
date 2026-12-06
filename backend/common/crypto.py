"""
AES-256-GCM encryption for data at rest (protected files and small secrets such as 2FA keys).

Design (envelope encryption, as used by cloud KMS services):

* A 256-bit **master key** (KEK) comes from the FILE_ENCRYPTION_KEY environment variable and never
  touches the database or the disk next to the data.
* Every file gets its own random 256-bit **data key** (DEK). The file is encrypted with the DEK and
  the DEK is stored *wrapped* (encrypted with the master key) in the file's database row. Rotating
  the master key only needs re-wrapping the small DEKs, not re-encrypting every file.
* Files are encrypted in 64 KiB chunks. Each chunk uses a unique nonce (random 8-byte prefix +
  4-byte counter) and authenticates the file id and its own position, plus a "final chunk" flag,
  so chunks can't be reordered, swapped between files or truncated without detection.

This module has no Django imports so it can be unit-tested on its own.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import struct
from typing import BinaryIO, Iterable, Iterator

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ALGORITHM = "AES-256-GCM"
MAGIC = b"SPPENC1\x00"            # file header: identifies the format and version
CHUNK_SIZE = 64 * 1024
_NONCE_PREFIX_LEN = 8
_LEN = struct.Struct(">I")        # 4-byte big-endian chunk length


class CryptoError(Exception):
    """Wrong key, tampered or truncated data."""


# ----------------------------------------------------------------------------- keys
def parse_master_key(value: str | None, *, fallback_secret: str | None = None) -> bytes:
    """
    Read the master key from configuration. Accepts 32 bytes encoded as base64 (preferred) or hex.
    With no key configured, a key is derived from `fallback_secret` (development only; production
    settings refuse to start without FILE_ENCRYPTION_KEY).
    """
    value = (value or "").strip()
    if value:
        for decode in (_b64decode, bytes.fromhex):
            try:
                key = decode(value)
            except ValueError:
                continue
            if len(key) == 32:
                return key
        raise CryptoError("FILE_ENCRYPTION_KEY must be 32 bytes, base64- or hex-encoded.")
    if not fallback_secret:
        raise CryptoError("No encryption key configured.")
    return hashlib.sha256(b"spp-file-encryption-v1|" + fallback_secret.encode()).digest()


def generate_master_key() -> str:
    """A new random master key, base64-encoded, ready for the .env file."""
    return base64.b64encode(os.urandom(32)).decode()


def _b64decode(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except Exception as exc:  # binascii.Error
        raise ValueError(str(exc)) from exc


def wrap_key(master_key: bytes, data_key: bytes, *, context: str) -> str:
    """Encrypt a data key with the master key. `context` (e.g. the file's secure name) is authenticated."""
    nonce = os.urandom(12)
    sealed = AESGCM(master_key).encrypt(nonce, data_key, b"wrap|" + context.encode())
    return base64.b64encode(nonce + sealed).decode()


def unwrap_key(master_key: bytes, wrapped: str, *, context: str) -> bytes:
    try:
        raw = base64.b64decode(wrapped)
        return AESGCM(master_key).decrypt(raw[:12], raw[12:], b"wrap|" + context.encode())
    except (InvalidTag, ValueError) as exc:
        raise CryptoError("The file key couldn't be unwrapped (wrong master key or tampered record).") from exc


# ----------------------------------------------------------------------------- small secrets
def encrypt_text(master_key: bytes, plaintext: str, *, context: str) -> str:
    """Encrypt a short string (e.g. a TOTP secret) for storage in a database column."""
    nonce = os.urandom(12)
    sealed = AESGCM(master_key).encrypt(nonce, plaintext.encode(), b"text|" + context.encode())
    return "v1:" + base64.b64encode(nonce + sealed).decode()


def decrypt_text(master_key: bytes, token: str, *, context: str) -> str:
    if not token.startswith("v1:"):
        raise CryptoError("Unknown secret format.")
    try:
        raw = base64.b64decode(token[3:])
        return AESGCM(master_key).decrypt(raw[:12], raw[12:], b"text|" + context.encode()).decode()
    except (InvalidTag, ValueError) as exc:
        raise CryptoError("The secret couldn't be decrypted.") from exc


# ----------------------------------------------------------------------------- files (streaming)
def _aad(context: str, index: int, final: bool) -> bytes:
    return b"file|" + context.encode() + b"|" + str(index).encode() + (b"|final" if final else b"|more")


def _nonce(prefix: bytes, index: int) -> bytes:
    if index >= 2**32:
        raise CryptoError("File too large for this format.")
    return prefix + struct.pack(">I", index)


def _rechunk(chunks: Iterable[bytes], size: int) -> Iterator[bytes]:
    buffer = b""
    for chunk in chunks:
        buffer += chunk
        while len(buffer) >= size:
            yield buffer[:size]
            buffer = buffer[size:]
    yield buffer  # may be empty: an empty file still has one (empty) final chunk


def encrypt_chunks(data_key: bytes, chunks: Iterable[bytes], *, context: str) -> Iterator[bytes]:
    """Yield the encrypted file: header, then [length][ciphertext+tag] records."""
    aes = AESGCM(data_key)
    prefix = os.urandom(_NONCE_PREFIX_LEN)
    yield MAGIC + prefix
    pending: bytes | None = None
    index = 0
    for block in _rechunk(chunks, CHUNK_SIZE):
        if pending is not None:  # we only know a chunk is final once we've seen the next one
            sealed = aes.encrypt(_nonce(prefix, index), pending, _aad(context, index, False))
            yield _LEN.pack(len(sealed)) + sealed
            index += 1
        pending = block
    sealed = aes.encrypt(_nonce(prefix, index), pending or b"", _aad(context, index, True))
    yield _LEN.pack(len(sealed)) + sealed


def decrypt_stream(data_key: bytes, stream: BinaryIO, *, context: str) -> Iterator[bytes]:
    """Yield plaintext chunks; raises CryptoError on any tampering, reordering or truncation."""
    aes = AESGCM(data_key)
    header = stream.read(len(MAGIC) + _NONCE_PREFIX_LEN)
    if len(header) != len(MAGIC) + _NONCE_PREFIX_LEN or header[: len(MAGIC)] != MAGIC:
        raise CryptoError("Not an encrypted file (bad header).")
    prefix = header[len(MAGIC):]
    index = 0
    record = _read_record(stream)
    if record is None:
        raise CryptoError("Encrypted file is truncated.")
    while record is not None:
        following = _read_record(stream)
        final = following is None
        try:
            yield aes.decrypt(_nonce(prefix, index), record, _aad(context, index, final))
        except InvalidTag as exc:
            raise CryptoError("Encrypted file failed authentication (tampered, truncated or wrong key).") from exc
        index += 1
        record = following


def _read_record(stream: BinaryIO) -> bytes | None:
    head = stream.read(_LEN.size)
    if not head:
        return None
    if len(head) != _LEN.size:
        raise CryptoError("Encrypted file is truncated.")
    (length,) = _LEN.unpack(head)
    if length > CHUNK_SIZE + 16:
        raise CryptoError("Encrypted file is corrupt (chunk too large).")
    body = stream.read(length)
    if len(body) != length:
        raise CryptoError("Encrypted file is truncated.")
    return body


def new_data_key() -> bytes:
    return AESGCM.generate_key(bit_length=256)


def constant_time_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
