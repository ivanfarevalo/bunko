"""Running servers, so `bunko link` can find the one that serves a path.

Each server writes a small JSON record when it starts and removes it when it
stops. A record whose process is gone, or whose port no longer answers, is
stale and gets cleaned up the next time anyone looks.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import time
from urllib.parse import quote, urlencode

from .storage import runtime_dir, write_private


def _folder() -> str:
    return os.path.join(runtime_dir(), "servers")


def _record_path(pid: int) -> str:
    return os.path.join(_folder(), f"{pid}.json")


def register(
    workspaces: list,
    show_hidden: bool,
    bind: str,
    port: int,
    url: str,
    server: str = "default",
    library=(),
) -> str:
    """Record this process's server and its workspaces ([(name, folder), ...]), and the library folders it shows
    (the same shape), and return the record's path."""
    path = _record_path(os.getpid())
    record = {
        "pid": os.getpid(),
        "server": server,
        "root": workspaces[0][1],  # read by Bunko before 0.6, which serves one folder
        "workspaces": [{"name": name, "root": root} for name, root in workspaces],
        "library": [{"name": name, "root": root} for name, root in library],
        "hidden": show_hidden,
        "bind": bind,
        "port": port,
        "url": url,
        "started": round(time.time()),
    }
    write_private(path, json.dumps(record, indent=1))
    return path


def unregister(path: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(path)


def running() -> list:
    """Records of the servers that are up right now, removing stale ones."""
    folder = _folder()
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    found = []
    for name in names:
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path) as handle:
                record = json.load(handle)
            alive = _alive(record)
        except (OSError, ValueError, KeyError, TypeError):
            alive = False
        if alive:
            found.append(record)
        else:
            unregister(path)
    return found


def server_named(given: str | None = None) -> str | None:
    """The server a link should come from: --server, else $BUNKO_SERVER; None for whichever serves the path."""
    name = (given or os.environ.get("BUNKO_SERVER") or "").strip().lower()
    return name or None


def running_named(name: str | None) -> list:
    """The running servers with that name (all of them for None). Records from before 0.6 have no name: the
    default server's."""
    records = running()
    if name is None:
        return records
    return [record for record in records if record.get("server", "default") == name]


def _alive(record: dict) -> bool:
    try:
        os.kill(int(record["pid"]), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass  # someone else's process with that id: the port check decides
    # A process id can be reused after a crash; a listening port confirms it.
    host = record["bind"]
    if host in ("0.0.0.0", ""):
        host = "127.0.0.1"
    elif host == "::":
        host = "::1"
    try:
        with socket.create_connection((host, int(record["port"])), timeout=0.5):
            return True
    except OSError:
        return False


LINK_DEPTH = 2  # how many folder levels of a served root to search for symlinked folders


def server_for(path: str, records: list):
    """(record, path relative to its root) for the server that serves path, or None.

    A path inside a served root wins, the innermost root first. Otherwise a path can be reached through a symlinked
    folder near the top of a served root, as when ~/work/experiments links to a data drive.
    """
    return _inside(path, records) or _through_link(os.path.realpath(path), records)


def _served(records: list):
    """(record, workspace name or None, folder) for every folder the running servers serve."""
    for record in records:
        listed = record.get("workspaces")
        if listed:
            for workspace in listed + record.get("library", []):
                yield record, workspace["name"], workspace["root"]
        else:  # a server from before workspaces
            yield record, None, record["root"]


def _joined(name, rel: str) -> str:
    return rel if name is None else name if not rel else f"{name}/{rel}"


def _inside(path: str, records: list):
    best = None
    for candidate in {os.path.abspath(path), os.path.realpath(path)}:
        for record, name, root in _served(records):
            try:
                inside = os.path.commonpath([root, candidate]) == root
            except ValueError:
                continue  # different drives on Windows
            if inside and (best is None or len(root) > best[2]):
                rel = os.path.relpath(candidate, root)
                best = (
                    record,
                    _joined(name, "" if rel == "." else rel.replace(os.sep, "/")),
                    len(root),
                )
    return best[:2] if best else None


def _through_link(real: str, records: list):
    for record, name, root in _served(records):
        for link, target in linked_folders(root):
            try:
                inside = os.path.commonpath([target, real]) == target
            except ValueError:
                continue
            if inside:
                rest = os.path.relpath(real, target)
                rel = link if rest == "." else link + "/" + rest.replace(os.sep, "/")
                return record, _joined(name, rel)
    return None


def linked_folders(root: str, depth: int = LINK_DEPTH):
    """(path relative to root, real target) for each symlinked folder in root's top levels, skipping dot-folders."""
    level = [("", root)]
    for _ in range(depth):
        deeper = []
        for rel, folder in level:
            try:
                entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
            except OSError:
                continue
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                sub = rel + "/" + entry.name if rel else entry.name
                try:
                    if entry.is_symlink():
                        if entry.is_dir():
                            yield sub, os.path.realpath(entry.path)
                    elif entry.is_dir():
                        deeper.append((sub, entry.path))
                except OSError:
                    continue
        level = deeper


def is_hidden(rel: str) -> bool:
    return any(part.startswith(".") for part in rel.split("/") if part)


def app_url(base: str, rel: str, line: int | None = None) -> str:
    """The app's URL for a path: base/#/encoded/path, with ?line= for text files."""
    hash_path = "/".join(quote(part, safe="") for part in rel.split("/") if part)
    url = base.rstrip("/") + "/#/" + hash_path
    if line:
        url += "?" + urlencode({"line": line})
    return url


def public_url(bind: str, port: int, mode: str) -> str:
    """The base URL people use to reach a server, as well as bunko can tell."""
    if mode == "tailscale":
        name = _tailscale_name()
        if name:
            # docs/security.md serves HTTPS on the same port number.
            return f"https://{name}:{port}/"
    if bind in ("0.0.0.0", "::"):
        return f"http://{socket.gethostname()}:{port}/"
    if bind in ("127.0.0.1", "::1", "localhost"):
        return f"http://localhost:{port}/"
    host = f"[{bind}]" if ":" in bind else bind
    return f"http://{host}:{port}/"


def _tailscale_name() -> str | None:
    try:
        done = subprocess.run(
            ["tailscale", "status", "--json"], capture_output=True, timeout=3, check=True
        )
        name = json.loads(done.stdout)["Self"]["DNSName"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    return name.rstrip(".") or None
