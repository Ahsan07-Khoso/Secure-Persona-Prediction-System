"""CSV helpers that are safe to open in Excel/LibreOffice."""
import csv
import io

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value) -> str:
    """
    Neutralise spreadsheet formula injection (CWE-1236): a cell starting with = + - @ is prefixed
    with an apostrophe so Excel shows it as text instead of executing it. Negative numbers are
    kept as numbers.
    """
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        try:
            float(text)
            return text  # a plain negative number, not a formula
        except ValueError:
            return "'" + text
    return text


def rows_to_csv(header: list[str], rows) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(v) for v in row])
    return buffer.getvalue()
