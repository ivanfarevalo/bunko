"""Search inside files.

A search asks for kinds of file (documents, data, code) or for everything. For kinds, the files come from the name
index, which leaves out the insides of crowded folders and collections (see survey.py), so the search reads what
people look for, completely and quickly; PDF, Word and Excel are read through their cached text (extract.py).
Everything walks the folders live, collections included, until the time budget runs out.

Uses ripgrep when installed (fast, skips binaries), else a pure-Python scan. Either way every hit passes the same
access check as a file request, so a symlink cannot leak a dotfile's contents into results.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time

from .extract import EXTRACTED, cached_text, can_extract
from .media import IMAGE_EXTS, VIDEO_EXTS
from .paths import Blocked
from .survey import SKIP_DIRS

LIMIT = 300  # matching lines per search
PER_FILE = 5  # matching lines per file
MAX_FILE_RG = 64 * 1024 * 1024  # as far as the viewer's jump-to-line reaches
MAX_FILE_PY = 5 * 1024 * 1024  # the Python fallback is slower, so it skips sooner
BUDGET = 12.0  # seconds before a search stops and returns what it has
CHUNK = 400  # files per ripgrep run, when searching files from the index

# Extensions by kind, lowercase, without the dot.
KINDS = {
    "documents": frozenset(
        [
            "md",
            "markdown",
            "html",
            "htm",
            "txt",
            "text",
            "rst",
            "org",
            "adoc",
            "tex",
            "pdf",
            "docx",
            "xlsx",
        ]
    ),
    "data": frozenset(
        [
            "csv",
            "tsv",
            "json",
            "jsonl",
            "ndjson",
            "yaml",
            "yml",
            "toml",
            "xml",
            "log",
            "ini",
            "cfg",
            "conf",
            "env",
        ]
    ),
    "code": frozenset(
        [
            "py",
            "pyi",
            "ipynb",
            "js",
            "mjs",
            "cjs",
            "ts",
            "tsx",
            "jsx",
            "sh",
            "bash",
            "zsh",
            "fish",
            "c",
            "h",
            "cc",
            "cpp",
            "hpp",
            "cxx",
            "go",
            "rs",
            "java",
            "kt",
            "kts",
            "scala",
            "rb",
            "php",
            "cs",
            "swift",
            "m",
            "mm",
            "r",
            "jl",
            "lua",
            "pl",
            "sql",
            "css",
            "scss",
            "sass",
            "less",
            "vue",
            "svelte",
            "dart",
            "ex",
            "exs",
            "erl",
            "hs",
            "ml",
            "cmake",
            "mk",
            "proto",
        ]
    ),
}
SNIPPET = 220  # characters of context per line
# Skipped by the Python fallback without opening them. ripgrep detects binary files itself.
SKIP_EXTS = IMAGE_EXTS | VIDEO_EXTS | {
    ".ico", ".mp3", ".wav", ".flac", ".ogg",
    ".zip", ".gz", ".tgz", ".xz", ".bz2", ".7z", ".tar",
    ".pdf", ".docx", ".xlsx", ".pptx",
    ".pt", ".pth", ".onnx", ".bin", ".npy", ".npz", ".pkl", ".parquet", ".h5",
    ".so", ".o", ".a", ".whl", ".pyc",
}  # fmt: skip


def _matches(text: str, needle: str):
    """(line number, line, spans) for the first PER_FILE lines containing needle."""
    found = 0
    for number, line in enumerate(text.split("\n"), 1):
        lower = line.lower()
        at = lower.find(needle)
        if at < 0:
            continue
        spans = []
        while at >= 0 and len(spans) < 10:
            spans.append((at, at + len(needle)))
            at = lower.find(needle, at + len(needle))
        yield number, line, spans
        found += 1
        if found >= PER_FILE:
            return


def snippet(line: str, start: int, end: int):
    """Trim a long line to a window around the first match."""
    line = line.rstrip("\r\n")
    if len(line) <= SNIPPET:
        return line, 0
    left = max(0, min(start - SNIPPET // 3, len(line) - SNIPPET))
    return line[left : left + SNIPPET], left


class ContentSearch:
    """Case-insensitive search for a fixed string in every readable text file."""

    def __init__(self, root, index, skip_dirs=SKIP_DIRS):
        self.root = root
        self.index = index
        self.skip_dirs = skip_dirs
        self.rg = shutil.which("rg")
        # Searches read a lot of disk; two at a time is plenty.
        self.slots = threading.BoundedSemaphore(2)

    @property
    def engine(self) -> str:
        return "ripgrep" if self.rg else "python"

    def search(self, query: str, within: str = "", kinds=None) -> dict:
        """within: only in that workspace. kinds: some of KINDS' names; None or empty for everything."""
        query = query.strip()
        chosen = sorted(kind for kind in kinds or () if kind in KINDS)
        exts = frozenset().union(*(KINDS[kind] for kind in chosen)) if chosen else None
        if len(query) < 2:
            return {"results": [], "engine": self.engine, "truncated": False, "partial": False}
        started = time.monotonic()
        deadline = started + BUDGET
        with self.slots:
            if exts is not None and self.index.enabled:
                hits, partial = self._indexed(query, within, exts, deadline)
            elif self.rg:
                hits, partial = self._ripgrep(query, within, exts, deadline)
            else:
                hits, partial = self._python(query, self.index.files(within, exts), deadline)
        return {
            "results": hits,
            "engine": self.engine,
            "kinds": chosen,
            "truncated": len(hits) >= LIMIT,
            "partial": partial,
            "seconds": round(time.monotonic() - started, 2),
        }

    def _indexed(self, query: str, within: str, exts, deadline: float):
        """Search the index's files of those extensions, PDF, Word and Excel through their text."""
        files = self.index.files(within, exts)
        if not self.rg:
            return self._python(query, files, deadline)
        hits, partial = [], False
        chunk = {}  # the path ripgrep reads -> the path in Bunko
        for rel in files:
            if time.monotonic() > deadline:
                partial = True
                break
            try:
                real = self.root.resolve(rel)
            except Blocked:
                continue
            ext = os.path.splitext(rel)[1][1:].lower()
            if ext in EXTRACTED:
                if not can_extract(ext):
                    continue
                real = cached_text(real)
                if real is None:
                    continue
            chunk[real] = rel
            if len(chunk) >= CHUNK:
                partial = self._run(
                    [*self._command(), "--", query, *chunk], chunk.get, hits, deadline
                )
                chunk = {}
                if partial or len(hits) >= LIMIT:
                    return hits, partial
        if chunk and not partial:
            partial = self._run([*self._command(), "--", query, *chunk], chunk.get, hits, deadline)
        return hits, partial

    def _allowed(self, rel: str) -> bool:
        try:
            self.root.resolve(rel)
        except Blocked:
            return False
        return True

    def _hit(self, rel, number, line, spans):
        if not spans:
            return None
        text, shift = snippet(line, spans[0][0], spans[0][1])
        marks = [
            [max(s - shift, 0), min(e - shift, len(text))]
            for s, e in spans
            if e - shift > 0 and s - shift < len(text)
        ]
        hit = {"path": rel, "line": number, "text": text, "marks": marks}
        if os.path.splitext(rel)[1][1:].lower() in EXTRACTED:
            hit["extracted"] = True  # the line is in the file's text, not the file
        return hit

    def _command(self) -> list:
        return [
            self.rg,
            "--json",
            "--fixed-strings",
            "--ignore-case",
            "--follow",
            "--no-ignore",
            "--no-config",
            "--max-count",
            str(PER_FILE),
            "--max-filesize",
            str(MAX_FILE_RG),
            "--max-columns",
            "2000",
            "--max-columns-preview",
        ]

    def _ripgrep(self, query: str, within: str, exts, deadline: float):
        """Walk the folders live; exts: only files with those extensions."""
        command = self._command()
        if self.root.show_hidden:
            command.append("--hidden")
        for name in self.skip_dirs:
            command += ["--glob", f"!**/{name}/**"]
        for ext in sorted(exts or ()):
            command += ["--iglob", f"*.{ext}"]
        roots = {
            root.real: name for name, root in self.root.searchable() if not within or name == within
        }
        command += ["--", query, *roots]

        def to_rel(path):
            found = self.root.find(path)  # rg prints paths under the folders it was given
            return found[0] + "/" + found[1] if found else None

        hits = []
        partial = self._run(command, to_rel, hits, deadline)
        return hits, partial

    def _run(self, command: list, to_rel, hits: list, deadline: float) -> bool:
        """Run ripgrep, adding its matches to hits; True if it was stopped by the deadline."""
        partial = False
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            for raw in process.stdout:
                if time.monotonic() > deadline:
                    partial = True
                    break
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                if event.get("type") != "match":
                    continue
                data = event["data"]
                path = data["path"].get("text")
                line = data["lines"].get("text")
                if path is None or line is None:  # not valid UTF-8
                    continue
                rel = to_rel(path)
                if rel is None or not self._allowed(rel):
                    continue
                encoded = line.encode("utf-8", "surrogateescape")
                spans = [
                    (
                        len(encoded[: m["start"]].decode("utf-8", "replace")),
                        len(encoded[: m["end"]].decode("utf-8", "replace")),
                    )
                    for m in data.get("submatches", [])
                ]
                hit = self._hit(rel, data.get("line_number"), line, spans)
                if hit:
                    hits.append(hit)
                if len(hits) >= LIMIT:
                    break
        finally:
            process.kill()
            process.wait()
            process.stdout.close()
        return partial

    def _python(self, query: str, files, deadline: float):
        needle = query.lower()
        hits = []
        partial = False
        for rel in files:
            ext = os.path.splitext(rel)[1].lower()
            if ext in SKIP_EXTS and not (ext[1:] in EXTRACTED and can_extract(ext[1:])):
                continue
            if time.monotonic() > deadline:
                partial = True
                break
            try:
                real = self.root.resolve(rel)
                if ext[1:] in EXTRACTED:
                    real = cached_text(real)
                    if real is None:
                        continue
                if os.path.getsize(real) > MAX_FILE_PY:
                    continue
                with open(real, "rb") as handle:
                    data = handle.read()
            except (Blocked, OSError):
                continue
            if b"\0" in data[:8192]:
                continue
            text = data.decode("utf-8", "replace")
            if needle not in text.lower():
                continue
            for number, line, spans in _matches(text, needle):
                hits.append(self._hit(rel, number, line, spans))
                if len(hits) >= LIMIT:
                    return hits, partial
        return hits, partial
