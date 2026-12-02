"""A server's saved workspaces: the folders it serves, kept between runs.

`bunko FOLDER` adds a folder here, and a running server watches the file and picks up the change, so adding needs
no network control channel: only the user who owns the file (written 0600) can change what their server serves.
The default server's list is ~/.config/bunko/workspaces.json; a named one's is ~/.config/bunko/servers/NAME.json.
"""

from __future__ import annotations

import json
import os
import re

from .paths import workspace_name
from .storage import config_dir, write_private

DEFAULT = "default"
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


class SavedError(ValueError):
    """A request about saved workspaces that can't be done, with a message for the user."""


def server_name(given: str | None = None) -> str:
    """The server a command is about: --server, else $BUNKO_SERVER, else the default one."""
    name = (given or os.environ.get("BUNKO_SERVER") or DEFAULT).strip().lower()
    if not NAME.fullmatch(name):
        raise SavedError(f"Server names are letters, digits, - and _: not {name!r}")
    return name


def list_path(server: str) -> str:
    if server == DEFAULT:
        return os.path.join(config_dir(), "workspaces.json")
    return os.path.join(config_dir(), "servers", server + ".json")


def load(server: str) -> list:
    """The saved workspaces, in order: [{"name", "root", "temp"?}]."""
    try:
        with open(list_path(server)) as handle:
            data = json.load(handle)
        entries = data.get("workspaces", []) if isinstance(data, dict) else []
    except (OSError, ValueError):
        return []
    return [
        entry
        for entry in entries
        if isinstance(entry, dict) and entry.get("name") and entry.get("root")
    ]


def save(server: str, entries: list) -> None:
    write_private(list_path(server), json.dumps({"workspaces": entries}, indent=1) + "\n")


def _same_folder(a: str, b: str) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


def add(server: str, folders: list, temp: bool = False, name: str | None = None) -> list:
    """Add folders (kept as given, absolute, so a symlinked path stays the one people use) and return their
    entries; a folder already saved keeps its entry. temp: served until the server stops, then dropped."""
    entries = load(server)
    added = []
    for given in folders:
        folder = os.path.abspath(os.path.expanduser(given))
        if not os.path.isdir(folder):
            raise SavedError(f"Not a folder: {folder}")
        existing = next((entry for entry in entries if _same_folder(entry["root"], folder)), None)
        if existing:
            if not temp and existing.get("temp"):
                existing.pop("temp")  # serving it for good now
            added.append(existing)
            continue
        taken = [entry["name"] for entry in entries]
        chosen = name if name and len(folders) == 1 else workspace_name(folder, taken)
        if chosen in taken or not chosen or chosen.startswith("__") or "/" in chosen:
            raise SavedError(f"Choose another name: {chosen!r} is taken or can't be used")
        entry = {"name": chosen, "root": folder}
        if temp:
            entry["temp"] = True
        entries.append(entry)
        added.append(entry)
    save(server, entries)
    return added


def remove(server: str, which: str) -> dict:
    """Stop serving a workspace, given by name or folder, and return its entry. Nothing on disk changes."""
    entries = load(server)
    match = next(
        (
            entry
            for entry in entries
            if entry["name"] == which
            or (os.path.isdir(which) and _same_folder(entry["root"], which))
        ),
        None,
    )
    if match is None:
        known = ", ".join(entry["name"] for entry in entries) or "none"
        raise SavedError(f"No workspace {which!r}. Workspaces: {known}")
    if len(entries) == 1:
        raise SavedError("That's the only workspace; stop the server instead")
    entries.remove(match)
    save(server, entries)
    return match


def drop_temp(server: str) -> None:
    """Forget the workspaces added with --temp, when the server they were for stops."""
    entries = load(server)
    kept = [entry for entry in entries if not entry.get("temp")]
    if len(kept) != len(entries):
        save(server, kept)
