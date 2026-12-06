"""AES-256-GCM envelope encryption (common/crypto.py). No database needed."""
import base64
import io
import os

import pytest

from common import crypto

KEK = bytes(range(32))


def _encrypt(data: bytes, context: str = "file-1", key: bytes = KEK) -> bytes:
    return b"".join(crypto.encrypt_chunks(key, [data], context=context))


def _decrypt(blob: bytes, context: str = "file-1", key: bytes = KEK) -> bytes:
    return b"".join(crypto.decrypt_stream(key, io.BytesIO(blob), context=context))


@pytest.mark.parametrize("size", [0, 1, crypto.CHUNK_SIZE - 1, crypto.CHUNK_SIZE, crypto.CHUNK_SIZE * 3 + 17])
def test_round_trip_for_any_size(size):
    data = os.urandom(size)
    blob = _encrypt(data)
    assert blob.startswith(crypto.MAGIC)
    if size >= 16:  # a 1-byte value can appear in random ciphertext by chance
        assert data not in blob
    assert _decrypt(blob) == data


def test_ciphertext_is_different_every_time():
    assert _encrypt(b"same content") != _encrypt(b"same content")


def test_wrong_key_is_rejected():
    blob = _encrypt(b"secret report")
    with pytest.raises(crypto.CryptoError):
        _decrypt(blob, key=bytes(32))


def test_file_cannot_be_swapped_to_another_record():
    blob = _encrypt(b"secret report", context="file-1")
    with pytest.raises(crypto.CryptoError):
        _decrypt(blob, context="file-2")


def test_tampered_byte_is_detected():
    blob = bytearray(_encrypt(b"x" * 1000))
    blob[-5] ^= 0x01
    with pytest.raises(crypto.CryptoError):
        _decrypt(bytes(blob))


def test_truncation_after_a_whole_chunk_is_detected():
    data = os.urandom(crypto.CHUNK_SIZE * 2 + 10)
    blob = _encrypt(data)
    first_record_end = len(crypto.MAGIC) + 8 + 4 + crypto.CHUNK_SIZE + 16
    with pytest.raises(crypto.CryptoError):
        _decrypt(blob[:first_record_end])  # drops the later chunks cleanly at a record boundary


def test_not_encrypted_input_is_rejected():
    with pytest.raises(crypto.CryptoError, match="bad header"):
        _decrypt(b"%PDF-1.7 plain file")


def test_key_wrapping_round_trip_and_context_binding():
    dek = crypto.new_data_key()
    wrapped = crypto.wrap_key(KEK, dek, context="abc.pdf")
    assert crypto.unwrap_key(KEK, wrapped, context="abc.pdf") == dek
    with pytest.raises(crypto.CryptoError):
        crypto.unwrap_key(KEK, wrapped, context="other.pdf")


def test_secret_text_round_trip():
    token = crypto.encrypt_text(KEK, "JBSWY3DPEHPK3PXP", context="mfa:7")
    assert "JBSWY3DP" not in token
    assert crypto.decrypt_text(KEK, token, context="mfa:7") == "JBSWY3DPEHPK3PXP"
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt_text(KEK, token, context="mfa:8")


def test_master_key_parsing():
    raw = os.urandom(32)
    assert crypto.parse_master_key(base64.b64encode(raw).decode()) == raw
    assert crypto.parse_master_key(raw.hex()) == raw
    assert len(crypto.parse_master_key("", fallback_secret="dev-secret")) == 32
    with pytest.raises(crypto.CryptoError):
        crypto.parse_master_key("too-short")
    assert len(base64.b64decode(crypto.generate_master_key())) == 32
