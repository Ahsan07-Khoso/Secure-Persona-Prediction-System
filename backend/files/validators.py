"""
Upload validation. Pure Python (no Django), so it is unit-tested directly.

A file is accepted only if ALL of these hold:
  1. it has a name and isn't empty,
  2. it is within the size limit,
  3. its extension is on the allow-list,
  4. its first bytes are NOT a known executable/script signature,
  5. its content matches its extension (magic bytes): a ".pdf" must start with %PDF-,
     a ".docx"/".xlsx" must be a ZIP containing the Office part for that format,
  6. ".txt"/".csv" files are real text (valid UTF-8, no NUL bytes),
and the display name is sanitised so it can never be used as a path.
"""
from __future__ import annotations

import unicodedata
import zipfile
from dataclasses import dataclass
from typing import BinaryIO

EXECUTABLE_SIGNATURES = {
    b"MZ": "a Windows executable",
    b"\x7fELF": "a Linux executable",
    b"\xcf\xfa\xed\xfe": "a macOS executable",
    b"\xca\xfe\xba\xbe": "a Java class or macOS executable",
    b"#!": "a script",
}

MAGIC = {
    ".pdf": [b"%PDF-"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".docx": [b"PK\x03\x04"],
    ".xlsx": [b"PK\x03\x04"],
}
OFFICE_PART = {".docx": "word/document.xml", ".xlsx": "xl/workbook.xml"}
TEXT_EXTENSIONS = {".txt", ".csv"}
MIME_TYPES = {
    ".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain", ".csv": "text/csv",
}


class UploadRejected(Exception):
    """`kind` is 'type' (415) or 'size' (413); `message` is safe to show to the user."""

    def __init__(self, message: str, kind: str = "type"):
        super().__init__(message)
        self.message = message
        self.kind = kind


@dataclass(frozen=True)
class ValidatedUpload:
    display_name: str
    extension: str
    mime_type: str
    size: int


def sanitize_filename(name: str, max_length: int = 200) -> str:
    """
    Keep only the final path component, drop control/format characters and leading dots.
    The result is for display and Content-Disposition only; it is never used as a storage path.
    """
    name = unicodedata.normalize("NFKC", name or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C")
    name = name.strip().lstrip(".").strip()
    if not name:
        return "file"
    if len(name) > max_length:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: max_length - len(ext) - 1] + "." + ext) if dot and len(ext) <= 10 else name[:max_length]
    return name


def extension_of(name: str) -> str:
    dot = name.rfind(".")
    return name[dot:].lower() if dot > 0 else ""


def _head(stream: BinaryIO, n: int = 8192) -> bytes:
    stream.seek(0)
    data = stream.read(n)
    stream.seek(0)
    return data


def validate_upload(name: str, size: int, stream: BinaryIO, *, allowed_extensions: list[str], max_bytes: int) -> ValidatedUpload:
    display = sanitize_filename(name)
    ext = extension_of(display)
    if size <= 0:
        raise UploadRejected("The file is empty.")
    if size > max_bytes:
        raise UploadRejected(f"The file is {size / 1048576:.1f} MB; the limit is {max_bytes / 1048576:.0f} MB.", kind="size")
    if ext not in allowed_extensions:
        raise UploadRejected(f"“{ext or 'no extension'}” files aren't allowed. Allowed: {', '.join(allowed_extensions)}.")

    head = _head(stream)
    for signature, what in EXECUTABLE_SIGNATURES.items():
        if head.startswith(signature):
            raise UploadRejected(f"The content is {what}, not a {ext} file.")

    if ext in MAGIC and not any(head.startswith(sig) for sig in MAGIC[ext]):
        raise UploadRejected(f"The content doesn't match the {ext} extension.")

    if ext in OFFICE_PART:
        try:
            stream.seek(0)
            with zipfile.ZipFile(stream) as archive:  # only the directory is read; nothing is extracted
                names = set(archive.namelist())
        except zipfile.BadZipFile:
            raise UploadRejected(f"The file is not a valid {ext} document.") from None
        finally:
            stream.seek(0)
        if OFFICE_PART[ext] not in names:
            raise UploadRejected(f"The file is not a valid {ext} document.")
        if any(n.lower().endswith((".exe", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".js")) for n in names):
            raise UploadRejected("The document contains embedded executable content.")
        if "word/vbaProject.bin" in names or "xl/vbaProject.bin" in names:
            raise UploadRejected("Documents with macros aren't allowed.")

    if ext in TEXT_EXTENSIONS:
        stream.seek(0)
        data = stream.read()
        stream.seek(0)
        if b"\x00" in data:
            raise UploadRejected("The file contains binary data, not text.")
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise UploadRejected("Text files must be UTF-8 encoded.") from None

    return ValidatedUpload(display_name=display, extension=ext, mime_type=MIME_TYPES.get(ext, "application/octet-stream"), size=size)
