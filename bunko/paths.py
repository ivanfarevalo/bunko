"""The served folder, and the rules for which paths inside it may be read."""

from __future__ import annotations

import fnmatch
import os
import re

# Files that hold keys and passwords: never listed or served, like dotfiles, even with --hidden.
CREDENTIALS = (
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ecdsa*",
    "id_ed25519*",
    "credentials*.json",
)


def is_credential(name: str) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatchcase(lowered, pattern) for pattern in CREDENTIALS)


class Blocked(Exception):
    """A path that must look like it doesn't exist."""


class Root:
    """The served directory.

    Paths are relative, slash-separated, and checked by `resolve` before any
    file is touched. Dotfiles stay hidden unless `show_hidden` is set, including
    when a symlink points at one. Credential files always stay hidden, and so do
    the names in `hide` at the top.
    """

    def __init__(self, path: str, show_hidden: bool = False, hide=()):
        self.given = os.path.abspath(path)
        self.real = os.path.realpath(path)
        self.show_hidden = show_hidden
        self.hide = frozenset(hide)

    def allowed_target(self, real: str) -> bool:
        """Whether a symlink may land on `real`.

        Symlinks may leave the root, as with http.server, because data often
        lives on another disk. They may not reach a dotfile. Only the part of
        the target below where it leaves the root counts, so serving a folder
        that is itself inside a dot-directory still works.
        """
        if self.show_hidden:
            return True
        below = real[len(os.path.commonpath([self.real, real])) :]
        return not any(part.startswith(".") for part in below.split(os.sep))

    def resolve(self, rel: str) -> str:
        """The real path for a relative one, or `Blocked`."""
        parts = [part for part in rel.split("/") if part not in ("", ".")]
        if ".." in parts or "\x00" in rel or any(os.sep in part for part in parts):
            raise Blocked(rel)
        if not self.show_hidden and any(part.startswith(".") for part in parts):
            raise Blocked(rel)
        if any(is_credential(part) for part in parts) or (parts and parts[0] in self.hide):
            raise Blocked(rel)
        real = os.path.realpath(os.path.join(self.real, *parts))
        if not self.allowed_target(real):
            raise Blocked(rel)
        return real

    def visible(self, name: str, top: bool = False) -> bool:
        """Whether a directory entry with this name is listed at all (top: in the root folder itself)."""
        if not is_utf8(name) or is_credential(name) or (top and name in self.hide):
            return False
        return self.show_hidden or not name.startswith(".")


class Workspaces:
    """The folders a server serves, each under a short name that's the first segment of every path.

    It resolves paths like a Root does, so code that takes a Root takes this too: "notes/a/b.md" is "a/b.md" in
    the workspace named "notes". The empty path is the list of workspaces, not a folder. A catalog adds the
    library's folders, under names of three or four segments that start with "_" (see catalog.py).
    """

    def __init__(self, folders, show_hidden: bool = False, catalog=None):
        self.show_hidden = show_hidden
        self.roots = {}
        self.catalog = catalog
        for name, path in folders:
            self.roots[name] = Root(path, show_hidden)

    @property
    def names(self) -> list:
        return list(self.roots)

    @property
    def first(self) -> str:
        return next(iter(self.roots))

    def library_roots(self) -> dict:
        return self.catalog.roots if self.catalog else {}

    def searchable(self) -> list:
        """(name, Root) for every folder search covers, each file once: the served folders, then the library's
        folders that aren't inside one already covered (by its path as given, or its real path, or where a link at
        the top of a served folder leads)."""
        wanted = self.catalog.searchable if self.catalog else set()
        covered = [
            (place, root) for root in self.roots.values() for place in (root.given, root.real)
        ]
        for root in self.roots.values():
            covered.extend((target, None) for target in _linked_folders(root))
        out = list(self.roots.items())
        library = sorted(self.library_roots().items(), key=lambda item: len(item[1].real))
        for name, root in library:
            places = (root.given, root.real)
            if name not in wanted or any(_covers(c, p) for p in places for c in covered):
                continue
            covered.extend((place, root) for place in places)
            out.append((name, root))
        return out

    def get(self, name: str) -> Root:
        return self.roots.get(name) or self.library_roots()[name]

    def split(self, path: str):
        """(name, rest of the path) for a path that starts with a workspace's name, or Blocked."""
        parts = [part for part in str(path).split("/") if part not in ("", ".")]
        if parts and parts[0] in self.roots:
            return parts[0], "/".join(parts[1:])
        library = self.library_roots()
        for size in (4, 3):
            name = "/".join(parts[:size])
            if len(parts) >= size and name in library:
                return name, "/".join(parts[size:])
        raise Blocked(path)

    def root_of(self, path: str) -> Root:
        return self.get(self.split(path)[0])

    def resolve(self, path: str) -> str:
        name, rest = self.split(path)
        return self.get(name).resolve(rest)

    def find(self, real: str):
        """(name, path inside it) for the innermost workspace holding a real path, or None."""
        best = None
        everything = {**self.library_roots(), **self.roots}
        for name, root in everything.items():
            try:
                inside = os.path.commonpath([root.real, real]) == root.real
            except ValueError:
                continue
            if inside and (best is None or len(root.real) > len(everything[best[0]].real)):
                rest = os.path.relpath(real, root.real)
                best = (name, "" if rest == "." else rest.replace(os.sep, "/"))
        return best


HOME_WARNING = (
    "{path} is your home folder: everyone who can reach your Bunko server could read your files there "
    "(dotfiles such as .ssh, and credential files, stay hidden)."
)


def reach(path) -> str | None:
    """How far serving a folder reaches: "home" for the home folder itself, "everything" for the filesystem
    root or a folder holding the home folder (which holds other people's too), None for any other folder."""
    real = os.path.realpath(os.path.expanduser(str(path)))
    home = os.path.realpath(os.path.expanduser("~"))
    if real == home:
        return "home"
    if real == os.path.realpath(os.sep):
        return "everything"
    try:
        return "everything" if os.path.commonpath([real, home]) == real else None
    except ValueError:
        return None


def workspace_name(path: str, taken=()) -> str:
    """A short, URL-safe name for a folder, from its own name, unique among `taken`."""
    base = re.sub(r"[^a-z0-9._-]+", "-", os.path.basename(os.path.normpath(path)).lower()).strip(
        "-."
    )
    base = base.lstrip("_") or "files"
    name, number = base, 2
    while name in taken:
        name, number = f"{base}-{number}", number + 1
    return name


def _covers(covered: tuple, path: str) -> bool:
    """Whether a walk of a covered folder reaches path: it's inside, and not under a name the walk hides."""
    folder, root = covered
    if not _inside(path, folder):
        return False
    first = os.path.relpath(path, folder).split(os.sep)[0]
    return not (root and first in root.hide)


def _linked_folders(root: Root) -> list:
    """Where the links at the top of a served folder lead, for the folders search reaches through them."""
    out = []
    try:
        with os.scandir(root.real) as listing:
            for entry in listing:
                if entry.is_symlink() and root.visible(entry.name, top=True):
                    target = os.path.realpath(entry.path)
                    if os.path.isdir(target) and root.allowed_target(target):
                        out.append(target)
    except OSError:
        pass
    return out


def _inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:
        return False


def is_utf8(name: str) -> bool:
    """Names that aren't valid UTF-8 can't round-trip through a URL, so they're skipped."""
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _chunks(text: str) -> list:
    return [
        (0, int(part), "") if part.isdecimal() else (1, 0, part)
        for part in re.split(r"(\d+)", text.lower())
        if part
    ]


def natural_key(name: str) -> tuple:
    """Sort key that puts frame_2 before frame_10, and clip.mp4 before clip2.webm."""
    stem, ext = os.path.splitext(name)
    return _chunks(stem), _chunks(ext)
