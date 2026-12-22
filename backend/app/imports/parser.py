import hashlib
import os
import re
import zipfile
from dataclasses import dataclass
from io import BytesIO

import openpyxl
import pandas as pd
from fastapi import HTTPException, status

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"
_DANGEROUS_FORMULA_PREFIXES = ("=", "@", "\t=", "\r=", "+cmd|", "-cmd|", "+CMD|", "-CMD|")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class ParsedImportData:
    original_filename: str
    file_format: str
    file_size_bytes: int
    sha256_checksum: str
    headers: list[str]
    rows: list[dict[str, str]]


def _sanitize_cell_value(value: object, *, reject_formulas: bool = True) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    text = str(value)
    text = _CONTROL_CHARS_RE.sub("", text).strip()
    if not text or text.lower() in {"nan", "none", "nat"}:
        return ""

    if reject_formulas:
        # Block active spreadsheet formulas (e.g., =CMD(), =1+1, @SUM(), +cmd|)
        if text.startswith(_DANGEROUS_FORMULA_PREFIXES):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Uploaded file contains blocked spreadsheet formula syntax. "
                    "Export values only without active formulas."
                ),
            )
        if text[0] in ("+", "-") and not re.fullmatch(r"[+-]?\d+(\.\d+)?", text):
            if "(" in text or "|" in text:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded file contains suspicious formula expression.",
                )
    return text


def sanitize_export_cell(value: object) -> str:
    """Neutralize spreadsheet formula execution when exporting CSV/XLSX files."""
    if value is None:
        return ""
    text = _CONTROL_CHARS_RE.sub("", str(value))
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        if re.fullmatch(r"-\d+(\.\d+)?", text):
            return text
        return f"'{text}"
    return text


def _verify_file_content(filename: str, raw_bytes: bytes) -> str:
    ext = os.path.splitext(filename)[1].lower().lstrip(".")
    if ext not in {"csv", "xlsx", "xls"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file extension. Allowed formats: .xlsx, .xls, .csv",
        )
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if ext == "xlsx":
        if not raw_bytes.startswith(_ZIP_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid XLSX signature: file content does not match .xlsx archive.",
            )
        try:
            with zipfile.ZipFile(BytesIO(raw_bytes)) as zf:
                names = zf.namelist()
                if any("vbaproject" in n.lower() for n in names):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Macro-enabled workbooks (VBA projects) are blocked.",
                    )
                if "xl/workbook.xml" not in names:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Invalid XLSX package structure (missing xl/workbook.xml).",
                    )
        except zipfile.BadZipFile as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Corrupted or malformed XLSX archive.",
            ) from exc

    elif ext == "xls":
        if not raw_bytes.startswith(_OLE2_MAGIC):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid XLS signature: file content does not match legacy Excel binary.",
            )

    elif ext == "csv":
        if b"\x00" in raw_bytes or raw_bytes.startswith(
            (_ZIP_MAGIC, _OLE2_MAGIC, b"%PDF", b"\x7fELF")
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid CSV content: binary signature detected.",
            )
    return ext


def _scan_xlsx_formulas(raw_bytes: bytes) -> None:
    """Reject XLSX cells containing raw Excel formulas before pandas reads them."""
    wb = openpyxl.load_workbook(BytesIO(raw_bytes), read_only=True, data_only=False)
    try:
        ws = wb.active
        if ws is None:
            return
        for row in ws.iter_rows(values_only=True):
            for cell in row:
                if isinstance(cell, str) and cell.strip().startswith(_DANGEROUS_FORMULA_PREFIXES):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            "Workbook contains active Excel formulas. "
                            "Save/paste as plain values before uploading."
                        ),
                    )
    finally:
        wb.close()


def parse_upload_bytes(
    *,
    filename: str,
    raw_bytes: bytes,
    max_file_bytes: int,
    max_rows: int,
    max_cols: int,
) -> ParsedImportData:
    if len(raw_bytes) > max_file_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size ({max_file_bytes // (1024 * 1024)} MB).",
        )

    safe_filename = os.path.basename(filename or "upload.csv")
    fmt = _verify_file_content(safe_filename, raw_bytes)
    checksum = hashlib.sha256(raw_bytes).hexdigest()

    try:
        if fmt == "xlsx":
            _scan_xlsx_formulas(raw_bytes)
            df = pd.read_excel(
                BytesIO(raw_bytes), engine="openpyxl", dtype=str, keep_default_na=False
            )
        elif fmt == "xls":
            df = pd.read_excel(BytesIO(raw_bytes), engine="xlrd", dtype=str, keep_default_na=False)
        else:
            try:
                df = pd.read_csv(
                    BytesIO(raw_bytes),
                    encoding="utf-8-sig",
                    dtype=str,
                    keep_default_na=False,
                )
            except UnicodeDecodeError:
                df = pd.read_csv(
                    BytesIO(raw_bytes),
                    encoding="latin-1",
                    dtype=str,
                    keep_default_na=False,
                )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unable to parse {fmt.upper()} file safely: {exc}",
        ) from exc

    if df.shape[1] == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No columns detected in uploaded file.",
        )
    if df.shape[1] > max_cols:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Column count ({df.shape[1]}) exceeds maximum limit ({max_cols}).",
        )
    if df.shape[0] > max_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Row count ({df.shape[0]}) exceeds maximum limit ({max_rows}).",
        )

    headers: list[str] = []
    seen_headers: set[str] = set()
    for col in df.columns:
        clean_col = _sanitize_cell_value(col, reject_formulas=True)
        if not clean_col:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Blank column header detected.",
            )
        if clean_col in seen_headers:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Duplicate column header detected: '{clean_col}'.",
            )
        seen_headers.add(clean_col)
        headers.append(clean_col)

    df.columns = headers
    rows: list[dict[str, str]] = []
    for raw_record in df.to_dict(orient="records"):
        sanitized_row = {
            str(col): _sanitize_cell_value(val, reject_formulas=True)
            for col, val in raw_record.items()
        }
        if any(sanitized_row.values()):
            rows.append(sanitized_row)

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file contains headers but zero non-empty data rows.",
        )

    return ParsedImportData(
        original_filename=safe_filename,
        file_format=fmt,
        file_size_bytes=len(raw_bytes),
        sha256_checksum=checksum,
        headers=headers,
        rows=rows,
    )
