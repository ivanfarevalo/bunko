"""The library: one folder, outside every git repository, holding a person's Bunko documents.

    <library>/projects/<name>/    a project's documents, notes, and experiments, and its bunko.json
    <library>/workspaces/<name>/  a workspace's own documents, and its bunko.json

A project is usually a git repository; its bunko.json records which one ("repo", the main checkout, and "origin",
its remote), so every checkout and worktree of it finds the same folder, and nothing is written into the repository.
A workspace is a name and a list: the projects whose bunko.json names it (a project is in one workspace at most), and
other folders, in its own bunko.json.
"""

from __future__ import annotations

import json
import os
import re
import subprocess

FILE = "bunko.json"
PROJECTS = "projects"
WORKSPACES = "workspaces"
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
        for listed in record.get("folders", []):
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
    return folder, True


def workspace_folder(library: str, name: str) -> str:
    return os.path.join(library, WORKSPACES, slug(name))
