"""Where a document goes, and what's already there.

Documents belong to the closest experiment or project above the working folder, found the way git finds a repo:
- a project is a folder marked as one ("project": true in its .bunko/doc.json), such as a repo;
- an experiment is a folder in an experiments folder (the "experiments" setting), such as a dated study.
Whichever is closer wins, so an experiment inside a project's experiments folder gets the experiment's documents.
"""

from __future__ import annotations

import datetime
import filecmp
import json
import os
import re
import shutil
import subprocess
from html import escape, unescape

from .. import registry
from .config import PROJECT_DIR, ConfigError, Settings, in_main_checkout, in_worktree, worktree_of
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
    """(folder, "experiment" or "project") for the closest one at or above the working folder, or None."""
    settings = Settings(cwd)
    found = []
    if settings.project:
        found.append((settings.project, "project"))
    experiment = experiment_of(settings, settings.start)
    if experiment:
        found.append((experiment, "experiment"))
    return max(found, key=lambda item: len(os.path.realpath(item[0]))) if found else None


def resolve(settings: Settings, experiment: str | None = None, folder: str | None = None, cwd=None):
    """(path, exists, "experiment" or "project") for a named experiment, a folder given by path, or the closest
    one to the working folder; (None, False, None) when there's none."""
    if folder is not None:
        path = os.path.abspath(os.path.expanduser(folder))
        marked = Settings(path).project
        if marked and os.path.realpath(marked) == os.path.realpath(path):
            return path, True, "project"
        return path, os.path.isdir(path), "experiment"
    if experiment is not None:
        if os.sep in experiment or os.path.isdir(os.path.expanduser(experiment)):
            return resolve(settings, folder=experiment)
        if not settings.experiments:
            raise ConfigError(
                "No experiments folder is set. Set one with `bunko doc config set experiments FOLDER`, "
                "or work in a project (`bunko doc project`)."
            )
        existing = match(settings, experiment)
        if existing:
            return existing, True, "experiment"
        layout = settings.layout(settings.data["experiment_layout"])
        path = os.path.join(settings.experiments, folder_name(layout["folder"], experiment))
        return path, os.path.isdir(path), "experiment"
    found = current(cwd)
    return (found[0], True, found[1]) if found else (None, False, None)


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


PLACES = (
    "docs",
    "doc",
    "wiki",
    "notes",
    "reports",
    "report",
    "experiments",
    "results",
    "specs",
    "papers",
)
GUIDES = ("README.md", "README.rst", "README", "CONTRIBUTING.md", "AGENTS.md", "CLAUDE.md")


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
    return (
        in_main_checkout(top) if done.returncode == 0 and top else None
    )  # a worktree's main checkout


def where(folder: str) -> dict:
    """What Bunko knows about a place, for deciding whether it needs setting up.

    how: what gives documents for work here a home:
    - "project" or "experiment": the folder is inside one, and that's settled;
    - "workspace": a folder scope above sets an experiments folder for everything under it, as a folder of many
      repos can. A repo there may want its own setup, so this counts as settled only once the user chose to keep
      it for that place (`bunko doc follow`).
    An experiments folder set only in the user's own settings covers what's inside it, not every repo.
    covered: settled, so there's nothing to ask.
    """
    folder = os.path.abspath(os.path.expanduser(folder))
    settings = Settings(folder)
    found = current(folder)
    how = found[1] if found else None
    source = settings.sources.get("experiments", "")
    above = None
    if (
        how is None
        and settings.experiments
        and os.path.basename(os.path.dirname(source)) == PROJECT_DIR
    ):
        how = "workspace"
        above = os.path.dirname(os.path.dirname(source))
    repo = git_root(folder)
    base = repo or folder
    followed = [os.path.abspath(path) for path in settings.user.get("follow", [])]
    covered = how in ("project", "experiment") or (how == "workspace" and base in followed)
    return {
        "folder": folder,
        "covered": covered,
        "how": how,
        "above": above,
        "at": found[0] if found else None,
        "home": settings.home if how == "project" else None,
        "experiments": settings.experiments,
        "repo": repo,
        "suggested_project": base,
        "existing": [name for name in PLACES if os.path.isdir(os.path.join(base, name))],
        "guides": [name for name in GUIDES if os.path.isfile(os.path.join(base, name))],
        "personal_settings": bool(settings.user),
        "scopes": [path for path, _ in settings.scopes],
    }


def ignore_itself(folder: str) -> None:
    """Make a folder git ignores entirely, without touching the repository's own .gitignore."""
    os.makedirs(folder, exist_ok=True)
    marker = os.path.join(folder, ".gitignore")
    if not os.path.exists(marker):
        with open(marker, "w", encoding="utf-8") as out:
            out.write("# Bunko's folder: kept out of git. Delete this file to track it.\n*\n")


def keep(path: str, to: str, project: str | None = None) -> dict:
    """Copy a document (with its files) or a folder from Bunko's folder into the repository, where git sees it.
    From a worktree, it goes into the worktree, to be committed with the rest of its work. Nothing is moved or
    overwritten."""
    path = os.path.abspath(path)
    source = path if os.path.exists(path) else in_main_checkout(path)
    if not os.path.exists(source):
        raise ConfigError(f"No such file or folder: {path}")
    root = project or Settings(os.path.dirname(source)).project or git_root(source)
    if not root:
        raise ConfigError("Not in a project: pass --project FOLDER")
    pair = worktree_of(path) or worktree_of(os.getcwd())
    if pair and os.path.realpath(root) == os.path.realpath(pair[1]):
        root = pair[0]
    target = to if os.path.isabs(to) else os.path.join(root, to)
    dest = os.path.join(target, os.path.basename(source.rstrip(os.sep)))
    if os.path.exists(dest):
        raise ConfigError(f"Already there, left as it is: {dest}")
    copied = [dest]
    os.makedirs(target, exist_ok=True)
    if os.path.isdir(source):
        shutil.copytree(source, dest)
    else:
        shutil.copy2(source, dest)
        files = os.path.join(
            os.path.dirname(source), "data", stem(source)
        )  # its images and data, linked relatively
        if source.endswith((".html", ".htm")) and os.path.isdir(files):
            beside = os.path.join(target, "data", stem(source))
            if not os.path.exists(beside):
                shutil.copytree(files, beside)
                copied.append(beside)
    return {"kept": copied, "project": root}


def document_files(document: str) -> list:
    """A document's own data folder and builder script, wherever its layout puts them."""
    found = current(os.path.dirname(document))
    if not found:
        return []
    folder, what = found
    settings = at(folder, what)
    base = (settings.home if what == "project" else None) or folder
    return [data_path(settings, base, document), builder_path(settings, base, document)]


def _copy(source: str, dest: str, report: dict) -> None:
    """Copy one file if it changed. A destination changed since the source was copied from it is left alone."""
    if os.path.exists(dest):
        if filecmp.cmp(source, dest, shallow=False):
            report["unchanged"] += 1
            return
        if os.path.getmtime(dest) > os.path.getmtime(source):
            report["conflicts"].append(dest)
            return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy2(source, dest)
    report["saved"].append(dest)


def save(paths: list) -> dict:
    """Copy documents (with their data folders and builders) or folders an agent made in its worktree's Bunko
    folder to the same place in the main checkout. Only what changed is copied, nothing is deleted, and
    nothing else in the main checkout is touched. Outside a worktree there's nothing to do."""
    report = {"saved": [], "unchanged": 0, "conflicts": [], "not_in_a_worktree": []}
    for given in paths:
        path = os.path.abspath(os.path.expanduser(given))
        pair = worktree_of(path)
        if not pair:
            report["not_in_a_worktree"].append(path)
            continue
        main = in_main_checkout(path)
        settings = Settings(os.path.dirname(main))
        allowed = [folder for folder in (settings.home, settings.experiments) if folder]
        if not any(_inside(main, folder) for folder in allowed):
            raise ConfigError(
                f"{path} isn't in a Bunko folder or experiments folder; to put it in the repo, commit it in the "
                "worktree, or use bunko doc keep."
            )
        if not os.path.exists(path):
            raise ConfigError(f"No such file or folder: {path}")
        items = [(path, main)]
        if os.path.isfile(path) and path.endswith((".html", ".htm")):
            for extra in document_files(main):
                copy = in_worktree(extra, pair)
                if copy and os.path.exists(copy):
                    items.append((copy, extra))
        for source, dest in items:
            if os.path.isdir(source):
                for top, _dirs, files in os.walk(source):
                    for name in files:
                        file = os.path.join(top, name)
                        _copy(file, os.path.join(dest, os.path.relpath(file, source)), report)
            else:
                _copy(source, dest, report)
    if report["conflicts"]:
        report["note"] = (
            "These changed in the main checkout since the worktree's copy was made, so they were left alone: "
            "compare the two, then copy by hand or update the worktree's copy."
        )
    return report


def _to_worktree(result: dict, pair: tuple[str, str]) -> None:
    """Give an agent in a worktree its own copy of the document to edit (its file tools can't write into the
    main checkout), and point the result at it. The main checkout keeps the copy the link shows."""
    home = result.get("home")
    if home and in_worktree(home, pair):
        ignore_itself(in_worktree(home, pair))  # the worktree's Bunko folder stays out of git too
    for key in ("document", "data", "builder"):
        main = result.get(key)
        copy = in_worktree(main, pair) if main else None
        if not copy:
            continue
        if os.path.exists(main) and not os.path.exists(copy):
            os.makedirs(os.path.dirname(copy), exist_ok=True)
            (shutil.copytree if os.path.isdir(main) else shutil.copy2)(main, copy)
        result[key] = copy
        if key == "document":
            result["main_copy"] = main
    files = []
    for main in result["files_created"]:
        copy = in_worktree(main, pair)
        if copy and not os.path.exists(copy):
            os.makedirs(os.path.dirname(copy), exist_ok=True)
            shutil.copy2(main, copy)
        files.append(copy or main)
    result["files_created"] = files
    result["worktree"] = pair[0]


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
) -> dict:
    """Find or create the experiment (or find the project) and the document file. Never overwrites a document."""
    path, exists, what = resolve(settings, experiment, folder, cwd)
    if path is None:
        where = settings.experiments
        raise ConfigError(
            "Not inside an experiment or a project. "
            + (f"Pass --experiment NAME to find or start one in {where}, " if where else "")
            + "pass --in FOLDER, or set this folder up as a project with `bunko doc project`."
        )
    settings = at(path, what)
    definition = settings.kind(kind)
    created = [] if exists else create(settings, path)
    home = settings.home if what == "project" else None
    if home and not os.path.isdir(home):  # the project's Bunko folder, made on first use
        ignore_itself(home)
        created += create(settings, home)
    base = home or path  # a project with a Bunko folder keeps its documents there, not in the repo
    document = document_path(settings, base, kind, title)
    result = {
        "in": what,
        "folder": path,
        "home": home,
        "created": not exists,
        "files_created": created,
        "layout": settings.layout_name,
        "document": document,
        "existed": os.path.exists(document),
        "kind": kind,
        "audience": definition.get("audience", ""),
        "guidelines": settings.guidelines(kind),
        "theme": definition.get("theme") or settings.data["theme"],
        "data": data_path(settings, base, document),
        "builder": builder_path(settings, base, document) if definition.get("builder") else None,
    }
    if not result["existed"]:
        os.makedirs(os.path.dirname(document), exist_ok=True)
        spec = scaffold(settings, kind, title, path, result["builder"])
        with open(document, "w", encoding="utf-8") as out:
            out.write(Theme(result["theme"], settings).render(spec))
        if result["builder"] and not os.path.exists(result["builder"]):
            write_builder(result["builder"], document, spec, base)
    result["link"] = link(document)
    pair = worktree_of(cwd or os.getcwd())
    if pair and in_worktree(document, pair):
        _to_worktree(result, pair)
    return result


def scaffold(settings: Settings, kind: str, title: str, folder: str, builder: str | None) -> dict:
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
        "provenance": provenance(folder, builder, created),
    }


def provenance(folder: str, builder: str | None, created: str) -> dict:
    facts = {"Created": created, "Folder": folder}
    if builder:
        facts["Rebuild with"] = f"python3 {os.path.relpath(builder, folder)}  (from that folder)"
    commit = git_commit(folder)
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
