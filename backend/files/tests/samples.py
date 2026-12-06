"""Byte-level sample files for upload tests."""
import io
import zipfile

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
EXE = b"MZ\x90\x00" + b"\x00" * 60
ELF = b"\x7fELF\x02\x01\x01" + b"\x00" * 32
SCRIPT = b"#!/bin/sh\nrm -rf /\n"
CSV = "name,city\nAli,Hyderabad\nSara,Jamshoro\n".encode("utf-8")


def office(part: str, extra: dict | None = None) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr(part, "<xml/>")
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buffer.getvalue()


DOCX = office("word/document.xml")
XLSX = office("xl/workbook.xml")
DOCM = office("word/document.xml", {"word/vbaProject.bin": "macro"})
ZIP_NOT_DOCX = office("readme.txt")
