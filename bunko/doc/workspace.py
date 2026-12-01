"""Workspaces and the documents in them: where a document goes, and what's already there."""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
from html import escape, unescape

from .. import registry
from .config import ConfigError, Settings
from .themes import THEME_BLOCK, UNMARKED_BLOCK, Theme, slugify

META = re.compile(r'<meta\s+name="bunko:(\w+)"\s+content="([^"]*)"', re.I)
STYLE_META = re.compile(r'<meta\s+name="bunko:style"\s+content="[^"]*">', re.I)
TITLE = re.compile(r"<title>(.*?)</title>", re.I | re.S)
HEAD_BYTES = 16 * 1024
SKIP_DIRS = {"node_modules", "__pycache__", ".git", "runs", "data"}


def today() -> datetime.date:
    return datetime.date.today()


def folder_name(pattern: str, name: str) -> str:
    try:
        return pattern.format(slug=slugify(name), date=today().strftime("%Y%m%d"), name=name)
    except (KeyError, IndexError, ValueError) as error:
        raise ConfigError(
            f"Bad folder pattern {pattern!r}: use {{slug}}, {{date}}, and {{name}}"
        ) from error


def current(settings: Settings, cwd: str | None = None) -> str | None:
    """The workspace the working folder is in: the top-level folder under the root."""
    here = os.path.realpath(cwd or os.getcwd())
    root = os.path.realpath(settings.root)
    if here == root or os.path.commonpath([root, here]) != root:
        return None
    # Under the root as configured, not its real path, so links and folder scopes see it where the server does.
    return os.path.join(settings.root, os.path.relpath(here, root).split(os.sep)[0])


def resolve(settings: Settings, workspace: str | None, cwd: str | None = None):
    """(path, exists) for a workspace given as a path, a name, or the current folder."""
    if workspace is None:
        path = current(settings, cwd)
        return (path, True) if path else (None, False)
    expanded = os.path.expanduser(workspace)
    if os.sep in workspace or os.path.isdir(expanded):
        path = os.path.abspath(expanded)
        return path, os.path.isdir(path)
    existing = match(settings, workspace)
    if existing:
        return existing, True
    path = os.path.join(settings.root, folder_name(settings.layout()["folder"], workspace))
    return path, os.path.isdir(path)


def match(settings: Settings, name: str) -> str | None:
    """An existing workspace under the root whose folder name is, or ends with, the name's slug."""
    slug = slugify(name)
    try:
        entries = sorted(os.listdir(settings.root), reverse=True)  # newest dated folder first
    except OSError:
        return None
    for entry in entries:
        if entry in (slug, name) or entry.endswith("_" + slug):
            path = os.path.join(settings.root, entry)
            if os.path.isdir(path):
                return path
    return None


def create(settings: Settings, path: str) -> list:
    """Make a workspace from the layout: its folders, and starter files such as README.md."""
    layout = settings.layout()
    os.makedirs(path, exist_ok=True)
    for sub in layout.get("subdirs", []):
        os.makedirs(os.path.join(path, sub), exist_ok=True)
    made = []
    name = os.path.basename(path)
    for relative, template in layout.get("files", {}).items():
        target = os.path.join(path, relative)
        if os.path.exists(target):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as out:
            out.write(template.replace("{name}", name).replace("{date}", today().isoformat()))
        made.append(target)
    return made


def document_path(settings: Settings, workspace: str, kind: str, title: str) -> str:
    pattern = settings.kind(kind).get("file", "{slug}.html")
    name = pattern.format(slug=slugify(title), date=today().strftime("%Y%m%d"), kind=kind)
    return os.path.join(workspace, settings.place(kind), name)


def stem(document: str) -> str:
    return os.path.splitext(os.path.basename(document))[0]


def builder_path(settings: Settings, workspace: str, document: str) -> str:
    """The layout's builders folder, one script per document, named after it."""
    return os.path.join(
        workspace, settings.folder_for("builders"), stem(document).replace("-", "_") + ".py"
    )


def data_path(settings: Settings, workspace: str, document: str) -> str:
    """The folder for one document's images, video, and other files."""
    return os.path.join(workspace, settings.folder_for("data"), stem(document))


def git_commit(folder: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", "-C", folder, "log", "-1", "--format=%h %s"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    dirty = subprocess.run(
        ["git", "-C", folder, "status", "--porcelain"], capture_output=True, text=True, timeout=5
    ).stdout.strip()
    return done.stdout.strip() + (" (with uncommitted changes)" if dirty else "")


def link(path: str) -> str | None:
    found = registry.server_for(path, registry.running())
    if not found:
        return None
    record, rel = found
    if registry.is_hidden(rel) and not record.get("hidden"):
        return None
    return registry.app_url(record["url"], rel)


def new(
    settings: Settings, kind: str, title: str, workspace: str | None = None, cwd: str | None = None
) -> dict:
    """Find or create the workspace and the document file. Never overwrites a document."""
    path, exists = resolve(settings, workspace, cwd)
    if path is None:
        raise ConfigError(
            f"Not inside a workspace. Pass --workspace with a name (a new folder under {settings.root}) or a path."
        )
    settings = Settings(path)  # the scopes that cover the workspace
    definition = settings.kind(kind)
    created = [] if exists else create(settings, path)
    document = document_path(settings, path, kind, title)
    result = {
        "workspace": path,
        "workspace_created": not exists,
        "files_created": created,
        "layout": settings.data["layout"],
        "document": document,
        "existed": os.path.exists(document),
        "kind": kind,
        "audience": definition.get("audience", ""),
        "guidelines": settings.guidelines(kind),
        "theme": definition.get("theme") or settings.data["theme"],
        "data": data_path(settings, path, document),
        "builder": builder_path(settings, path, document) if definition.get("builder") else None,
    }
    if not result["existed"]:
        os.makedirs(os.path.dirname(document), exist_ok=True)
        spec = scaffold(settings, kind, title, path, result["builder"])
        with open(document, "w", encoding="utf-8") as out:
            out.write(Theme(result["theme"], settings).render(spec))
        if result["builder"] and not os.path.exists(result["builder"]):
            write_builder(result["builder"], document, spec, path)
    result["link"] = link(document)
    return result


def scaffold(
    settings: Settings, kind: str, title: str, workspace: str, builder: str | None
) -> dict:
    definition = settings.kind(kind)
    created = today().isoformat()
    name = os.path.basename(workspace)
    return {
        "title": title,
        "kicker": f"{name} · {kind}",
        "summary": "One-paragraph summary.",
        "sections": [
            {"title": section, "body": '<p class="muted">To write.</p>'}
            for section in definition.get("sections", ["Summary"])
        ],
        "meta": {
            "kind": kind,
            "workspace": name,
            "status": "draft",
            "created": created,
            "updated": created,
        },
        "provenance": provenance(workspace, builder, created),
    }


def provenance(workspace: str, builder: str | None, created: str) -> dict:
    facts = {"Created": created, "Workspace": workspace}
    if builder:
        facts["Rebuild with"] = (
            f"python3 {os.path.relpath(builder, workspace)}  (from the workspace folder)"
        )
    commit = git_commit(workspace)
    if commit:
        facts["Code at"] = commit
    return facts


BUILDER = '''#!/usr/bin/env python3
"""Build {document_name} from this workspace's data. Rerun it whenever the data changes."""

import json
import os
import pathlib
import subprocess

HERE = pathlib.Path(os.path.abspath(__file__)).parent  # not resolved: keep the path it was run by, symlinks and all
WORKSPACE = pathlib.Path(os.path.normpath(HERE / {to_workspace}))
DOCUMENT = WORKSPACE / {document}


def sections():
    """Each section: a title and its HTML. Read results from WORKSPACE; make tables, charts, and figures."""
    return {sections}


spec = {{
    "title": {title},
    "kicker": {kicker},
    "summary": "One-paragraph summary.",
    "sections": sections(),
    "meta": {{"kind": {kind}, "workspace": WORKSPACE.name, "status": "draft"}},
    "provenance": {{"Rebuild with": "python3 " + os.path.relpath(os.path.abspath(__file__), WORKSPACE)}},
}}
subprocess.run(["bunko", "doc", "render", "-o", str(DOCUMENT)], input=json.dumps(spec), text=True, check=True)
print(DOCUMENT)
'''


def write_builder(path: str, document: str, spec: dict, workspace: str) -> None:
    """A starter script that renders the document from data, with paths relative to itself."""
    quote = json.dumps  # double-quoted string literals, valid in Python for these values
    rows = "".join(
        f'        {{"title": {quote(section["title"])}, "body": "<p>To write.</p>"}},\n'
        for section in spec["sections"]
    )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as out:
        out.write(
            BUILDER.format(
                document_name=os.path.basename(document),
                to_workspace=quote(
                    os.path.relpath(workspace, os.path.dirname(path)).replace(os.sep, "/")
                ),
                document=quote(os.path.relpath(document, workspace).replace(os.sep, "/")),
                sections="[\n" + rows + "    ]",
                title=quote(spec["title"]),
                kicker=quote(spec["kicker"]),
                kind=quote(spec["meta"]["kind"]),
            )
        )
    os.chmod(path, 0o755)


def documents(settings: Settings, workspace: str) -> list:
    """The Bunko documents in a workspace (pages carrying bunko: meta tags), newest first."""
    found = []
    for folder, dirs, files in os.walk(workspace):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not name.startswith(".")]
        for name in files:
            if not name.endswith((".html", ".htm")):
                continue
            path = os.path.join(folder, name)
            info = read_meta(path)
            if info:
                found.append(info)
    found.sort(key=lambda item: item.get("updated") or item.get("created") or "", reverse=True)
    return found


def read_meta(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            head = handle.read(HEAD_BYTES)
    except OSError:
        return None
    meta = {key.lower(): unescape(value) for key, value in META.findall(head)}
    if "kind" not in meta:
        return None
    title = TITLE.search(head)
    return {"path": path, "title": unescape(title.group(1).strip()) if title else "", **meta}


def restyle(settings: Settings, path: str, write: bool = True, style: str | None = None) -> dict:
    """Replace a document's inlined script and stylesheet with the current version of its theme and style.

    The theme is the one the document records, else its kind's, else the configured one. The style is `style` when
    given (switching a document's colors and fonts needs no re-render), else the one it records, else the configured
    one. Only the theme's block of the page changes; the content, and any <style> of the document's own, stay as they
    are.
    """
    with open(path, encoding="utf-8") as handle:
        page = handle.read()
    meta = read_meta(path) or {}
    kind = settings.data.get("kinds", {}).get(meta.get("kind")) or {}
    name = meta.get("theme") or kind.get("theme") or settings.data["theme"]
    look = style or meta.get("style") or settings.data["style"]
    block = Theme(name, settings).head(look)
    found = THEME_BLOCK.search(page) or UNMARKED_BLOCK.search(page)
    if not found:
        raise ConfigError(f"Can't find the theme's script and stylesheet in {path}")
    recorded = ""  # record what's missing, so the next restyle doesn't have to guess
    if "theme" not in meta:
        recorded += f'<meta name="bunko:theme" content="{escape(name)}">\n'
    if "style" not in meta:
        recorded += f'<meta name="bunko:style" content="{escape(look)}">\n'
    updated = page[: found.start()] + recorded + block + page[found.end() :]
    if "style" in meta and look != meta["style"]:
        updated = STYLE_META.sub(
            f'<meta name="bunko:style" content="{escape(look)}">', updated, count=1
        )
    changed = updated != page
    if changed and write:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(updated)
    return {"file": os.path.abspath(path), "theme": name, "style": look, "changed": changed}
