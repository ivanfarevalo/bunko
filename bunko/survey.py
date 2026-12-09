"""A walk of the served folders that decides how far to read each one, and records a map of what it found.

Folders are walked breadth first, across every served folder at once, so shallow folders come before deep ones and
a budget, when it runs out, leaves out the deepest material. Each folder is one of:

    normal       its files and subfolders are listed, and it's walked into
    crowded      more than CROWDED entries: its subfolders are listed, not its files, and it isn't walked into
    collection   COLLECTION or more subfolders that share a shape (a sweep's runs, a dataset's clips): its subfolders
                 are listed, and it isn't walked into

A folder's shape is the set of names inside it, with digits and hex runs folded, so `run_0042.log` and
`run_0043.log` count as the same name. See wiki/Search-Design.md.
"""

from __future__ import annotations

import os
import re
from collections import deque

CROWDED = 1000  # entries in a folder above which its files aren't listed, nor its subfolders walked
COLLECTION = 50  # similar subfolders that make a folder a collection
SAMPLES = 8  # subfolders looked into to decide whether they're similar
SIMILAR = 0.5  # share of names two shapes must have in common
SKIP_DIRS = frozenset({"node_modules", "__pycache__", "site-packages", "venv"})

_FOLD = re.compile(r"[0-9a-f]{6,}|\d+", re.IGNORECASE)


def shape(real: str) -> frozenset:
    """The names in a folder with digits and hex runs folded; folders end in "/". Empty if it can't be read."""
    try:
        with os.scandir(real) as listing:
            return frozenset(
                _FOLD.sub("#", entry.name) + ("/" if _is_dir(entry) else "") for entry in listing
            )
    except OSError:
        return frozenset()


def _is_dir(entry) -> bool:
    try:
        return entry.is_dir(follow_symlinks=False)
    except OSError:
        return False


def _similar(a: frozenset, b: frozenset) -> bool:
    if not a and not b:
        return True
    return len(a & b) / len(a | b) >= SIMILAR


def collection_shape(real: str, names: list):
    """The shape most of a folder's subfolders share, if they're a collection; else None."""
    if len(names) < COLLECTION:
        return None
    names = sorted(names)
    picks = {names[i * (len(names) - 1) // (SAMPLES - 1)] for i in range(SAMPLES)}
    shapes = [shape(os.path.join(real, name)) for name in sorted(picks)]
    first = shapes[0]
    alike = sum(_similar(first, other) for other in shapes[1:])
    return first if alike >= 0.75 * (len(shapes) - 1) else None


class Survey:
    """Walks the served folders (a Workspaces) and keeps the map: one record per folder it looked into."""

    def __init__(self, workspaces, within: str = ""):
        self.workspaces = workspaces
        self.within = within
        self.folders: list = []  # (path, depth, files, subfolders, kind, shape) for each folder listed

    def walk(self):
        """(workspace, path) for every path worth indexing, shallow first; folders end in "/"."""
        queue = deque()
        for name, root in self.workspaces.searchable():
            if self.within and name != self.within:
                continue
            yield name, name + "/"
            queue.append((root, name, root.real, name + "/", 0, {root.real}))
        while queue:
            root, name, real, rel, depth, seen = queue.popleft()
            try:
                with os.scandir(real) as listing:
                    entries = list(listing)
            except OSError:
                continue
            top = real == root.real
            if len(entries) > CROWDED:
                subfolders = [
                    entry.name
                    for entry in entries
                    if _is_dir(entry) and root.visible(entry.name, top=top)
                ]
                self._record(rel, depth, len(entries) - len(subfolders), len(subfolders), "crowded")
                for folder in subfolders:
                    yield name, rel + folder + "/"
                continue
            files, subfolders = [], []
            for entry in entries:
                if not root.visible(entry.name, top=top):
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
                (subfolders if is_dir else files).append((entry.name, target))
            for file_name, _target in files:
                yield name, rel + file_name
            common = collection_shape(real, [folder for folder, _ in subfolders])
            kind = "collection" if common is not None else "normal"
            self._record(rel, depth, len(files), len(subfolders), kind, common)
            for folder, target in subfolders:
                yield name, rel + folder + "/"
                if common is None and folder not in SKIP_DIRS and target not in seen:
                    seen.add(target)  # each folder once, which also stops symlink loops
                    queue.append((root, name, target, rel + folder + "/", depth + 1, seen))

    def _record(self, rel, depth, files, subfolders, kind, common=None):
        described = ", ".join(sorted(common)[:12]) if common else None
        self.folders.append((rel, depth, files, subfolders, kind, described))
