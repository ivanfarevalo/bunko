"""The text of PDF, Word and Excel files, for content search, cached on disk by file, size and modification time.

Word and Excel are read with Bunko's own readers (office/). PDF needs `pdftotext` (from poppler), an optional tool
like ffmpeg: without it, PDFs aren't searched. Content search hands ripgrep the cached text in place of the file.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import subprocess

from .storage import cache_dir

EXTRACTED = frozenset({"pdf", "docx", "xlsx"})
MAX_TEXT = 20 * 1024 * 1024  # characters kept per file
PDF_SECONDS = 20

_BLOCK_END = re.compile(r"</(p|h[1-6]|li|tr|div|table|blockquote|pre)>|<br\s*/?>", re.IGNORECASE)
_CELL_END = re.compile(r"</t[dh]>", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")


def text_folder() -> str:
    return os.path.join(cache_dir(), "text")


def can_extract(ext: str) -> bool:
    return ext in EXTRACTED and (ext != "pdf" or shutil.which("pdftotext") is not None)


def cached_text(real: str) -> str | None:
    """The path of a file holding the text of `real`, extracting it the first time; None if it has no text."""
    try:
        info = os.stat(real)
    except OSError:
        return None
    key = hashlib.sha256(f"{real}\0{info.st_mtime_ns}\0{info.st_size}".encode()).hexdigest()[:32]
    folder = text_folder()
    path = os.path.join(folder, key + ".txt")
    if os.path.exists(path):
        return path if os.path.getsize(path) else None
    text = extract(real) or ""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    temp = f"{path}.{os.getpid()}.tmp"
    handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8", errors="replace") as out:
        out.write(text[:MAX_TEXT])
    os.replace(temp, path)
    return path if text else None


def extract(real: str) -> str | None:
    """The text of a PDF, Word or Excel file, or None if it can't be read."""
    ext = os.path.splitext(real)[1][1:].lower()
    try:
        if ext == "pdf":
            return _pdf(real)
        if ext == "docx":
            return _docx(real)
        if ext == "xlsx":
            return _xlsx(real)
    except Exception:  # a damaged file is a file without text
        return None
    return None


def _pdf(real: str) -> str | None:
    tool = shutil.which("pdftotext")
    if not tool:
        return None
    done = subprocess.run(
        [tool, "-q", "-enc", "UTF-8", real, "-"],
        capture_output=True,
        timeout=PDF_SECONDS,
        check=False,
    )
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def _docx(real: str) -> str:
    from .office.word import docx_page

    page = docx_page(real)["html"]
    page = _BLOCK_END.sub("\n", page)
    page = _CELL_END.sub("\t", page)
    return html.unescape(_TAG.sub("", page))


def _xlsx(real: str) -> str:
    from .office.common import open_package
    from .office.excel import _Book

    lines = []
    with open_package(real) as archive:
        book = _Book(archive)
        for index, sheet in enumerate(book.sheets):
            lines.append(f"[{sheet['name']}]")
            for row in book.sheet(index)["rows"]:
                if any(row):
                    lines.append("\t".join(row))
    return "\n".join(lines)
