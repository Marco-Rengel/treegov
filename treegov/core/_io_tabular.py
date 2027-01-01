"""Unified Group 1 tabular file reader and chunked streamer (DEC-85).

Pure core module (zero Qt imports, zero production asserts) supporting strictly
the 7 Group 1 input formats with zero new external dependencies (``pandas``,
``pyarrow``, and ``openpyxl`` are core dependencies in ``pyproject.toml``):

- Delimited text: ``.csv``, ``.csv.gz``, ``.tsv``, ``.txt``
- Excel (OOXML): ``.xlsx``
- Columnar binary: ``.parquet``, ``.feather``

Legacy or proprietary binary formats (``.xls``, ``.sav``, ``.dta``,
``.sas7bdat``) and non-tabular files are rejected explicitly with a clear
English ``ValueError``.
"""

from __future__ import annotations

import codecs
import csv
import gzip
import io
import zipfile
from collections.abc import Iterator, Mapping
from pathlib import Path

import numpy as np
import pandas as pd

__all__ = [
    "MAX_DECOMPRESSED_BYTES",
    "SUPPORTED_TABULAR_SUFFIXES",
    "SUPPORTED_BATCH_OUTPUT_SUFFIXES",
    "detect_tabular_format",
    "read_tabular_file",
    "iter_tabular_chunks",
]

MAX_DECOMPRESSED_BYTES: int = 2 * 1024 * 1024 * 1024

SUPPORTED_TABULAR_SUFFIXES: tuple[str, ...] = (
    ".csv",
    ".csv.gz",
    ".tsv",
    ".txt",
    ".xlsx",
    ".parquet",
    ".feather",
)

SUPPORTED_BATCH_OUTPUT_SUFFIXES: tuple[str, ...] = (".csv", ".parquet")

_DELIMITED_FORMATS: frozenset[str] = frozenset({".csv", ".csv.gz", ".tsv", ".txt"})
_CANDIDATE_DELIMITERS: tuple[str, ...] = (",", ";", "\t", "|")
_SNIFF_BYTES: int = 65_536
_SNIFF_MAX_LINES: int = 20


class _BoundedBinaryReader:
    """File-like binary wrapper enforcing a cumulative decompressed byte cap."""

    def __init__(self, stream: object, max_bytes: int, file_path: Path) -> None:
        self._stream = stream
        self._max_bytes = max_bytes
        self._file_path = file_path
        self._bytes_read = 0

    def _track(self, chunk: bytes) -> bytes:
        self._bytes_read += len(chunk)
        if self._bytes_read > self._max_bytes:
            raise ValueError(
                f"[io] .csv.gz decompressed stream exceeds maximum allowed limit "
                f"(>{self._max_bytes} bytes): {self._file_path}"
            )
        return chunk

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            remaining = self._max_bytes - self._bytes_read + 1
            return self._track(self._stream.read(remaining))  # type: ignore[attr-defined]
        return self._track(self._stream.read(size))  # type: ignore[attr-defined]

    def readline(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            remaining = self._max_bytes - self._bytes_read + 1
            return self._track(self._stream.readline(remaining))  # type: ignore[attr-defined]
        return self._track(self._stream.readline(size))  # type: ignore[attr-defined]

    def read1(self, size: int = -1) -> bytes:
        return self.read(size)

    def readable(self) -> bool:
        return True

    def writable(self) -> bool:
        return False

    def seekable(self) -> bool:
        return False

    def flush(self) -> None:
        return None

    @property
    def closed(self) -> bool:
        return bool(getattr(self._stream, "closed", False))

    def close(self) -> None:
        self._stream.close()  # type: ignore[attr-defined]


def _check_xlsx_decompressed_size(file_path: Path) -> None:
    """Reject .xlsx archives whose declared uncompressed size exceeds MAX_DECOMPRESSED_BYTES."""
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
    except zipfile.BadZipFile:
        return
    if total_uncompressed > MAX_DECOMPRESSED_BYTES:
        raise ValueError(
            f"[io] .xlsx archive decompressed size exceeds maximum allowed limit "
            f"({total_uncompressed} > {MAX_DECOMPRESSED_BYTES} bytes): {file_path}"
        )


def _check_gzip_compressed_size(file_path: Path) -> None:
    """Reject .csv.gz files whose compressed size already exceeds MAX_DECOMPRESSED_BYTES."""
    compressed_size = file_path.stat().st_size
    if compressed_size > MAX_DECOMPRESSED_BYTES:
        raise ValueError(
            f"[io] .csv.gz file size exceeds maximum allowed limit "
            f"({compressed_size} > {MAX_DECOMPRESSED_BYTES} bytes): {file_path}"
        )


def detect_tabular_format(path: str | Path) -> str:
    """Resolve and validate the canonical lowercase Group 1 tabular format.

    Compound ``.csv.gz`` is resolved before single suffixes so gzipped CSV
    files are detected accurately regardless of case.
    """
    file_path = Path(path)
    name_lower = file_path.name.lower()
    if name_lower.endswith(".csv.gz"):
        return ".csv.gz"
    suffix = file_path.suffix.lower()
    if suffix in SUPPORTED_TABULAR_SUFFIXES and suffix != ".csv.gz":
        return suffix
    supported_list = ", ".join(SUPPORTED_TABULAR_SUFFIXES)
    raise ValueError(
        f"[io] unsupported tabular file format for {file_path.name!r} "
        f"(supported formats: {supported_list})"
    )


def _read_sample_bytes(file_path: Path, fmt: str) -> bytes:
    """Read a bounded leading byte sample for encoding and delimiter sniffing."""
    if fmt == ".csv.gz":
        with gzip.open(file_path, "rb") as fh:
            return fh.read(_SNIFF_BYTES)
    with open(file_path, "rb") as fh:
        return fh.read(_SNIFF_BYTES)


def _sniff_delimiter(sample_text: str, *, truncated: bool) -> str:
    """Infer a delimited text separator over (',', ';', '\\t', '|') safely.

    Defaults to ',' whenever the sample is empty, single-column, or ambiguous
    so standard CSV files behave identically to ``pd.read_csv``.
    """
    raw_lines = sample_text.splitlines()
    if truncated and len(raw_lines) > 1 and not sample_text.endswith(("\n", "\r")):
        raw_lines = raw_lines[:-1]
    lines = [ln for ln in raw_lines if ln.strip()][:_SNIFF_MAX_LINES]
    if not lines:
        return ","

    consistent: list[tuple[str, int]] = []
    header_widths: dict[str, int] = {}
    for delim in _CANDIDATE_DELIMITERS:
        try:
            parsed = [row for row in csv.reader(lines, delimiter=delim) if row]
        except csv.Error:
            continue
        if not parsed:
            continue
        widths = [len(row) for row in parsed]
        header_widths[delim] = widths[0]
        min_w = min(widths)
        max_w = max(widths)
        if min_w >= 2 and min_w == max_w:
            consistent.append((delim, min_w))

    sniffer_delim: str | None = None
    try:
        dialect = csv.Sniffer().sniff(
            "\n".join(lines), delimiters="".join(_CANDIDATE_DELIMITERS)
        )
        if dialect.delimiter in _CANDIDATE_DELIMITERS:
            sniffer_delim = dialect.delimiter
    except csv.Error:
        sniffer_delim = None

    consistent_delims = {d for d, _w in consistent}
    if sniffer_delim is not None and sniffer_delim in consistent_delims:
        return sniffer_delim

    if consistent:
        # Prefer the consistent candidate yielding the most columns; break ties
        # by canonical priority order (',', ';', '\t', '|').
        best_delim, _ = max(
            consistent,
            key=lambda item: (item[1], -_CANDIDATE_DELIMITERS.index(item[0])),
        )
        return best_delim

    if sniffer_delim is not None and header_widths.get(sniffer_delim, 0) >= 2:
        return sniffer_delim

    return ","


def _resolve_delimited_options(file_path: Path, fmt: str) -> tuple[str, str]:
    """Return ``(sep, encoding)`` for a delimited tabular file."""
    raw_bytes = _read_sample_bytes(file_path, fmt)
    try:
        sample_text = raw_bytes.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError:
        sample_text = raw_bytes.decode("latin-1")
        encoding = "latin-1"

    if fmt == ".tsv":
        return "\t", encoding

    truncated = len(raw_bytes) >= _SNIFF_BYTES
    sep = _sniff_delimiter(sample_text, truncated=truncated)
    return sep, encoding


def _is_string_dtype_spec(target_dtype: object) -> bool:
    """Return True when ``target_dtype`` requests string coercion."""
    if target_dtype is str:
        return True
    if isinstance(target_dtype, str) and target_dtype.strip().lower() in (
        "str",
        "string",
        "string[python]",
        "string[pyarrow]",
    ):
        return True
    return False


def _apply_dtype_map(
    df: pd.DataFrame, dtype: Mapping[str, object] | None
) -> pd.DataFrame:
    """Apply requested column dtypes safely without turning NaNs into 'nan'."""
    if not dtype:
        return df
    out = df.copy()
    for col, target_dtype in dtype.items():
        if col not in out.columns:
            continue
        if _is_string_dtype_spec(target_dtype):
            series = out[col]
            mask = series.notna()
            coerced = pd.Series(np.nan, index=out.index, dtype=object)
            if mask.any():
                coerced.loc[mask] = series.loc[mask].map(str)
            out[col] = coerced
        else:
            out[col] = out[col].astype(target_dtype)
    return out


def read_tabular_file(
    path: str | Path,
    *,
    dtype: Mapping[str, object] | None = None,
) -> pd.DataFrame:
    """Read any supported Group 1 tabular file into a pandas DataFrame.

    Preserves ``low_memory=False`` for delimited text, falls back from
    ``utf-8-sig`` to ``latin-1`` strictly on ``UnicodeDecodeError``, and
    applies NaN-safe string coercion when ``dtype`` is supplied.
    """
    file_path = Path(path)
    fmt = detect_tabular_format(file_path)
    if not file_path.is_file():
        raise FileNotFoundError(f"[io] tabular file not found: {file_path}")

    dtype_dict = dict(dtype) if dtype else None

    if fmt in _DELIMITED_FORMATS:
        sep, encoding = _resolve_delimited_options(file_path, fmt)
        if fmt == ".csv.gz":
            _check_gzip_compressed_size(file_path)
            try:
                with gzip.open(file_path, "rb") as gz_fh:
                    bounded = _BoundedBinaryReader(
                        gz_fh, MAX_DECOMPRESSED_BYTES, file_path
                    )
                    return pd.read_csv(
                        bounded,
                        sep=sep,
                        encoding=encoding,
                        compression=None,
                        dtype=dtype_dict,
                        low_memory=False,
                    )
            except UnicodeDecodeError:
                if encoding == "latin-1":
                    raise
                with gzip.open(file_path, "rb") as gz_fh:
                    bounded = _BoundedBinaryReader(
                        gz_fh, MAX_DECOMPRESSED_BYTES, file_path
                    )
                    return pd.read_csv(
                        bounded,
                        sep=sep,
                        encoding="latin-1",
                        compression=None,
                        dtype=dtype_dict,
                        low_memory=False,
                    )

        try:
            return pd.read_csv(
                file_path,
                sep=sep,
                encoding=encoding,
                compression="infer",
                dtype=dtype_dict,
                low_memory=False,
            )
        except UnicodeDecodeError:
            if encoding == "latin-1":
                raise
            return pd.read_csv(
                file_path,
                sep=sep,
                encoding="latin-1",
                compression="infer",
                dtype=dtype_dict,
                low_memory=False,
            )

    if fmt == ".xlsx":
        _check_xlsx_decompressed_size(file_path)
        df = pd.read_excel(file_path, engine="openpyxl")
        return _apply_dtype_map(df, dtype_dict)

    if fmt == ".parquet":
        df = pd.read_parquet(file_path, engine="pyarrow")
        return _apply_dtype_map(df, dtype_dict)

    if fmt == ".feather":
        df = pd.read_feather(file_path)
        return _apply_dtype_map(df, dtype_dict)

    raise ValueError(f"[io] unsupported tabular format: {fmt!r}")


def _is_valid_utf8_stream(file_path: Path, *, is_gzip: bool) -> bool:
    """Return True if the entire file decodes cleanly as UTF-8 in streaming chunks (T6-03)."""
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        if is_gzip:
            with gzip.open(file_path, "rb") as gz_fh:
                bounded = _BoundedBinaryReader(
                    gz_fh, MAX_DECOMPRESSED_BYTES, file_path
                )
                while True:
                    block = bounded.read(65536)
                    if not block:
                        break
                    decoder.decode(block, final=False)
                decoder.decode(b"", final=True)
        else:
            with open(file_path, "rb") as fh:
                while True:
                    block = fh.read(65536)
                    if not block:
                        break
                    decoder.decode(block, final=False)
                decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return False
    return True


def iter_tabular_chunks(
    path: str | Path,
    *,
    chunksize: int = 50_000,
    dtype: Mapping[str, object] | None = None,
) -> Iterator[pd.DataFrame]:
    """Stream any supported Group 1 tabular file in deterministic chunks.

    - Delimited text (``.csv``, ``.csv.gz``, ``.tsv``, ``.txt``): streams via
      ``pd.read_csv(..., chunksize=chunksize, low_memory=False)``.
    - Parquet (``.parquet``): streams via
      ``pyarrow.parquet.ParquetFile(...).iter_batches(batch_size=chunksize)``.
    - Excel (``.xlsx``) & Feather (``.feather``): reads via
      ``read_tabular_file(...)`` and yields contiguous slices of ``chunksize``.

    Guarantees deterministic file-handle cleanup in ``try/finally`` blocks so
    Windows file locks are never leaked.
    """
    if isinstance(chunksize, bool) or not isinstance(chunksize, int) or chunksize <= 0:
        raise ValueError(
            f"[io] chunksize must be a positive integer (received: {chunksize!r})"
        )

    file_path = Path(path)
    fmt = detect_tabular_format(file_path)
    if not file_path.is_file():
        raise FileNotFoundError(f"[io] tabular file not found: {file_path}")

    dtype_dict = dict(dtype) if dtype else None

    if fmt in _DELIMITED_FORMATS:
        sep, encoding = _resolve_delimited_options(file_path, fmt)
        if fmt == ".csv.gz":
            _check_gzip_compressed_size(file_path)
            if encoding != "latin-1" and not _is_valid_utf8_stream(
                file_path, is_gzip=True
            ):
                encoding = "latin-1"
            yielded_any = False
            with gzip.open(file_path, "rb") as gz_fh:
                bounded = _BoundedBinaryReader(
                    gz_fh, MAX_DECOMPRESSED_BYTES, file_path
                )
                text_stream = io.TextIOWrapper(
                    bounded, encoding=encoding, newline=""
                )
                reader = None
                try:
                    reader = pd.read_csv(
                        text_stream,
                        sep=sep,
                        compression=None,
                        chunksize=chunksize,
                        dtype=dtype_dict,
                        low_memory=False,
                    )
                    for chunk in reader:
                        yielded_any = True
                        yield chunk
                    return
                except UnicodeDecodeError:
                    if yielded_any or encoding == "latin-1":
                        raise
                finally:
                    if reader is not None:
                        reader.close()

            with gzip.open(file_path, "rb") as gz_fh:
                bounded = _BoundedBinaryReader(
                    gz_fh, MAX_DECOMPRESSED_BYTES, file_path
                )
                text_stream_fb = io.TextIOWrapper(
                    bounded, encoding="latin-1", newline=""
                )
                fallback_reader = pd.read_csv(
                    text_stream_fb,
                    sep=sep,
                    compression=None,
                    chunksize=chunksize,
                    dtype=dtype_dict,
                    low_memory=False,
                )
                try:
                    for chunk in fallback_reader:
                        yield chunk
                finally:
                    fallback_reader.close()
            return

        if encoding != "latin-1" and not _is_valid_utf8_stream(
            file_path, is_gzip=False
        ):
            encoding = "latin-1"
        yielded_any = False
        reader = None
        try:
            reader = pd.read_csv(
                file_path,
                sep=sep,
                encoding=encoding,
                compression="infer",
                chunksize=chunksize,
                dtype=dtype_dict,
                low_memory=False,
            )
            for chunk in reader:
                yielded_any = True
                yield chunk
            return
        except UnicodeDecodeError:
            if yielded_any or encoding == "latin-1":
                raise
        finally:
            if reader is not None:
                reader.close()

        fallback_reader = pd.read_csv(
            file_path,
            sep=sep,
            encoding="latin-1",
            compression="infer",
            chunksize=chunksize,
            dtype=dtype_dict,
            low_memory=False,
        )
        try:
            for chunk in fallback_reader:
                yield chunk
        finally:
            fallback_reader.close()
        return

    if fmt == ".parquet":
        import pyarrow.parquet as pq

        with open(file_path, "rb") as fh:
            parquet_file = pq.ParquetFile(fh)
            for batch in parquet_file.iter_batches(batch_size=chunksize):
                chunk_df = batch.to_pandas()
                yield _apply_dtype_map(chunk_df, dtype_dict)
        return

    # .xlsx and .feather: read full DataFrame and yield contiguous slices.
    full_df = read_tabular_file(file_path, dtype=dtype_dict)
    n_rows = len(full_df)
    if n_rows == 0:
        yield full_df.iloc[0:0].copy()
        return
    for start in range(0, n_rows, chunksize):
        yield full_df.iloc[start : start + chunksize].copy()
