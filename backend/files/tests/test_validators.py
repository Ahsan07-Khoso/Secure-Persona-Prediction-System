"""Pure-Python tests: run without Django."""
import io

import pytest

from files.tests import samples
from files.validators import UploadRejected, sanitize_filename, validate_upload

ALLOWED = [".pdf", ".docx", ".xlsx", ".csv", ".txt", ".png", ".jpg", ".jpeg"]
MAX = 1024 * 1024


def check(name, data, max_bytes=MAX):
    return validate_upload(name, len(data), io.BytesIO(data), allowed_extensions=ALLOWED, max_bytes=max_bytes)


@pytest.mark.parametrize("name,data,mime", [
    ("report.pdf", samples.PDF, "application/pdf"),
    ("photo.PNG", samples.PNG, "image/png"),
    ("photo.jpeg", samples.JPEG, "image/jpeg"),
    ("letter.docx", samples.DOCX, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ("sheet.xlsx", samples.XLSX, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("people.csv", samples.CSV, "text/csv"),
    ("notes.txt", "Café résumé — ok".encode("utf-8"), "text/plain"),
])
def test_valid_files_are_accepted(name, data, mime):
    result = check(name, data)
    assert result.mime_type == mime and result.size == len(data)


@pytest.mark.parametrize("name,data,expected", [
    ("invoice.pdf", samples.EXE, "Windows executable"),
    ("photo.png", samples.ELF, "Linux executable"),
    ("notes.txt", samples.SCRIPT, "script"),
    ("report.pdf", samples.PNG, "doesn't match"),
    ("letter.docx", samples.ZIP_NOT_DOCX, "not a valid .docx"),
    ("letter.docx", b"PK\x03\x04garbage", "not a valid .docx"),
    ("letter.docx", samples.DOCM, "macros"),
    ("data.csv", b"a,b\x00,c", "binary data"),
    ("data.csv", "naïve".encode("latin-1"), "UTF-8"),
    ("tool.exe", samples.EXE, "aren't allowed"),
    ("archive.zip", samples.DOCX, "aren't allowed"),
    ("README", b"hello", "no extension"),
])
def test_rejections(name, data, expected):
    with pytest.raises(UploadRejected) as exc:
        check(name, data)
    assert expected in exc.value.message and exc.value.kind == "type"


def test_size_limit_and_empty_file():
    with pytest.raises(UploadRejected) as exc:
        check("big.pdf", samples.PDF + b"0" * 2000, max_bytes=1000)
    assert exc.value.kind == "size"
    with pytest.raises(UploadRejected, match="empty"):
        check("empty.pdf", b"")


@pytest.mark.parametrize("raw,expected", [
    ("../../etc/passwd.txt", "passwd.txt"),
    ("C:\\Windows\\System32\\evil.pdf", "evil.pdf"),
    ("report\x00.pdf", "report.pdf"),
    ("rep\u202eort.pdf", "report.pdf"),       # right-to-left override trick
    (".htaccess", "htaccess"),
    ("   ", "file"),
    ("..", "file"),
])
def test_filename_sanitising(raw, expected):
    assert sanitize_filename(raw) == expected


def test_long_names_keep_their_extension():
    name = sanitize_filename("a" * 400 + ".pdf")
    assert len(name) <= 200 and name.endswith(".pdf")
