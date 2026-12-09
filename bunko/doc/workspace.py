"""Where a document goes, and what's already there.

Documents belong to the closest experiment or project to the working folder:
- a project is usually a git repository; its documents live in its folder in the library (see library.py), the
  same folder from every checkout and worktree of it, and the repository itself is never written to;
- an experiment is a folder in an experiments folder (the "experiments" setting), such as a dated study.
Whichever is closer wins, so an experiment in a project's experiments folder gets the experiment's documents.
A workspace's own documents (about several of its projects) live in its folder in the library.
"""

from __future__ import annotations

import datetime
import difflib
import json
import os
import re
import shutil
import subprocess
from html import escape, unescape

from .. import registry
from . import library
from .config import ConfigError, Settings, in_main_checkout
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


def _inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([folder, path]) == folder
    except ValueError:  # different drives on Windows
        return False


def experiment_of(settings: Settings, path: str) -> str | None:
    """The experiment a path is in: its top folder in the experiments folder, kept under the folder as configured
    (not its real path), so links and scopes see it where the server does."""
    experiments = settings.experiments
    if not experiments:
        return None
    here, real = os.path.realpath(path), os.path.realpath(experiments)
    if here == real or not _inside(here, real):
        return None
    return os.path.join(experiments, os.path.relpath(here, real).split(os.sep)[0])


def current(cwd: str | None = None):
    """(folder, "experiment", "project", or "workspace") for the closest one to the working folder, or None. A
    project counts from anywhere in its repository (any checkout) or its library folder."""
    settings = Settings(cwd)
    here = os.path.realpath(in_main_checkout(settings.start))
    found = []
    if settings.project:
        inside = _inside(os.path.abspath(settings.start), settings.project)
        found.append(
            (settings.project, "project", settings.project if inside else settings.repo or "")
        )
    elif settings.workspace and settings.library and _inside(settings.start, settings.workspace):
        found.append((workspace_home(settings.workspace), "workspace", settings.workspace))
    experiment = experiment_of(settings, settings.start)
    if experiment:
        found.append((experiment, "experiment", experiment))
    found = [
        item for item in found if item[2] and _inside(here, os.path.realpath(item[2]))
    ] or found
    if not found:
        return None
    best = max(found, key=lambda item: len(os.path.realpath(item[2])))
    return best[0], best[1]


def resolve(
    settings: Settings,
    experiment: str | None = None,
    folder: str | None = None,
    cwd=None,
    workspace: str | None = None,
    record: bool = False,
):
    """(path, exists, "experiment", "project", or "workspace") for a named experiment or workspace, a folder given
    by path, or the closest one to the working folder; (None, False, None) when there's none. With record, a git
    repository that isn't a project yet is recorded as one, so its documents have a home."""
    if workspace is not None:
        if not settings.library:
            raise ConfigError(settings.library_problem or "No library.")
        path = library.workspace_folder(settings.library, workspace)
        if not os.path.isfile(os.path.join(path, library.FILE)):
            raise ConfigError(
                f"No workspace named {workspace!r}. Start one with `bunko doc workspace new {workspace}`."
            )
        return workspace_home(path), True, "workspace"
    if folder is not None:
        path = os.path.abspath(os.path.expanduser(folder))
        if settings.library:
            inside = library.in_library(settings.library, path, library.PROJECTS)
            if inside and inside == path:
                return path, True, "project"
            inside = library.in_library(settings.library, path, library.WORKSPACES)
            if inside and path in (inside, workspace_home(inside)):
                return workspace_home(inside), True, "workspace"
        return path, os.path.isdir(path), "experiment"
    if experiment is not None:
        if os.sep in experiment or os.path.isdir(os.path.expanduser(experiment)):
            return resolve(settings, folder=experiment)
        if not settings.experiments:
            raise ConfigError(
                "No experiments folder is set here. Ask the user where experiments should go (`bunko doc where` "
                "suggests one), then save it: `bunko doc config set experiments FOLDER --scope project`."
            )
        existing = match(settings, experiment)
        if existing:
            return existing, True, "experiment"
        layout = settings.layout(settings.data["experiment_layout"])
        path = os.path.join(settings.experiments, folder_name(layout["folder"], experiment))
        return path, os.path.isdir(path), "experiment"
    found = current(cwd)
    if found:
        return found[0], True, found[1]
    repo = git_root(cwd or os.getcwd())
    if record and repo and settings.library:
        path, _ = library.add_project(settings.library, repo)
        return path, False, "project"
    return None, False, None


def workspace_home(folder: str) -> str:
    """Where a workspace's documents go: its folders/ directory, which the sidebar shows under the workspace."""
    return os.path.join(folder, library.FOLDERS)


def match(settings: Settings, name: str) -> str | None:
    """An existing experiment whose folder name is, or ends with, the name's slug."""
    slug = slugify(name)
    try:
        entries = sorted(
            os.listdir(settings.experiments), reverse=True
        )  # newest dated folder first
    except (OSError, TypeError):
        return None
    for entry in entries:
        if entry in (slug, name) or entry.endswith("_" + slug):
            path = os.path.join(settings.experiments, entry)
            if os.path.isdir(path):
                return path
    return None


def git_root(path: str) -> str | None:
    """The top folder of the git repository holding path, if any."""
    try:
        done = subprocess.run(
            ["git", "-C", path, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    top = done.stdout.strip()
    if done.returncode != 0 or not top:
        return None
    return os.path.realpath(
        in_main_checkout(top)
    )  # a worktree's main checkout: one project for all


def where(folder: str) -> dict:
    """What Bunko knows about the work in a folder: its project (or that it's new), workspace, and experiments.

    ask_workspace: the project hasn't been asked which workspace it belongs to (an answer of none is kept too).
    suggested_experiments: where experiments would go, when none is set for this project or workspace.
    """
    folder = os.path.abspath(os.path.expanduser(folder))
    settings = Settings(folder)
    repo = git_root(folder)
    project = settings.project
    if not project and repo and settings.library:
        project = library.find(
            settings.library, repo
        )  # a repository that moved is found by its remote
        if project:
            settings = Settings(folder)
    found = current(folder)
    record = library.read(os.path.join(project, library.FILE)) if project else {}
    names = (
        [name for name, _folder, _record in library.workspaces(settings.library)]
        if settings.library
        else []
    )
    own = settings.project or settings.workspace
    return {
        "folder": folder,
        "in": found[1] if found else ("project" if repo else None),
        "at": found[0] if found else None,
        "repo": repo,
        "project": project,
        "new_project": bool(repo and not project),
        "library": settings.library,
        "library_problem": settings.library_problem,
        "workspace": os.path.basename(settings.workspace) if settings.workspace else None,
        "ask_workspace": bool(project or repo) and "workspace" not in record,
        "workspaces": names,
        "experiments": settings.experiments,
        "suggested_experiments": None
        if settings.experiments or not own
        else os.path.join(own, "experiments"),
        "personal_settings": bool(settings.user),
        "scopes": [path for path, _ in settings.scopes],
    }


KEPT = re.compile(r'<meta\s+name="bunko:kept-from"\s+content="([^"]*)"\s*/?>\n?', re.I)


def _with_source(text: str, source: str) -> str:
    """A kept copy's page, recording the library document it came from."""
    tag = f'<meta name="bunko:kept-from" content="{escape(source)}">\n'
    text = KEPT.sub("", text)
    head = re.search(r"<head[^>]*>\n?", text, re.I)
    at = head.end() if head else 0
    return text[:at] + tag + text[at:]


def kept_from(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            found = KEPT.search(handle.read(HEAD_BYTES))
    except OSError:
        return None
    return unescape(found.group(1)) if found else None


def keep(path: str, to: str, cwd: str | None = None) -> dict:
    """Copy a document (with its data folder) or a folder from the library into the project's repository, where git
    tracks it like code. From a worktree it goes into that worktree, to be committed with its work. A kept page
    records where it came from, so keeping it again refreshes the copy; anything else already there is left
    alone."""
    source = os.path.abspath(os.path.expanduser(path))
    if not os.path.exists(source):
        raise ConfigError(f"No such file or folder: {source}")
    settings = Settings(os.path.dirname(source) if os.path.isfile(source) else source)
    if not settings.repo:
        raise ConfigError(
            f"{source} isn't in a project's folder in the library, so there's no repository to keep it in."
        )
    checkout = settings.repo
    top = library.repository_of(cwd or os.getcwd())
    if top and os.path.realpath(in_main_checkout(top)) == os.path.realpath(settings.repo):
        checkout = top  # the session's own checkout, a worktree say
    target = to if os.path.isabs(to) else os.path.join(checkout, to)
    dest = os.path.join(target, os.path.basename(source.rstrip(os.sep)))
    page = os.path.isfile(source) and source.endswith((".html", ".htm"))
    refresh = os.path.exists(dest)
    if refresh and not (page and kept_from(dest) == source):
        raise ConfigError(f"Already there, and not a copy of {source}: left as it is: {dest}")
    os.makedirs(target, exist_ok=True)
    result = {"kept": [dest], "checkout": checkout, "refreshed": refresh}
    if os.path.isdir(source):
        shutil.copytree(source, dest)
        return result
    if not page:
        shutil.copy2(source, dest)
        return result
    with open(source, encoding="utf-8") as handle:
        text = _with_source(handle.read(), source)
    before = ""
    if refresh:
        with open(dest, encoding="utf-8") as handle:
            before = handle.read()
        diff = list(difflib.unified_diff(before.splitlines(), text.splitlines(), lineterm="", n=0))
        result["changed"] = text != before
        result["lines_added"] = sum(
            1 for line in diff if line.startswith("+") and not line.startswith("+++")
        )
        result["lines_removed"] = sum(
            1 for line in diff if line.startswith("-") and not line.startswith("---")
        )
    if text != before:
        with open(dest, "w", encoding="utf-8") as out:
            out.write(text)
    files = data_path(at(settings.project, "project"), settings.project, source)
    if os.path.isdir(files):  # its images and data, linked relatively from beside it
        beside = os.path.join(target, "data", stem(source))
        shutil.copytree(files, beside, dirs_exist_ok=True)
        result["kept"].append(beside)
    return result


def at(path: str, what: str) -> Settings:
    """The settings for documents in an experiment or project, with the layout that kind of folder uses."""
    settings = Settings(path)
    settings.layout_name = settings.data["experiment_layout" if what == "experiment" else "layout"]
    return settings


def create(settings: Settings, path: str) -> list:
    """Make a new experiment (or folder) from its layout: its folders, and starter files such as README.md."""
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


def document_path(settings: Settings, folder: str, kind: str, title: str) -> str:
    pattern = settings.kind(kind).get("file", "{slug}.html")
    name = pattern.format(slug=slugify(title), date=today().strftime("%Y%m%d"), kind=kind)
    return os.path.join(folder, settings.place(kind), name)


def stem(document: str) -> str:
    return os.path.splitext(os.path.basename(document))[0]


def builder_path(settings: Settings, folder: str, document: str) -> str:
    """The layout's builders folder, one script per document, named after it."""
    return os.path.join(
        folder, settings.folder_for("builders"), stem(document).replace("-", "_") + ".py"
    )


def data_path(settings: Settings, folder: str, document: str) -> str:
    """The folder for one document's images, video, and other files."""
    return os.path.join(folder, settings.folder_for("data"), stem(document))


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
    """The document's address in the running Bunko that serves it: the one $BUNKO_SERVER names, if set."""
    found = registry.server_for(path, registry.running_named(registry.server_named()))
    if not found:
        return None
    record, rel = found
    if registry.is_hidden(rel) and not record.get("hidden"):
        return None
    return registry.app_url(record["url"], rel)


def new(
    settings: Settings,
    kind: str,
    title: str,
    experiment: str | None = None,
    folder: str | None = None,
    cwd: str | None = None,
    workspace: str | None = None,
) -> dict:
    """Find or create the experiment (or find the project or workspace) and the document file. A repository that
    isn't a project yet is recorded as one. Never overwrites a document."""
    path, exists, what = resolve(settings, experiment, folder, cwd, workspace, record=True)
    if path is None:
        where = settings.experiments
        raise ConfigError(
            "Not in a project or an experiment. "
            + (f"Pass --experiment NAME to find or start one in {where}, " if where else "")
            + "pass --in FOLDER or --workspace NAME, or record this folder as a project with `bunko doc project`."
            + (f" {settings.library_problem}" if settings.library_problem else "")
        )
    settings = at(path, what)
    definition = settings.kind(kind)
    created = [] if exists and what != "project" else create(settings, path)
    document = document_path(settings, path, kind, title)
    record = library.read(os.path.join(path, library.FILE)) if what == "project" else {}
    result = {
        "in": what,
        "folder": path,
        "created": not exists,
        "files_created": created,
        "layout": settings.layout_name,
        "document": document,
        "existed": os.path.exists(document),
        "kind": kind,
        "audience": definition.get("audience", ""),
        "guidelines": settings.guidelines(kind),
        "theme": definition.get("theme") or settings.data["theme"],
        "data": data_path(settings, path, document),
        "builder": builder_path(settings, path, document) if definition.get("builder") else None,
    }
    if what == "project":
        result["repo"] = record.get("repo")
        result["new_project"] = not exists
        result["ask_workspace"] = "workspace" not in record
    if not result["existed"]:
        os.makedirs(os.path.dirname(document), exist_ok=True)
        code = settings.repo if what == "project" else path
        spec = scaffold(settings, kind, title, path, result["builder"], code)
        with open(document, "w", encoding="utf-8") as out:
            out.write(Theme(result["theme"], settings).render(spec))
        if result["builder"] and not os.path.exists(result["builder"]):
            write_builder(result["builder"], document, spec, path)
    result["link"] = link(document)
    return result


def scaffold(
    settings: Settings,
    kind: str,
    title: str,
    folder: str,
    builder: str | None,
    code: str | None = None,
) -> dict:
    definition = settings.kind(kind)
    created = today().isoformat()
    name = os.path.basename(folder)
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
            "folder": name,
            "status": "draft",
            "created": created,
            "updated": created,
        },
        "provenance": provenance(folder, builder, created, code),
    }


def provenance(folder: str, builder: str | None, created: str, code: str | None = None) -> dict:
    facts = {"Created": created, "Folder": folder}
    if code and code != folder:
        facts["Repository"] = code
    if builder:
        facts["Rebuild with"] = f"python3 {os.path.relpath(builder, folder)}  (from that folder)"
    commit = git_commit(code or folder)
    if commit:
        facts["Code at"] = commit
    return facts


BUILDER = '''#!/usr/bin/env python3
"""Build {document_name} from this folder's data. Rerun it whenever the data changes."""

import json
import os
import pathlib
import subprocess

HERE = pathlib.Path(os.path.abspath(__file__)).parent  # not resolved: keep the path it was run by, symlinks and all
FOLDER = pathlib.Path(os.path.normpath(HERE / {to_folder}))
DOCUMENT = FOLDER / {document}


def sections():
    """Each section: a title and its HTML. Read results from FOLDER; make tables, charts, and figures."""
    return {sections}


spec = {{
    "title": {title},
    "kicker": {kicker},
    "summary": "One-paragraph summary.",
    "sections": sections(),
    "meta": {{"kind": {kind}, "folder": FOLDER.name, "status": "draft"}},
    "provenance": {{"Rebuild with": "python3 " + os.path.relpath(os.path.abspath(__file__), FOLDER)}},
}}
subprocess.run(["bunko", "doc", "render", "-o", str(DOCUMENT)], input=json.dumps(spec), text=True, check=True)
print(DOCUMENT)
'''


def write_builder(path: str, document: str, spec: dict, folder: str) -> None:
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
                to_folder=quote(
                    os.path.relpath(folder, os.path.dirname(path)).replace(os.sep, "/")
                ),
                document=quote(os.path.relpath(document, folder).replace(os.sep, "/")),
                sections="[\n" + rows + "    ]",
                title=quote(spec["title"]),
                kicker=quote(spec["kicker"]),
                kind=quote(spec["meta"]["kind"]),
            )
        )
    os.chmod(path, 0o755)


def documents(settings: Settings, folder: str) -> list:
    """The Bunko documents in a project or experiment (pages carrying bunko: meta tags), newest first."""
    found = []
    for here, dirs, files in os.walk(folder):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not name.startswith(".")]
        for name in files:
            if not name.endswith((".html", ".htm")):
                continue
            path = os.path.join(here, name)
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
    if "workspace" in meta:  # its name before 0.5
        meta.setdefault("folder", meta.pop("workspace"))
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
