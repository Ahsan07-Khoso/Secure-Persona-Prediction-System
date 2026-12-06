"""Pure-Python tests: run without Django."""
import hashlib

import pytest

from files.storage import StorageError, resolve_inside, save_stream, sha256_of


def test_saved_under_random_name_with_correct_hash(tmp_path):
    data = [b"hello ", b"world"]
    relative, secure, sha, size = save_stream(tmp_path, data, ".txt")
    stored = tmp_path / relative
    assert stored.read_bytes() == b"hello world" and size == 11
    assert sha == hashlib.sha256(b"hello world").hexdigest() == sha256_of(stored)
    assert secure.endswith(".txt") and len(secure) == 36 and "hello" not in relative


def test_two_uploads_never_share_a_path(tmp_path):
    a = save_stream(tmp_path, [b"x"], ".txt")[0]
    b = save_stream(tmp_path, [b"x"], ".txt")[0]
    assert a != b


@pytest.mark.parametrize("bad", ["../outside.txt", "../../etc/passwd", "/etc/passwd", "2026/../../x"])
def test_paths_outside_the_root_are_refused(tmp_path, bad):
    with pytest.raises(StorageError):
        resolve_inside(tmp_path / "root", bad)
