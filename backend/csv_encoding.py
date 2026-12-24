"""Strict CSV decoding and structural validation for uploaded datasets."""

from __future__ import annotations

import csv
import io
from pathlib import Path


class CSVEncodingError(ValueError):
    """Raised when a CSV cannot be decoded and structurally validated."""


def _encoding_candidates(data: bytes) -> list[str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return ["utf-8-sig"]
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return ["utf-16"]

    # BOM-less UTF-16 is common in exports. ASCII CSV text has NUL bytes on
    # alternating positions, which lets us choose an endian variant safely.
    sample = data[:4096]
    odd_nuls = sum(byte == 0 for byte in sample[1::2])
    even_nuls = sum(byte == 0 for byte in sample[::2])
    if odd_nuls > 2 and odd_nuls > len(sample[1::2]) // 4:
        return ["utf-16-le", "utf-8", "cp1252"]
    if even_nuls > 2 and even_nuls > len(sample[::2]) // 4:
        return ["utf-16-be", "utf-8", "cp1252"]
    return ["utf-8", "cp1252", "utf-16-le", "utf-16-be"]


def _validate_structure(text: str, filename: str) -> None:
    if text.count('"') % 2:
        raise CSVEncodingError(f"{filename}: malformed CSV structure: unterminated quoted field")
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        raise CSVEncodingError(f"{filename}: malformed CSV structure: {exc}") from exc

    if not rows or not rows[0]:
        raise CSVEncodingError(f"{filename}: CSV has no header row")
    if len(rows) < 2:
        raise CSVEncodingError(f"{filename}: CSV has a header but no data rows")
    header = rows[0]
    if any(not column.strip() for column in header):
        raise CSVEncodingError(f"{filename}: CSV contains an empty column name")
    normalized = [column.strip() for column in header]
    if len(normalized) != len(set(normalized)):
        raise CSVEncodingError(f"{filename}: CSV contains duplicate column names")
    expected = len(header)
    for row_number, row in enumerate(rows[1:], start=2):
        if len(row) != expected:
            raise CSVEncodingError(
                f"{filename}: row {row_number} has {len(row)} fields; expected {expected}"
            )


def decode_csv_bytes(data: bytes, filename: str) -> tuple[str, str]:
    """Decode supported CSV encodings without replacement or ignored bytes."""
    if not data:
        raise CSVEncodingError(f"{filename}: file is empty")
    if data.startswith(b"PK\x03\x04"):
        raise CSVEncodingError(
            f"{filename}: file has a ZIP/archive signature; upload the CSV text file, "
            "not an Excel workbook or other archive renamed as .csv"
        )

    failures: list[str] = []
    for encoding in _encoding_candidates(data):
        try:
            text = data.decode(encoding, errors="strict")
        except UnicodeDecodeError as exc:
            failures.append(f"{encoding}: {exc.reason} at byte {exc.start}")
            continue
        try:
            _validate_structure(text, filename)
        except CSVEncodingError as exc:
            failures.append(f"{encoding}: {exc}")
            continue
        return text, encoding

    detail = "; ".join(failures) or "no supported encoding matched"
    raise CSVEncodingError(
        f"{filename}: unable to decode and validate CSV as UTF-8, UTF-8 with BOM, "
        f"Windows-1252 or UTF-16 ({detail})"
    )


def read_csv_text(path: Path) -> tuple[str, str]:
    """Read a CSV file and return strictly decoded text plus its encoding."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CSVEncodingError(f"{path.name}: could not read file: {exc}") from exc
    return decode_csv_bytes(data, path.name)
