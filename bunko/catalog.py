"""The library's projects and workspaces, as a server shows them: named groupings over real folders.

Each real folder gets a path a served folder can never have (their names never start with "_"):

    _projects/<project>/documents/...          the project's folder in the library, less its settings and folders/
    _projects/<project>/folders/<folder>/...   each folder in its folders/ directory
    _projects/<project>/worktrees/<tree>/...   each checkout of its repository, the main checkout ("main") first
    _projects/<project>/folder/<name>/...      a project without git: its own folder
    _workspaces/<name>/documents/...           a workspace's own folder in the library, less its settings and folders/
    _workspaces/<name>/folders/<folder>/...    each folder in its folders/ directory (or listed in its record)

A project's or workspace's documents/ shows what's at the top of its folder: a project made before 0.10 keeps its
documents there. When those move into folders/, their old paths still lead to them (see moved).

The library is written by agents as well as people, so a record can't make the server show everything: no folder
may be the filesystem root, or a folder holding the home folder. The home folder itself needs the user's yes when
it's recorded (--allow-home).
"""

from __future__ import annotations

import os
import subprocess
import time

from .paths import Root, reach, workspace_name

PROJECTS = "_projects"
WORKSPACES = "_workspaces"
RECORD = "bunko.json"
TREES_TTL = 30  # seconds before a repository's worktrees are listed again, if nothing else says they changed


def find_library() -> str | None:
    """The library of the person running the server, or None when it can't be used."""
    from .doc import config, library

    try:
        return library.locate(config.read(config.user_path()))
    except library.LibraryError:
        return None


def servable(path) -> bool:
    """Whether a folder named in the library may be shown: one that exists, and isn't the filesystem root or a
    folder holding the home folder. The home folder itself is allowed: the commands that record it ask first."""
    if not isinstance(path, str) or not path or not os.path.isdir(path):
        return False
    return reach(path) != "everything"


def _has_documents(root: Root) -> bool:
    """Whether a workspace's own folder holds anything to show, besides its settings and folders."""
    try:
        with os.scandir(root.real) as listing:
            return any(root.visible(entry.name, top=True) for entry in listing)
    except OSError:
        return False


def is_checkout(path) -> bool:
    return servable(path) and os.path.exists(os.path.join(path, ".git"))


class Catalog:
    """The roots under _projects/ and _workspaces/, and the view the sidebar draws, refreshed from the library."""

    def __init__(self, library: str, show_hidden: bool = False):
        self.library = library
        self.show_hidden = show_hidden
        self.roots: dict = {}
        # The roots search covers: not the extra worktrees, which repeat the main one.
        self.searchable: set = set()
        self.view = {"projects": [], "workspaces": []}
        self._trees: dict = {}

    def refresh(self) -> bool:
        """Read the library again; True when the set of roots changed."""
        from .doc import library

        roots, searchable, projects = {}, set(), []
        for name, folder, record in library.projects(self.library):
            documents = f"{PROJECTS}/{name}/documents"
            mine = Root(folder, self.show_hidden, library.SETTINGS)
            roots[documents] = mine
            searchable.add(documents)
            folders = self._folders(roots, searchable, f"{PROJECTS}/{name}", folder, record)
            trees, own = [], None
            repo = record.get("repo")
            if record.get("worktrees", True) is not False:
                for tree in self.worktrees(repo):
                    key = f"{PROJECTS}/{name}/worktrees/{tree['name']}"
                    roots[key] = Root(tree["root"], self.show_hidden)
                    if tree["main"]:
                        searchable.add(key)
                    trees.append({**tree, "path": key})
                if not trees and servable(repo) and not os.path.exists(os.path.join(repo, ".git")):
                    # A project without git: its folder, under its own name.
                    label = workspace_name(repo)
                    key = f"{PROJECTS}/{name}/folder/{label}"
                    roots[key] = Root(repo, self.show_hidden)
                    searchable.add(key)
                    own = {"name": label, "path": key, "root": os.path.abspath(repo)}
            projects.append(
                {
                    "name": name,
                    "workspace": record.get("workspace") or None,
                    "documents": documents,
                    "has_documents": _has_documents(mine),
                    "folders": folders,
                    "root": folder,
                    "repo": repo,
                    "worktrees": trees,
                    "folder": own,
                }
            )
        workspaces = []
        for name, folder, record in library.workspaces(self.library):
            documents = f"{WORKSPACES}/{name}/documents"
            own = Root(folder, self.show_hidden, library.SETTINGS)
            roots[documents] = own
            searchable.add(documents)
            folders = self._folders(roots, searchable, f"{WORKSPACES}/{name}", folder, record)
            workspaces.append(
                {
                    "name": name,
                    "documents": documents,
                    "has_documents": _has_documents(own),
                    "root": folder,
                    "projects": [p["name"] for p in projects if p["workspace"] == name],
                    "folders": folders,
                }
            )
        changed = {key: root.real for key, root in roots.items()} != {
            key: root.real for key, root in self.roots.items()
        }
        self.roots, self.searchable = roots, searchable
        self.view = {"projects": projects, "workspaces": workspaces}
        return changed

    def _folders(self, roots: dict, searchable: set, base: str, folder: str, record: dict) -> list:
        """Register a project's or workspace's folders as roots under base/folders/; the sidebar's view of them."""
        from .doc import library

        sections = record.get("sections")
        sections = sections if isinstance(sections, dict) else {}
        folders, taken = [], []
        for label, given in library.own_folders(folder, record):
            if not servable(given):
                continue
            part = workspace_name(given, taken)
            taken.append(part)
            key = f"{base}/folders/{part}"
            roots[key] = Root(given, self.show_hidden)
            searchable.add(key)
            icon = sections.get(label)
            folders.append(
                {
                    "name": label,
                    "path": key,
                    "root": os.path.abspath(given),
                    "section": icon if isinstance(icon, str) and icon else None,
                }
            )
        return folders

    def section(self, kind: str, owner: str, folder: str, icon: str | None) -> None:
        """Make one of a project's or workspace's folders a section of its own (see library.set_section);
        ValueError when there's no such project, workspace, or folder."""
        from .doc import library

        entries = library.projects if kind == "project" else library.workspaces
        for name, path, _record in entries(self.library):
            if name == owner:
                library.set_section(path, folder, icon)
                self.refresh()
                return
        raise ValueError(f"no {kind} {owner!r}")

    def moved(self, path: str) -> str | None:
        """Where a path under a project's or workspace's documents/ went, when it was moved into its folders/
        (`bunko doc project --to-folders`); None when it didn't."""
        parts = path.strip("/").split("/")
        if len(parts) < 4 or parts[0] not in (PROJECTS, WORKSPACES) or parts[2] != "documents":
            return None
        kind = "projects" if parts[0] == PROJECTS else "workspaces"
        entry = next(
            (item for item in self.view[kind] if item["name"] == parts[1]),
            None,
        )
        if not entry:
            return None
        target = os.path.join(entry["root"], "folders", parts[3])
        for item in entry["folders"]:
            if item["root"] == os.path.abspath(target):
                return "/".join([item["path"], *parts[4:]])
        return None

    def worktrees(self, repo) -> list:
        """The repository's checkouts, the main one first, from `git worktree list`; cached until worktrees come
        or go."""
        if not isinstance(repo, str) or not os.path.isdir(os.path.join(repo, ".git")):
            return []  # not the main checkout of a git repository
        try:
            stamp = os.stat(os.path.join(repo, ".git", "worktrees")).st_mtime_ns
        except OSError:
            stamp = 0
        cached = self._trees.get(repo)
        if cached and cached[0] == stamp and time.time() - cached[1] < TREES_TTL:
            return cached[2]
        try:
            done = subprocess.run(
                ["git", "-C", repo, "worktree", "list", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            listing = done.stdout if done.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            listing = ""
        trees, taken = [], ["main"]
        for block in listing.strip().split("\n\n"):
            facts = dict(
                line.split(" ", 1) if " " in line else (line, "") for line in block.splitlines()
            )
            path = facts.get("worktree")
            if not path or "bare" in facts or not is_checkout(path):
                continue
            main = not trees
            label = "main" if main else workspace_name(path, taken)
            taken.append(label)
            branch = facts.get("branch", "")
            branch = (
                branch[len("refs/heads/") :] if branch.startswith("refs/heads/") else branch
            ) or None
            trees.append({"name": label, "root": path, "branch": branch, "main": main})
        self._trees[repo] = (stamp, time.time(), trees)
        return trees
