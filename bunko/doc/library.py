"""The library: one folder, outside every git repository, holding a person's Bunko documents.

    <library>/projects/<name>/              a project's bunko.json and settings (such as styles/)
    <library>/projects/<name>/folders/      its folders: docs/, notes/, experiments/, and links to folders elsewhere
    <library>/workspaces/<name>/            a workspace's bunko.json and settings
    <library>/workspaces/<name>/folders/    its folders: its own, and links to folders elsewhere

Projects and workspaces are shaped alike: settings at the top, out of sight, and everything shown in folders/. A
bunko.json may make some of those folders sections of their own ("sections": name to icon).

A project is usually a git repository; its bunko.json records which one ("repo", the main checkout, and "origin",
its remote), so every checkout and worktree of it finds the same folder, and nothing is written into the repository.
A project made before 0.10 has no folders/: its documents are at the top of its folder, and stay there until it's
moved (`bunko doc project --to-folders`). A workspace holds the projects whose bunko.json names it (a project is in
one workspace at most); its bunko.json may still list folders elsewhere ("folders", from before folders/ existed).
"""

from __future__ import annotations

import json
import os
import re
import subprocess

FILE = "bunko.json"
PROJECTS = "projects"
WORKSPACES = "workspaces"
FOLDERS = "folders"  # inside a workspace's folder
SETTINGS = (FILE, FOLDERS, "styles")  # what a workspace's folder holds besides documents
SECTION_ICONS = ("folder", "flask", "docs", "database", "chart", "box", "star")
DEFAULT = "~/Bunko"
FALLBACK = (
    "~/BunkoDocs"  # when ~/Bunko is taken: a git repository (on a Mac, ~/bunko is the same folder)
)


class LibraryError(ValueError):
    """A library that can't be used, with a message for the user."""


def repository_of(path: str) -> str | None:
    """The top folder of the git repository (or worktree) a path is in, found by its .git; None outside git."""
    folder = os.path.abspath(os.path.expanduser(path))
    while True:
        if os.path.exists(os.path.join(folder, ".git")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def locate(user: dict) -> str:
    """The library folder: the user's "library" setting, else ~/Bunko, else ~/BunkoDocs. Never inside a git
    repository, where documents would be lost with a worktree or end up committed."""
    given = user.get("library")
    if given:
        path = os.path.normpath(os.path.abspath(os.path.expanduser(given)))
        check(path)
        return path
    for candidate in (DEFAULT, FALLBACK):
        path = os.path.expanduser(candidate)
        if not (os.path.exists(path) and not os.path.isdir(path)) and not repository_of(path):
            return path
    raise LibraryError(
        f"Both {DEFAULT} and {FALLBACK} are inside git repositories. Choose a library folder outside any: "
        "bunko doc init --library FOLDER"
    )


def check(path: str) -> None:
    repo = repository_of(path)
    if repo:
        raise LibraryError(
            f"The library {path} is inside the git repository {repo}. Documents there would be lost with a "
            "worktree or committed by accident: choose a folder outside every repository."
        )


def read(path: str) -> dict:
    try:
        with open(path) as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w") as out:
        out.write(json.dumps(data, indent=2, sort_keys=True) + "\n")
    os.replace(temp, path)


def _inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([folder, path]) == folder
    except ValueError:
        return False


def _entries(library: str, kind: str) -> list:
    """(name, folder, record) for each project or workspace in the library."""
    base = os.path.join(library, kind)
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    out = []
    for name in names:
        folder = os.path.join(base, name)
        record = os.path.join(folder, FILE)
        if os.path.isfile(record):
            out.append((name, folder, read(record)))
    return out


def projects(library: str) -> list:
    return _entries(library, PROJECTS)


def workspaces(library: str) -> list:
    return _entries(library, WORKSPACES)


def in_library(library: str, path: str, kind: str) -> str | None:
    """The project's (or workspace's) folder when path is inside it in the library."""
    base = os.path.join(library, kind)
    path = os.path.abspath(path)
    if not _inside(path, base) or path == base:
        return None
    folder = os.path.join(base, os.path.relpath(path, base).split(os.sep)[0])
    return folder if os.path.isfile(os.path.join(folder, FILE)) else None


def project_for(library: str, path: str) -> str | None:
    """The library folder of the project a path belongs to: one inside the library, or the project whose
    repository (its main checkout, or its folder for a project without git) holds the path."""
    inside = in_library(library, path, PROJECTS)
    if inside:
        return inside
    real = os.path.realpath(path)
    best = None
    for _name, folder, record in projects(library):
        repo = record.get("repo")
        if repo and _inside(real, repo) and (best is None or len(repo) > len(best[1])):
            best = (folder, repo)
    return best[0] if best else None


def home(folder: str) -> str:
    """Where a project's or workspace's documents and folders go: its folders/, or, for a project made before
    0.10, its own folder."""
    own = os.path.join(folder, FOLDERS)
    return (
        own
        if os.path.isdir(own) or os.path.basename(os.path.dirname(folder)) == WORKSPACES
        else folder
    )


def owner(path: str) -> str:
    """The project's or workspace's folder, for a path that may be its folders/."""
    parent = os.path.dirname(path)
    if os.path.basename(path) == FOLDERS and os.path.isfile(os.path.join(parent, FILE)):
        return parent
    return path


def to_folders(folder: str) -> list:
    """Move a project made before 0.10 into today's shape: everything at the top of its folder, except its
    settings and dotfiles, into folders/. An absolute experiments setting that pointed inside follows (a
    relative one already does: it's relative to folders/ from now on). The paths moved, as they are now."""
    own = os.path.join(folder, FOLDERS)
    names = [
        name
        for name in sorted(os.listdir(folder))
        if name not in SETTINGS and not name.startswith(".")
    ]
    clash = [name for name in names if os.path.lexists(os.path.join(own, name))]
    if clash:
        raise LibraryError(f"{own} already has {', '.join(clash)}: move those yourself first.")
    os.makedirs(own, exist_ok=True)
    moved = []
    for name in names:
        os.rename(os.path.join(folder, name), os.path.join(own, name))
        moved.append(os.path.join(own, name))
    path = os.path.join(folder, FILE)
    record = read(path)
    experiments = record.get("experiments")
    given = os.path.expanduser(experiments) if isinstance(experiments, str) else ""
    if os.path.isabs(given):
        full = os.path.normpath(given)
        if _inside(full, folder) and not _inside(full, own):
            record["experiments"] = os.path.join(own, os.path.relpath(full, folder))
            write(path, record)
    return moved


def own_folders(folder: str, record: dict) -> list:
    """(name, path) for each folder a project or workspace has: what its folders/ directory holds, links
    included, then any its record lists. Paths are as given (a link stays a link), and may not exist."""
    own = os.path.join(folder, FOLDERS)
    try:
        names = sorted(os.listdir(own), key=str.lower)
    except OSError:
        names = []
    out = [
        (name, os.path.join(own, name))
        for name in names
        if not name.startswith(".") and os.path.isdir(os.path.join(own, name))
    ]
    listed = record.get("folders") or []
    for given in listed if isinstance(listed, list) else []:
        if isinstance(given, str) and given:
            out.append((os.path.basename(os.path.normpath(given)), given))
    return out


def link_folder(folder: str, path: str) -> str:
    """Link a folder elsewhere into a project's or workspace's folders/ directory, under its own name (numbered if taken);
    the link's path. A folder already linked there keeps its link."""
    own = os.path.join(folder, FOLDERS)
    os.makedirs(own, exist_ok=True)
    real = os.path.realpath(path)
    for _name, given in own_folders(folder, {}):
        if os.path.islink(given) and os.path.realpath(given) == real:
            return given
    base = os.path.basename(os.path.normpath(path)) or "folder"
    name, number = base, 2
    while os.path.lexists(os.path.join(own, name)):
        name, number = f"{base}-{number}", number + 1
    link = os.path.join(own, name)
    os.symlink(path, link)
    return link


def unlink_folder(folder: str, path: str) -> str | None:
    """Remove the link in a project's or workspace's folders/ directory that leads to path (or is it); the link removed, if
    any. Only links: a real folder there is never deleted."""
    real = os.path.realpath(path)
    for _name, given in own_folders(folder, {}):
        if os.path.islink(given) and (
            os.path.realpath(given) == real or os.path.abspath(path) == given
        ):
            os.unlink(given)
            return given
    return None


def set_section(folder: str, name: str, icon: str | None) -> None:
    """Make one of a project's or workspace's folders a section of its own, drawn with icon, or (icon None) put
    it back among its folders."""
    if icon is not None and icon not in SECTION_ICONS:
        raise LibraryError(f"No icon {icon!r}. Icons: {', '.join(SECTION_ICONS)}")
    path = os.path.join(folder, FILE)
    record = read(path)
    names = [label for label, _ in own_folders(folder, record)]
    if name not in names:
        raise LibraryError(
            f"No folder {name!r} in this workspace. Its folders: {', '.join(names) or 'none'}"
        )
    sections = record.get("sections")
    sections = dict(sections) if isinstance(sections, dict) else {}
    if icon:
        sections[name] = icon
    else:
        sections.pop(name, None)
    if sections:
        record["sections"] = sections
    else:
        record.pop("sections", None)
    write(path, record)


def workspace_for(library: str, path: str, project: str | None) -> str | None:
    """The workspace that covers a path: the one it's inside in the library, its project's, or one listing a
    folder that holds it."""
    inside = in_library(library, path, WORKSPACES)
    if inside:
        return inside
    if project:
        name = read(os.path.join(project, FILE)).get("workspace")
        if name:
            folder = os.path.join(library, WORKSPACES, name)
            return folder if os.path.isfile(os.path.join(folder, FILE)) else None
        return None
    real = os.path.realpath(path)
    for _name, folder, record in workspaces(library):
        for _label, listed in own_folders(folder, record):
            if _inside(path, listed) or _inside(real, os.path.realpath(listed)):
                return folder
    return None


def origin(repo: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", "-C", repo, "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    url = done.stdout.strip()
    return url if done.returncode == 0 and url else None


def find(library: str, repo: str) -> str | None:
    """The project for a repository's main checkout, finding one that moved by its origin remote (and recording
    its new place)."""
    repo = os.path.realpath(repo)
    for _name, folder, record in projects(library):
        if record.get("repo") == repo:
            return folder
    remote = origin(repo) if os.path.isdir(os.path.join(repo, ".git")) else None
    if remote:
        for _name, folder, record in projects(library):
            if record.get("origin") == remote and not os.path.isdir(record.get("repo") or ""):
                record["repo"] = repo
                write(os.path.join(folder, FILE), record)
                return folder
    return None


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


def add_project(library: str, repo: str, name: str | None = None) -> tuple[str, bool]:
    """The project's library folder, recording it first when it's new: (folder, created)."""
    repo = os.path.realpath(repo)
    found = find(library, repo)
    if found:
        return found, False
    base = slug(name or os.path.basename(repo))
    candidate, number = base, 1
    while os.path.exists(os.path.join(library, PROJECTS, candidate)):
        number += 1
        candidate = f"{base}-{number}"
    folder = os.path.join(library, PROJECTS, candidate)
    record = {"repo": repo}
    remote = origin(repo) if os.path.exists(os.path.join(repo, ".git")) else None
    if remote:
        record["origin"] = remote
    write(os.path.join(folder, FILE), record)
    os.makedirs(os.path.join(folder, FOLDERS), exist_ok=True)
    return folder, True


def workspace_folder(library: str, name: str) -> str:
    return os.path.join(library, WORKSPACES, slug(name))
