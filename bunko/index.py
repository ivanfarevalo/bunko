"""Search by name: every path in the served folders, kept compactly in memory, within a budget.

Paths are kept as large blocks of text, one path per line (with a lowercased copy of each block to match against,
when it has capitals), not as an object per path: about a tenth of the memory. A folder with more than CROWDED
entries, such as a folder of runs, frames, or clips, is listed with its subfolders' names, but not its files, and
isn't walked into further: it's still there to browse, and to search inside with Contents. The memory budget
(`--index-memory`) caps the rest. With a budget of 0 there's no index, and a search reads the disk instead, for up to
LIVE_SECONDS.
"""

from __future__ import annotations

import heapq
import os
import sys
import threading
import time

from .paths import Root

FRESH_FOR = 120  # seconds before a search triggers a rebuild in the background
DEFAULT_MEMORY = 256 * 2**20  # bytes
BLOCK_CHARS = 2**20  # characters of paths per block of text
CROWDED = 1000  # entries in a folder above which its subfolders aren't walked
LIVE_SECONDS = 3.0  # how long a search without an index reads the disk
MAX_RESULTS = 100
SKIP_DIRS = frozenset({"node_modules", "__pycache__", "site-packages", "venv"})


class _Block:
    """Paths of one workspace, one per line, each line ending in a newline; `lower` lines up with `text`, and is the
    same object when nothing in the block has capitals."""

    __slots__ = ("count", "lower", "size", "text", "workspace")

    def __init__(self, workspace: str, lines: list, lowers: list):
        self.workspace = workspace
        self.text = "\n".join(lines) + "\n"
        lower = "\n".join(lowers) + "\n"
        self.lower = self.text if lower == self.text else lower
        self.count = len(lines)
        self.size = sys.getsizeof(self.text) + (
            0 if self.lower is self.text else sys.getsizeof(self.lower)
        )


class _Builder:
    """Collects paths into blocks until the budget is spent."""

    def __init__(self, budget: int, blocks: list):
        self.budget = budget
        self.blocks = blocks
        self.workspace = None
        self.lines: list = []
        self.lowers: list = []
        self.chars = 0
        self.count = 0
        self.used = 0
        self.full = False

    def add(self, workspace: str, path: str) -> bool:
        """Add a path; False once the budget is spent."""
        if "\n" in path:
            return not self.full  # a name with a line break can't be one line of a block
        if workspace != self.workspace:
            self.flush()
            self.workspace = workspace
        lowered = path.lower()
        # A few characters change length when lowercased; such a path is matched as written, to keep lines aligned.
        self.lowers.append(lowered if len(lowered) == len(path) else path)
        self.lines.append(path)
        self.chars += len(path) + 1
        self.count += 1
        if self.chars >= BLOCK_CHARS:
            self.flush()
        return not self.full

    def flush(self) -> None:
        if not self.lines:
            return
        block = _Block(self.workspace, self.lines, self.lowers)
        self.blocks.append(block)
        self.used += block.size
        self.lines, self.lowers, self.chars = [], [], 0
        if self.used >= self.budget:
            self.full = True


class SearchIndex:
    """The paths of the served folders, rebuilt in the background when stale.

    Folders end in "/". During the first build the blocks fill in place, so searches work before the walk finishes.
    A rebuild keeps the old blocks until the new ones are done, so it briefly holds both.
    """

    def __init__(self, root: Root, memory: int = DEFAULT_MEMORY):
        self.root = root
        self.memory = memory
        self.enabled = memory > 0
        self.lock = threading.Lock()
        self.blocks: list = []
        self.count = 0
        self.used = 0
        self.building = False
        self.built_at = 0.0 if self.enabled else time.time()
        self.truncated = False
        self._builder = None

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
        first = self._builder if self.building and self._builder and not self.count else None
        return {
            "indexed": first.count if first else self.count,
            "indexing": self.building,
            "truncated": self.truncated,
            "index": self.enabled,
            "index_bytes": first.used if first else self.used,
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
        probe = max(tokens, key=len)  # the longest word has the fewest places to check
        hits = []
        for number, block in enumerate(list(self.blocks)):
            if within and block.workspace != within:
                continue
            lower = block.lower
            at = lower.find(probe)
            while at != -1:
                start = lower.rfind("\n", 0, at) + 1
                end = lower.find("\n", at)
                line = lower[start:end]
                if all(token in line for token in tokens):
                    name = line.rstrip("/").rsplit("/", 1)[-1]
                    hits.append(
                        (_rank(name, last), end - start, (number, start), block.text[start:end])
                    )
                at = lower.find(probe, end)
        return [hit[3] for hit in heapq.nsmallest(MAX_RESULTS, hits)]

    def files(self, within: str = ""):
        """Every indexed path, or with no index every path on disk; for search inside files without ripgrep."""
        if not self.enabled:
            for _workspace, path in self._walk(within):
                yield path
            return
        for block in list(self.blocks):
            if within and block.workspace != within:
                continue
            yield from block.text.splitlines()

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
        blocks: list = []
        builder = _Builder(self.memory, blocks)
        self._builder = builder
        if not self.built_at:
            self.blocks = blocks  # the first build: searches see blocks as they're made
        try:
            for workspace, path in self._walk():
                if not builder.add(workspace, path):
                    break
            builder.flush()
        finally:
            self.blocks = blocks
            self.count, self.used, self.truncated = builder.count, builder.used, builder.full
            self._builder = None
            self.built_at = time.time()
            self.building = False

    def _walk(self, within: str = ""):
        """(workspace, path) for every visible path, each starting with its workspace's name."""
        for name, root in self.root.searchable():
            if within and name != within:
                continue
            yield name, name + "/"
            yield from self._walk_root(root, name)

    def _walk_root(self, root, name: str):
        seen = {root.real}
        stack = [(root.real, name + "/")]
        while stack:
            real, rel = stack.pop()
            try:
                entries = list(os.scandir(real))
            except OSError:
                continue
            crowded = len(entries) > CROWDED
            for entry in entries:
                if not root.visible(entry.name, top=real == root.real):
                    continue
                try:
                    is_dir = entry.is_dir()
                except OSError:
                    continue
                target = entry.path
                if entry.is_symlink():
                    target = os.path.realpath(entry.path)
                    if not root.allowed_target(target):
                        continue
                child = rel + entry.name
                if not is_dir:
                    if not crowded:
                        yield name, child
                    continue
                yield name, child + "/"
                if not crowded and entry.name not in SKIP_DIRS and target not in seen:
                    seen.add(target)  # also stops symlink loops
                    stack.append((target, child + "/"))


def parse_size(text: str) -> int:
    """Bytes for a size like 256M, 1G, 512MB, or 0; a bare number is megabytes."""
    value = str(text).strip().upper().rstrip("B")
    units = {"K": 2**10, "M": 2**20, "G": 2**30}
    factor = units.get(value[-1:])
    number = value[:-1] if factor else value
    try:
        amount = float(number)
    except ValueError:
        raise ValueError(f"not a size: {text!r} (try 256M or 1G)") from None
    if amount < 0:
        raise ValueError(f"not a size: {text!r}")
    return int(amount * (factor or 2**20))


def _rank(name: str, word: str) -> int:
    if name == word:
        return 0
    if name.startswith(word):
        return 1
    return 2 if word in name else 3
