"""Search by name: the paths in the served folders, in an SQLite file on disk, so it takes almost no memory.

Which paths: the survey (survey.py) decides, walking shallow folders first and leaving out the insides of crowded
folders and collections; MAX_PATHS caps the rest. The file also keeps the survey's map of the folders, and each
file's extension, so content search can ask for every document. Each server keeps its own file in the cache folder,
built afresh when it starts and deleted when it stops. With `--no-index` there's no file, and a search reads the
disk instead, for up to LIVE_SECONDS.
"""

from __future__ import annotations

import atexit
import contextlib
import heapq
import os
import sqlite3
import threading
import time

from .paths import Root
from .storage import cache_dir
from .survey import Survey

FRESH_FOR = 120  # seconds before a search triggers a rebuild in the background
MAX_PATHS = (
    2_000_000  # about 300 MB of disk; the walk is shallow first, so what's left out is the deepest
)
BATCH = 2000  # paths written per transaction while building: searches see the first build fill in at this pace
LIVE_SECONDS = 3.0  # how long a search without an index reads the disk
MAX_RESULTS = 100

# One row per path. `name_at` is where its last part starts (1-based, as SQLite's substr counts), for ranking.
# `folded` holds the lowercased path only when lowercasing changes more than ASCII letters, which LIKE already
# matches either way. `ext` is a file's lowercased extension without the dot (NULL for folders), for content search.
# `folders` is the survey's map.
SCHEMA = """
CREATE TABLE paths (path TEXT NOT NULL, name_at INTEGER NOT NULL, folded TEXT, ext TEXT);
CREATE TABLE folders (path TEXT NOT NULL, depth INTEGER, files INTEGER, subfolders INTEGER, kind TEXT, shape TEXT);
"""


def index_folder() -> str:
    return os.path.join(cache_dir(), "index")


def drop_stale(folder: str) -> None:
    """Remove index files left by servers that stopped without cleaning up."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        pid = name.split(".", 1)[0]
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(folder, name))
        except OSError:
            pass  # alive, but someone else's


def _remove(path: str) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        with contextlib.suppress(OSError):
            os.remove(path + suffix)


class SearchIndex:
    """The paths of the served folders, rebuilt in the background when stale.

    Folders end in "/". A rebuild writes a new file and swaps it in when done. During the first build, searches read
    the file as it fills, so they work before the walk finishes.
    """

    def __init__(self, root: Root, enabled: bool = True, path: str | None = None):
        self.root = root
        self.enabled = enabled
        self.lock = threading.Lock()
        self.count = 0
        self.building = False
        self.built_at = 0.0 if enabled else time.time()
        self.truncated = False
        self.ready = None  # the file searches read
        self._progress = 0
        self.path = None
        if enabled:
            if path is None:
                folder = index_folder()
                os.makedirs(folder, mode=0o700, exist_ok=True)
                drop_stale(folder)
                path = os.path.join(folder, f"{os.getpid()}.{id(self):x}.db")
            self.path = path
            _remove(path)
            atexit.register(self.close)

    def close(self) -> None:
        """Delete the index files."""
        if self.path:
            _remove(self.path)
            _remove(self.path + ".new")

    def refresh(self) -> None:
        """Start a rebuild if the index is stale and none is running."""
        if not self.enabled:
            return
        with self.lock:
            if self.building or time.time() - self.built_at < FRESH_FOR:
                return
            self.building = True
        threading.Thread(target=self._build, daemon=True).start()

    def status(self) -> dict:
        self.refresh()
        first = self.building and not self.built_at
        size = 0
        if self.ready:
            with contextlib.suppress(OSError):
                size = os.path.getsize(self.ready)
        return {
            "indexed": self._progress if first else self.count,
            "indexing": self.building,
            "truncated": self.truncated,
            "index": self.enabled,
            "index_bytes": size,
        }

    def search(self, query: str, within: str = "") -> list:
        """Paths containing every word of the query, best name matches first; within: only in that workspace."""
        tokens = query.lower().split()
        if not tokens:
            return []
        if not self.enabled:
            return self._read_disk(tokens, within)
        self.refresh()
        last = tokens[-1]
        where, params = [], []
        for token in tokens:
            pattern = "%" + _escape(token) + "%"
            where.append(
                "(path LIKE ? ESCAPE '\\' OR (folded IS NOT NULL AND folded LIKE ? ESCAPE '\\'))"
            )
            params += [pattern, pattern]
        if within:
            where.append("substr(path, 1, ?) = ?")
            params += [len(within) + 1, within + "/"]
        name = "lower(rtrim(substr(coalesce(folded, path), name_at), '/'))"
        word = _escape(last)
        rank = (
            f"CASE WHEN {name} = ? THEN 0 WHEN {name} LIKE ? ESCAPE '\\' THEN 1"
            f" WHEN {name} LIKE ? ESCAPE '\\' THEN 2 ELSE 3 END"
        )
        sql = (
            f"SELECT path FROM paths WHERE {' AND '.join(where)}"
            f" ORDER BY {rank}, length(path), rowid LIMIT {MAX_RESULTS}"
        )
        params += [last, word + "%", "%" + word + "%"]
        try:
            with contextlib.closing(self._connect()) as db:
                return [row[0] for row in db.execute(sql, params)]
        except sqlite3.Error:
            return []  # no file yet, or one being swapped in

    def files(self, within: str = "", exts=None):
        """Every indexed file, or with no index every file the survey finds; exts: only those extensions
        (lowercase, no dot). Folders are left out."""
        if not self.enabled:
            for _workspace, path in self._walk(within):
                if path.endswith("/"):
                    continue
                if exts is None or os.path.splitext(path)[1][1:].lower() in exts:
                    yield path
            return
        try:
            db = self._connect()
        except sqlite3.Error:
            return
        where, params = ["substr(path, -1) != '/'"], []
        if within:
            where.append("substr(path, 1, ?) = ?")
            params += [len(within) + 1, within + "/"]
        if exts is not None:
            where.append(f"ext IN ({', '.join('?' * len(exts))})")
            params += sorted(exts)
        try:
            rows = db.execute(f"SELECT path FROM paths WHERE {' AND '.join(where)}", params)
            for (path,) in rows:
                yield path
        except sqlite3.Error:
            return
        finally:
            db.close()

    def _connect(self):
        if not self.ready:
            raise sqlite3.OperationalError("no index yet")
        db = sqlite3.connect(self.ready, timeout=1, check_same_thread=False)
        db.execute("PRAGMA cache_size = -2000")  # 2 MB
        return db

    def _read_disk(self, tokens: list, within: str) -> list:
        last = tokens[-1]
        deadline = time.monotonic() + LIVE_SECONDS
        hits = []
        for order, (_workspace, path) in enumerate(self._walk(within)):
            if order % 256 == 0 and time.monotonic() > deadline:
                break
            lowered = path.lower()
            if all(token in lowered for token in tokens):
                name = lowered.rstrip("/").rsplit("/", 1)[-1]
                hits.append((_rank(name, last), len(path), order, path))
        return [hit[3] for hit in heapq.nsmallest(MAX_RESULTS, hits)]

    def _build(self) -> None:
        first = not self.built_at
        target = self.path if first else self.path + ".new"
        _remove(target)
        count, truncated = 0, False
        survey = Survey(self.root)
        try:
            db = sqlite3.connect(target, check_same_thread=False)
            try:
                if first:
                    db.execute("PRAGMA journal_mode = WAL")  # searches read it while it fills
                else:
                    db.execute("PRAGMA journal_mode = OFF")
                db.execute("PRAGMA synchronous = OFF")
                db.execute("PRAGMA cache_size = -2000")
                db.executescript(SCHEMA)
                db.commit()
                if first:
                    self.ready = target
                batch = []

                def write():
                    db.executemany("INSERT INTO paths VALUES (?, ?, ?, ?)", batch)
                    db.executemany("INSERT INTO folders VALUES (?, ?, ?, ?, ?, ?)", survey.folders)
                    db.commit()
                    batch.clear()
                    survey.folders.clear()

                for _workspace, path in survey.walk():
                    if count >= MAX_PATHS:
                        truncated = True
                        break
                    batch.append(_row(path))
                    count += 1
                    if len(batch) >= BATCH:
                        write()
                        self._progress = count
                write()
                db.execute("CREATE INDEX by_ext ON paths (ext)")
                db.commit()
                if first:
                    with contextlib.suppress(
                        sqlite3.Error
                    ):  # back to one file, if no search is reading it
                        db.execute("PRAGMA journal_mode = DELETE")
            finally:
                db.close()
            if not first:
                os.replace(target, self.path)
                self.ready = self.path
            self.count, self.truncated = count, truncated
        except (sqlite3.Error, OSError):
            if not first:
                _remove(target)
        finally:
            self._progress = 0
            self.built_at = time.time()
            self.building = False

    def _walk(self, within: str = ""):
        """(workspace, path) for every path worth indexing; see survey.py."""
        yield from Survey(self.root, within).walk()


def _row(path: str) -> tuple:
    name_at = path.rstrip("/").rfind("/") + 2
    lowered = path.lower()
    ascii_only = lowered == "".join(c.lower() if c.isascii() else c for c in path)
    ext = None
    if not path.endswith("/"):
        ext = os.path.splitext(path[name_at - 1 :])[1][1:].lower() or None
    return (path, name_at, None if ascii_only else lowered, ext)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _rank(name: str, word: str) -> int:
    if name == word:
        return 0
    if name.startswith(word):
        return 1
    return 2 if word in name else 3
