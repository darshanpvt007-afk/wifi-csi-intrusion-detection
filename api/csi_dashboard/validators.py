"""
validators.py

Upload validation for the /api/upload-csv endpoint: file presence,
extension, size limit, and CSV parseability. Kept separate from routes.py
so validation rules can be unit tested without spinning up Flask.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd
from werkzeug.datastructures import FileStorage

__all__ = ["FileValidationError", "MAX_UPLOAD_BYTES", "ALLOWED_EXTENSIONS", "validate_and_read_csv"]

#: Default max upload size (10 MB). Overridable per-call, e.g. from app config.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

ALLOWED_EXTENSIONS = {"csv"}


class FileValidationError(ValueError):
    """Raised when an uploaded file fails validation."""


def _has_allowed_extension(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def validate_and_read_csv(
    file_storage: Optional[FileStorage],
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> pd.DataFrame:
    """Validate an uploaded file and parse it into a DataFrame.

    Checks performed, in order:
        1. A file was actually provided.
        2. The filename has a ``.csv`` extension.
        3. The file size does not exceed ``max_bytes``.
        4. The file is non-empty and parses as valid CSV.
        5. The parsed DataFrame has at least one data row.

    Args:
        file_storage: The Werkzeug ``FileStorage`` from ``request.files``,
            or ``None`` if no file field was present.
        max_bytes: Maximum allowed file size in bytes. This is a secondary
            guard — Flask's ``MAX_CONTENT_LENGTH`` should already reject
            oversized requests before this function is reached in normal
            operation.

    Returns:
        The parsed CSV as a pandas DataFrame.

    Raises:
        FileValidationError: If any validation check fails.
    """
    if file_storage is None or not file_storage.filename:
        raise FileValidationError("No file was uploaded. Include a 'file' form field.")

    if not _has_allowed_extension(file_storage.filename):
        raise FileValidationError("Only .csv files are accepted.")

    stream = file_storage.stream
    stream.seek(0, 2)  # seek to end of stream
    size_bytes = stream.tell()
    stream.seek(0)

    if size_bytes == 0:
        raise FileValidationError("Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise FileValidationError(
            f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit."
        )

    try:
        df = pd.read_csv(file_storage.stream)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError, ValueError) as exc:
        raise FileValidationError(f"File could not be parsed as CSV: {exc}") from exc

    if df.empty:
        raise FileValidationError("CSV file contains no data rows.")

    return df
