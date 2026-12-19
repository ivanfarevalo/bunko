"""`bunko doc ...`: settings, themes, and document files, for people and agents.

Every command prints JSON, so an agent can read the result, and a person can too.
Settings changes go to the user's file, or to a folder's with --scope FOLDER (see config.py for how scopes work).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from ..paths import HOME_WARNING, reach
from . import check as checker
from . import config, defaults, library, sample, themes, workspace
from .config import ConfigError, Settings


def emit(data) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def split(text: str | None) -> list:
    return [item.strip() for item in (text or "").split(",") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bunko doc",
        description="Make and check HTML documents in a consistent style and layout. See docs/documents.md.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def scoped(name, **kw):
        command = sub.add_parser(name, **kw)
        where = command.add_mutually_exclusive_group()
        where.add_argument(
            "--scope",
            metavar="user|project|workspace|FOLDER",
            help="where a change is saved: user (the default; you, everywhere), project or workspace (this "
            "project's or its workspace's settings, in the library), or a folder outside any repository "
            "(FOLDER/.bunko/doc.json, for everything under it)",
        )
        where.add_argument(
            "--project",
            dest="scope",
            action="store_const",
            const="project",
            help="this project's settings in the library (same as --scope project)",
        )
        return command

    init = scoped(
        "init", help="first-time setup: the experiments folder, the layouts, and the style"
    )
    init.add_argument(
        "--experiments",
        "--root",
        dest="experiments",
        metavar="FOLDER",
        help="the experiments folder, where new experiments go (--root: its name before 0.5)",
    )
    init.add_argument(
        "--experiment-layout",
        dest="experiment_layout",
        help="layout for new experiments (default experiment)",
    )
    init.add_argument(
        "--layout", help="layout for projects' folders in the library (default bunko)"
    )
    init.add_argument(
        "--library",
        metavar="FOLDER",
        help="the library folder, outside any git repository (default ~/Bunko)",
    )
    init.add_argument(
        "--defaults",
        action="store_true",
        help="use the default look: the house style and theme, web fonts",
    )
    init.add_argument("--theme", help="theme for documents (default house)")
    init.add_argument("--style", help="style: colors and fonts (default house)")
    init.add_argument(
        "--fonts", choices=config.FONTS, help="web fonts (default) or system fonts only"
    )

    settings = scoped("config", help="show or change settings")
    settings.add_argument("action", choices=["show", "set"])
    settings.add_argument("key", nargs="?", choices=(*config.SCALARS, *config.OLD_KEYS))
    settings.add_argument("value", nargs="?")
    settings.add_argument(
        "--at", metavar="FOLDER", help="show the settings in effect for documents in this folder"
    )

    kind = scoped("kind", help="list, add, edit, or remove document kinds; see presets")
    kind.add_argument("action", choices=["list", "presets", "add", "edit", "remove"])
    kind.add_argument("name", nargs="?")
    kind.add_argument("--preset", help="start from a preset kind (see kind presets)")
    kind.add_argument("--description", help="one line; the agent picks kinds by it")
    kind.add_argument(
        "--audience", help="who reads it, which sets the tone: a manager, the team, a newcomer, ..."
    )
    kind.add_argument(
        "--guidelines",
        help="free text for the agent: what to lead with, length, interactivity, ...",
    )
    kind.add_argument("--sections", help="starting outline, comma-separated")
    kind.add_argument(
        "--file", help="file name pattern, with {slug}, {date}, {kind} (default {slug}.html)"
    )
    kind.add_argument("--place", help="folder inside the workspace (default: the layout decides)")
    kind.add_argument(
        "--builder",
        dest="builder",
        action="store_const",
        const=True,
        default=None,
        help="give documents of this kind a builder script, so they can be rebuilt from data",
    )
    kind.add_argument("--no-builder", dest="builder", action="store_const", const=False)
    kind.add_argument("--theme", help="theme for this kind only")

    layout = scoped("layout", help="list, add, edit, remove, or choose workspace layouts")
    layout.add_argument("action", choices=["list", "add", "edit", "remove", "use"])
    layout.add_argument("name", nargs="?")
    layout.add_argument("--from", dest="origin", help="start a new layout as a copy of this one")
    layout.add_argument(
        "--no-files",
        dest="no_files",
        action="store_true",
        help="leave out the starter files (such as README.md) the --from layout makes",
    )
    layout.add_argument(
        "--experiments",
        dest="for_experiments",
        action="store_true",
        help="with use: the layout for experiments, rather than for projects",
    )
    layout.add_argument("--description")
    layout.add_argument(
        "--guidelines", help="free text for the agent on keeping workspaces organized"
    )
    layout.add_argument(
        "--folder", help="workspace folder name pattern, with {slug}, {date}, {name}"
    )
    layout.add_argument("--subdirs", help="folders every new workspace gets, comma-separated")
    layout.add_argument(
        "--place",
        action="append",
        metavar="KIND=DIR",
        help="where documents of a kind go inside the workspace (* for the rest); repeatable",
    )
    layout.add_argument(
        "--builders", metavar="DIR", help="folder for builder scripts (default build)"
    )
    layout.add_argument(
        "--data",
        metavar="DIR",
        help="folder for documents' images and files, one subfolder each (default data)",
    )

    theme = scoped("theme", help="list, start, or choose themes: a page's structure (house, brief)")
    theme.add_argument("action", choices=["list", "new", "use"])
    theme.add_argument("name", nargs="?")
    theme.add_argument(
        "--from", dest="origin", default="house", help="theme to start from (default house)"
    )
    theme.add_argument(
        "--copy",
        action="store_true",
        help="copy every file of --from, to change the page itself; by default the new theme extends it",
    )

    style = scoped("style", help="list, start, or choose styles: colors and fonts, for any theme")
    style.add_argument("action", choices=["list", "new", "use"])
    style.add_argument("name", nargs="?")
    style.add_argument(
        "--from", dest="origin", default="house", help="style to copy (default house)"
    )

    new = sub.add_parser(
        "new",
        help="find or create the document, in the experiment or project you're in, and print its paths",
    )
    new.add_argument("kind", help="the document kind")
    new.add_argument("title")
    where = new.add_mutually_exclusive_group()
    where.add_argument(
        "--experiment",
        dest="experiment",
        metavar="NAME",
        help="an experiment by name (found, or started in the experiments folder) or path; "
        "default: the closest experiment or project",
    )
    where.add_argument(
        "--workspace",
        metavar="NAME",
        help="a workspace's own documents (about several of its projects)",
    )
    where.add_argument("--in", dest="folder", metavar="FOLDER", help="any folder, by path")

    place = sub.add_parser(
        "where",
        help="whether a place already has a home for documents, and what's there, to set it up",
    )
    place.add_argument(
        "folder", nargs="?", default=".", help="the folder the work is in (default: this one)"
    )

    keeper = sub.add_parser(
        "keep",
        help="copy a document (with its files) or a folder from the library into the project's repository; "
        "again, to refresh the copy",
    )
    keeper.add_argument("file")
    keeper.add_argument(
        "--to", required=True, help="a folder in the repository, such as docs/reports"
    )

    spaces = sub.add_parser(
        "workspace",
        help="list, start, or change workspaces: projects and folders that belong together",
    )
    spaces.add_argument("action", choices=["list", "show", "new", "add", "remove", "section"])
    spaces.add_argument("name", nargs="?")
    spaces.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="projects (a repository, or a project's library folder) or other folders, which are linked into "
        "the workspace's folders/; for section, the name of one of its folders",
    )
    spaces.add_argument(
        "--icon",
        default="folder",
        choices=library.SECTION_ICONS,
        help="section: the icon the folder is drawn with (default: folder)",
    )
    spaces.add_argument(
        "--off",
        action="store_true",
        help="section: put the folder back among the workspace's folders",
    )
    spaces.add_argument(
        "--allow-home",
        action="store_true",
        help="the user agreed to show their home folder (asked first: everyone who can reach the server sees it)",
    )

    listing = sub.add_parser("list", help="the documents in an experiment or project")
    listing.add_argument(
        "where", nargs="?", help="experiment name, or a folder; default: the one you're in"
    )

    project = sub.add_parser(
        "project",
        help="record a folder as a project, with its folder in the library (default: this git repository)",
    )
    project.add_argument(
        "path", nargs="?", help="its repository or folder, or its folder in the library"
    )
    project.add_argument(
        "--link",
        action="append",
        default=[],
        metavar="DIR",
        help="link a folder elsewhere into its folders/ (a dataset, say); repeat for more",
    )
    project.add_argument(
        "--unlink",
        action="append",
        default=[],
        metavar="DIR",
        help="remove such a link (only the link: the folder stays)",
    )
    project.add_argument(
        "--section",
        metavar="FOLDER",
        help="show one of its folders as a section of its own, with --icon (default folder); --off puts it back",
    )
    project.add_argument("--icon", default="folder", choices=library.SECTION_ICONS)
    project.add_argument(
        "--off", action="store_true", help="with --section: back among its Folders"
    )
    project.add_argument(
        "--to-folders",
        action="store_true",
        help="move a project made before 0.10 into today's shape: its documents, notes, and experiments into "
        "folders/",
    )
    project.add_argument(
        "--allow-home",
        action="store_true",
        help="the user agreed to show their home folder (asked first: everyone who can reach the server sees it)",
    )
    project.add_argument(
        "--name", help="its folder's name in the library (default: the repository's)"
    )
    member = project.add_mutually_exclusive_group()
    member.add_argument(
        "--workspace", metavar="NAME", help="put it in this workspace (started if new)"
    )
    member.add_argument("--alone", action="store_true", help="in no workspace, and don't ask again")
    shown = project.add_mutually_exclusive_group()
    shown.add_argument(
        "--hide-worktrees",
        action="store_true",
        help="show only its documents in Bunko, not its repository's checkouts",
    )
    shown.add_argument(
        "--show-worktrees", action="store_true", help="show its repository's checkouts again"
    )

    render = sub.add_parser("render", help="render a page from a JSON spec (for builder scripts)")
    render.add_argument("spec", nargs="?", default="-", help="spec file, or - for standard input")
    render.add_argument("-o", "--output", required=True)
    render.add_argument("--theme")

    checks = sub.add_parser("check", help="check a document for broken contents, links, and paths")
    checks.add_argument("file")
    checks.add_argument(
        "--fix", action="store_true", help="rebuild the contents list from the sections first"
    )
    sampler = sub.add_parser(
        "sample", help="write a sample document showing every building block, in your style"
    )
    sampler.add_argument(
        "-o", "--output", help="where to write it (default: LIBRARY/bunko-sample/sample.html)"
    )
    sampler.add_argument("--theme", help="theme to show (default: the configured one)")
    sampler.add_argument("--style", help="style to show (default: the configured one)")

    restyle = sub.add_parser(
        "restyle",
        help="update documents to the current version of their theme, keeping their content",
    )
    restyle.add_argument("files", nargs="+")
    restyle.add_argument(
        "--dry-run", action="store_true", help="say which documents would change, without writing"
    )
    restyle.add_argument(
        "--style", help="switch the documents to this style (default: the one each records)"
    )
    return parser


def main(argv: list) -> None:
    args = build_parser().parse_args(argv)
    try:
        COMMANDS[args.command](args)
    except ConfigError as error:
        sys.exit(f"bunko doc: {error}")


def cmd_init(args) -> None:
    values = {
        key: getattr(args, key, None)
        for key in config.SCALARS
        if getattr(args, key, None) is not None
    }
    if not values and not args.defaults:
        raise ConfigError(
            "Choose the look first: --defaults, or --style NAME (and --theme, --fonts). Ask the user which."
        )
    _validate(values, args.scope)

    def change(data):
        data.update(values)
        if args.scope in (
            None,
            "user",
        ):  # "the defaults" is an answer too: keep it, so setup isn't asked again
            for key in ("style", "theme", "fonts"):
                data.setdefault(key, config.DEFAULTS[key])

    path = config.update(change, args.scope)
    settings = Settings(config.scope_folder(args.scope))
    if settings.experiments:
        os.makedirs(settings.experiments, exist_ok=True)
    emit({"saved": path, "settings": _summary(settings)})


def _validate(values: dict, scope: str | None) -> None:
    settings = Settings(config.scope_folder(scope))
    for key in ("layout", "experiment_layout"):
        if values.get(key):
            settings.layout(values[key])
    if values.get("theme"):
        themes.locate(values["theme"], settings)
    if values.get("style"):
        themes.locate(values["style"], settings, "styles")
    if values.get("library"):
        values["library"] = os.path.normpath(os.path.abspath(os.path.expanduser(values["library"])))
        try:
            library.check(values["library"])
        except library.LibraryError as error:
            raise ConfigError(str(error)) from None
    if values.get("fonts") and values["fonts"] not in config.FONTS:
        raise ConfigError(f"fonts is one of: {', '.join(config.FONTS)}")


def cmd_config(args) -> None:
    if args.action == "show":
        settings = Settings(args.at)
        emit(
            {
                "for": os.path.abspath(os.path.expanduser(args.at or ".")),
                "scopes": [settings.user_file] + [path for path, _ in settings.scopes],
                "configured": settings.configured,
                "library": settings.library,
                "project": settings.project,
                "repo": settings.repo,
                "workspace": settings.workspace,
                "experiments": settings.experiments,
                "from": settings.sources,
                "settings": settings.data,
            }
        )
        return
    if not args.key or args.value is None:
        raise ConfigError(f"config set needs a key ({', '.join(config.SCALARS)}) and a value")
    key = config.OLD_KEYS.get(args.key, args.key)
    _validate({key: args.value}, args.scope)
    path = config.update(lambda data: data.__setitem__(key, args.value), args.scope)
    emit({"saved": path, key: args.value})


def _save(section: str, name: str, entry, scope: str | None) -> str:
    """Write one kind or layout (None removes it) to a scope's settings."""
    return config.update(lambda data: data.setdefault(section, {}).__setitem__(name, entry), scope)


def _start_entry(args, existing: dict, kind_of: str) -> dict:
    """The entry an add or edit starts from: the current one, a copy, or nothing."""
    if args.action == "edit":
        if args.name not in existing:
            raise ConfigError(f"No {kind_of} named {args.name!r}")
        return dict(existing[args.name])
    if args.name in existing:
        raise ConfigError(f"A {kind_of} named {args.name!r} exists; use {kind_of} edit")
    return {}


def cmd_kind(args) -> None:
    settings = Settings(config.scope_folder(args.scope))
    if args.action == "list":
        emit(settings.data["kinds"])
        return
    if args.action == "presets":
        emit(defaults.PRESETS)
        return
    if not args.name:
        raise ConfigError(f"kind {args.action} needs a name")
    if args.action == "remove":
        settings.kind(args.name)
        emit({"saved": _save("kinds", args.name, None, args.scope), "removed": args.name})
        return
    entry = _start_entry(args, settings.data["kinds"], "kind")
    if args.preset:
        if args.preset not in defaults.PRESETS:
            raise ConfigError(
                f"No preset named {args.preset!r}. Presets: {', '.join(sorted(defaults.PRESETS))}"
            )
        entry = {**dict(defaults.PRESETS[args.preset]), **entry}
    for field in ("description", "audience", "guidelines", "file", "place", "theme"):
        value = getattr(args, field)
        if value is not None:
            entry[field] = value
    if args.sections is not None:
        entry["sections"] = split(args.sections)
    if args.builder is not None:
        entry["builder"] = args.builder
    if not entry.get("description"):
        raise ConfigError("kind add needs --description, or --preset")
    entry.setdefault("sections", ["Summary"])
    entry.setdefault("builder", False)
    if entry.get("theme"):
        themes.locate(entry["theme"], settings)
    emit({"saved": _save("kinds", args.name, entry, args.scope), "kind": {args.name: entry}})


def cmd_layout(args) -> None:
    settings = Settings(config.scope_folder(args.scope))
    if args.action == "list":
        emit({"current": settings.data["layout"], "layouts": settings.data["layouts"]})
        return
    if not args.name:
        raise ConfigError(f"layout {args.action} needs a name")
    if args.action == "use":
        settings.layout(args.name)
        key = "experiment_layout" if args.for_experiments else "layout"
        path = config.update(lambda data: data.__setitem__(key, args.name), args.scope)
        emit({"saved": path, key: args.name})
        return
    if args.action == "remove":
        settings.layout(args.name)
        if args.name in (settings.data["layout"], settings.data["experiment_layout"]):
            raise ConfigError(
                f"{args.name!r} is the layout in use; choose another with layout use first"
            )
        emit({"saved": _save("layouts", args.name, None, args.scope), "removed": args.name})
        return
    entry = _start_entry(args, settings.data["layouts"], "layout")
    if args.origin:
        entry = {**json.loads(json.dumps(settings.layout(args.origin))), **entry}
    for field in ("description", "guidelines", "builders", "data"):
        value = getattr(args, field)
        if value is not None:
            entry[field] = value.strip("/") if field in ("builders", "data") else value
    if args.folder is not None:
        workspace.folder_name(args.folder, "check")
        entry["folder"] = args.folder
    if args.subdirs is not None:
        entry["subdirs"] = split(args.subdirs)
    for item in args.place or []:
        kind, sep, folder = item.partition("=")
        if not sep:
            raise ConfigError(f"--place takes KIND=DIR, not {item!r}")
        entry.setdefault("places", {})[kind.strip()] = folder.strip().strip("/")
    if not entry.get("folder"):
        raise ConfigError(
            "layout add needs --folder (for example {date}_{slug}), or --from an existing layout"
        )
    entry.setdefault("subdirs", [])
    entry.setdefault("places", {})
    warning = None
    if args.no_files:
        entry["files"] = {}
    elif (
        args.origin
        and entry.get("files")
        and (args.place or args.builders or args.data or args.subdirs)
    ):
        # The copied starter files (a README listing the folders) still describe the old arrangement.
        warning = (
            f"Starter files copied from {args.origin} ({', '.join(entry['files'])}) may name the old folders; "
            "check them, or leave them out with --no-files."
        )
    out = {"saved": _save("layouts", args.name, entry, args.scope), "layout": {args.name: entry}}
    if warning:
        out["warning"] = warning
    emit(out)


def cmd_theme(args) -> None:
    settings = Settings(config.scope_folder(args.scope))
    if args.action == "list":
        emit({"current": settings.data["theme"], "themes": themes.available(settings)})
        return
    if not args.name:
        raise ConfigError(f"theme {args.action} needs a name")
    if args.action == "new":
        themes.locate(args.origin, settings)
        folder = themes.new_theme(args.origin, args.name, settings, args.scope, copy=args.copy)
        emit(
            {
                "created": folder,
                "extends": None if args.copy else args.origin,
                "files": sorted(os.listdir(folder)),
            }
        )
        return
    themes.locate(args.name, settings)
    path = config.update(lambda data: data.__setitem__("theme", args.name), args.scope)
    emit({"saved": path, "theme": args.name})


def cmd_style(args) -> None:
    settings = Settings(config.scope_folder(args.scope))
    if args.action == "list":
        emit({"current": settings.data["style"], "styles": themes.available(settings, "styles")})
        return
    if not args.name:
        raise ConfigError(f"style {args.action} needs a name")
    if args.action == "new":
        themes.locate(args.origin, settings, "styles")
        folder = themes.new_style(args.origin, args.name, settings, args.scope)
        emit({"created": folder, "files": sorted(os.listdir(folder))})
        return
    themes.locate(args.name, settings, "styles")
    path = config.update(lambda data: data.__setitem__("style", args.name), args.scope)
    emit({"saved": path, "style": args.name})


def _at_experiments() -> Settings:
    """The settings where experiments live, so a scope above the experiments folder applies wherever the agent
    started."""
    here = Settings()
    return Settings(here.experiments) if here.experiments else here


def cmd_new(args) -> None:
    settings = _at_experiments()
    emit(
        {
            "configured": settings.configured,
            **workspace.new(
                settings,
                args.kind,
                args.title,
                args.experiment,
                args.folder,
                workspace=args.workspace,
            ),
        }
    )


def cmd_list(args) -> None:
    settings = _at_experiments()
    name = args.where
    is_path = name is not None and (os.sep in name or os.path.isdir(os.path.expanduser(name)))
    path, exists, what = workspace.resolve(
        settings, None if is_path else name, name if is_path else None
    )
    if not path or not exists:
        raise ConfigError("No such experiment or project. Pass an experiment name, or a folder.")
    emit({"in": what, "folder": path, "documents": workspace.documents(settings, path)})


def cmd_where(args) -> None:
    emit(workspace.where(args.folder))


def _library(settings: Settings) -> str:
    if not settings.library:
        raise ConfigError(settings.library_problem or "No library folder.")
    return settings.library


def _join(folder: str, name: str | bool | None) -> dict:
    """Put a project in a workspace (name), or in none (False), and say what changed."""
    path = os.path.join(folder, library.FILE)
    record = library.read(path)
    before = record.get("workspace")
    record["workspace"] = name
    library.write(path, record)
    out = {"project": os.path.basename(folder), "workspace": name or None}
    if before and before != name:
        out["moved_from"] = before
    return out


def _start_workspace(lib: str, name: str) -> str:
    folder = library.workspace_folder(lib, name)
    path = os.path.join(folder, library.FILE)
    if not os.path.isfile(path):
        library.write(path, {})
    os.makedirs(os.path.join(folder, library.FOLDERS), exist_ok=True)
    return folder


def _folders(folder: str, record: dict) -> list:
    """A project's or workspace's folders, as the commands print them."""
    sections = record.get("sections") if isinstance(record.get("sections"), dict) else {}
    return [
        {
            "name": label,
            "path": path,
            "real": os.path.realpath(path),
            **({"section": sections[label]} if label in sections else {}),
        }
        for label, path in library.own_folders(folder, record)
    ]


def cmd_project(args) -> None:
    settings = Settings()
    lib = _library(settings)
    given = os.path.abspath(os.path.expanduser(args.path)) if args.path else None
    if given and not os.path.isdir(given):
        raise ConfigError(f"No folder {given}")
    in_library = library.in_library(lib, given, library.PROJECTS) if given else None
    if in_library:  # named by its folder in the library
        folder, created = in_library, False
        top = library.read(os.path.join(folder, library.FILE)).get("repo") or folder
    else:
        repo = workspace.git_root(given or os.getcwd())
        top = (
            repo
            if (repo and (not given or os.path.realpath(given) == repo))
            else given or os.getcwd()
        )
        _check_reach(top, args.allow_home)
        folder, created = library.add_project(lib, top, args.name)
    moved = []
    if args.to_folders:
        try:
            moved = library.to_folders(folder)
        except library.LibraryError as error:
            raise ConfigError(str(error)) from None
    made = workspace.create(workspace.at(folder, "project"), library.home(folder))
    for path in args.link:
        path = os.path.abspath(os.path.expanduser(path))
        if not os.path.isdir(path):
            raise ConfigError(f"No folder {path}")
        _check_reach(path, args.allow_home)
        library.link_folder(folder, path)
    for path in args.unlink:
        if not library.unlink_folder(folder, os.path.abspath(os.path.expanduser(path))):
            raise ConfigError(
                f"{path} isn't linked in this project. Its own folders (not links) are only removed by the user."
            )
    if args.section:
        try:
            library.set_section(folder, args.section, None if args.off else args.icon)
        except library.LibraryError as error:
            raise ConfigError(str(error)) from None
    out = {
        "project": folder,
        "repo": os.path.realpath(top),
        "created": created,
        "files_created": made,
    }
    if moved:
        out["moved"] = moved
    if args.workspace:
        _start_workspace(lib, args.workspace)
        joined = _join(folder, os.path.basename(library.workspace_folder(lib, args.workspace)))
        out.update({key: value for key, value in joined.items() if key != "project"})
    elif args.alone:
        out["workspace"] = _join(folder, False)["workspace"]
    if args.hide_worktrees or args.show_worktrees:
        path = os.path.join(folder, library.FILE)
        record = library.read(path)
        if args.hide_worktrees:
            record["worktrees"] = False
        else:
            record.pop("worktrees", None)
        library.write(path, record)
    record = library.read(os.path.join(folder, library.FILE))
    out["worktrees"] = record.get("worktrees", True)
    out["folders"] = _folders(folder, record)
    out["link"] = workspace.link(folder)
    emit(out)


def _check_reach(path: str, allowed: bool) -> None:
    """Bunko shows what the library names, so never the filesystem root, and the home folder only with a yes."""
    how = reach(path)
    if how == "everything":
        raise ConfigError(
            f"{path} holds every home folder: Bunko won't show it. Name the folders you need."
        )
    if how == "home" and not allowed:
        raise ConfigError(
            HOME_WARNING.format(path=path)
            + " Ask the user whether that's all right; if they say yes, run this again with --allow-home."
        )


def _members(lib: str, name: str) -> dict:
    folder = library.workspace_folder(lib, name)
    record = library.read(os.path.join(folder, library.FILE))
    projects = [
        {"name": project, "repo": data.get("repo")}
        for project, _folder, data in library.projects(lib)
        if data.get("workspace") == os.path.basename(folder)
    ]
    return {
        "workspace": os.path.basename(folder),
        "folder": folder,
        "projects": projects,
        "folders": _folders(folder, record),
    }


def cmd_workspace(args) -> None:
    lib = _library(Settings())
    if args.action == "list":
        emit(
            {
                "library": lib,
                "workspaces": [_members(lib, name) for name, _f, _r in library.workspaces(lib)],
            }
        )
        return
    if not args.name:
        raise ConfigError(f"workspace {args.action} needs a name")
    folder = library.workspace_folder(lib, args.name)
    exists = os.path.isfile(os.path.join(folder, library.FILE))
    if args.action == "show" or (args.action == "remove" and not exists):
        if not exists:
            raise ConfigError(f"No workspace named {args.name!r}")
        emit(_members(lib, args.name))
        return
    if args.action == "section":
        if not exists:
            raise ConfigError(f"No workspace named {args.name!r}")
        if len(args.paths) != 1:
            raise ConfigError(
                "workspace section needs one folder: the name of one of the workspace's folders"
            )
        try:
            library.set_section(folder, args.paths[0], None if args.off else args.icon)
        except library.LibraryError as error:
            raise ConfigError(str(error)) from None
        emit({**_members(lib, args.name), "link": workspace.link(folder)})
        return
    folder = _start_workspace(lib, args.name)
    name = os.path.basename(folder)
    record_path = os.path.join(folder, library.FILE)
    changes = []
    for given in args.paths:
        path = os.path.abspath(os.path.expanduser(given))
        if not os.path.isdir(path):
            raise ConfigError(f"No folder {path}")
        if args.action == "add":
            _check_reach(path, args.allow_home)
        project = library.in_library(lib, path, library.PROJECTS)
        repo = workspace.git_root(path)
        if not project:
            found = library.project_for(lib, path)
            record = library.read(os.path.join(found, library.FILE)) if found else {}
            if found and record.get("repo") == os.path.realpath(path):
                project = found
            elif repo and repo == os.path.realpath(path):
                project = (
                    library.add_project(lib, repo)[0]
                    if args.action == "add"
                    else library.find(lib, repo)
                )
        if project:
            if args.action == "add":
                changes.append(_join(project, name))
            elif library.read(os.path.join(project, library.FILE)).get("workspace") == name:
                changes.append(_join(project, False))
            continue
        if args.action == "add":
            if _inside_real(path, folder):
                changes.append({"folder": path, "workspace": name})  # already one of its own
                continue
            link = library.link_folder(folder, path)
            changes.append({"folder": path, "workspace": name, "link": link})
            continue
        removed = library.unlink_folder(folder, path)
        record = library.read(record_path)
        listed = record.get("folders") or []
        if path in listed:  # listed in the record, from before folders/
            record["folders"] = [item for item in listed if item != path]
            if not record["folders"]:
                record.pop("folders")
            library.write(record_path, record)
        elif not removed:
            raise ConfigError(
                f"{path} isn't linked in workspace {name!r}. Its own folders (not links) are only removed by "
                "the user."
            )
        changes.append({"folder": path, "workspace": None})
    emit({**_members(lib, name), "changed": changes, "link": workspace.link(folder)})


def _inside_real(path: str, folder: str) -> bool:
    real, base = os.path.realpath(path), os.path.realpath(folder)
    return os.path.commonpath([real, base]) == base


def cmd_keep(args) -> None:
    emit(workspace.keep(args.file, args.to))


def cmd_render(args) -> None:
    output = os.path.abspath(args.output)
    settings = Settings(os.path.dirname(output))
    if args.spec == "-":
        text = sys.stdin.read()
    else:
        with open(args.spec, encoding="utf-8") as handle:
            text = handle.read()
    try:
        spec = json.loads(text)
    except ValueError as error:
        raise ConfigError(f"The spec isn't valid JSON: {error}") from None
    meta = spec.setdefault("meta", {})
    kind = settings.data["kinds"].get(meta.get("kind")) or {}
    theme = themes.Theme(args.theme or kind.get("theme") or settings.data["theme"], settings)
    meta.setdefault("updated", workspace.today().isoformat())
    previous = workspace.read_meta(output) if os.path.exists(output) else None
    meta.setdefault("created", (previous or {}).get("created") or meta["updated"])
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, "w", encoding="utf-8") as out:
        out.write(theme.render(spec))
    emit({"written": output, "link": workspace.link(output)})


def cmd_check(args) -> None:
    if not os.path.isfile(args.file):
        raise ConfigError(f"No such file: {args.file}")
    settings = Settings(os.path.dirname(os.path.abspath(args.file)))
    fixed = None
    if args.fix:
        fixed = checker.fix(args.file, themes.Theme(settings.data["theme"], settings))
    problems = checker.check(args.file)
    errors = sum(1 for problem in problems if problem["level"] == "error")
    emit(
        {
            "file": os.path.abspath(args.file),
            "contents_rebuilt": fixed,
            "errors": errors,
            "warnings": len(problems) - errors,
            "problems": problems,
        }
    )
    if errors:
        sys.exit(1)


def _summary(settings: Settings) -> dict:
    return {
        "experiments": settings.experiments,
        "experiment_layout": settings.data["experiment_layout"],
        "layout": settings.data["layout"],
        "theme": settings.data["theme"],
        "kinds": sorted(settings.data["kinds"]),
    }


def _sample_home() -> str:
    settings = Settings()
    return settings.library or settings.experiments or os.getcwd()


def cmd_sample(args) -> None:
    output = os.path.abspath(
        args.output or os.path.join(_sample_home(), "bunko-sample", "sample.html")
    )
    settings = Settings(os.path.dirname(output))
    theme = themes.Theme(args.theme or settings.data["theme"], settings)
    style = args.style or settings.data["style"]
    themes.locate(style, settings, "styles")
    spec = sample.spec()
    spec["meta"]["updated"] = spec["meta"]["created"] = workspace.today().isoformat()
    os.makedirs(os.path.dirname(output), exist_ok=True)
    sample.write_image(output)
    with open(output, "w", encoding="utf-8") as out:
        out.write(theme.render(spec, style=style))
    emit({"written": output, "theme": theme.name, "style": style, "link": workspace.link(output)})


def cmd_restyle(args) -> None:
    results = []
    for path in args.files:
        if not os.path.isfile(path):
            raise ConfigError(f"No such file: {path}")
        settings = Settings(os.path.dirname(os.path.abspath(path)))
        if args.style:
            themes.locate(args.style, settings, "styles")
        results.append(workspace.restyle(settings, path, write=not args.dry_run, style=args.style))
    emit({"documents": results, "written": not args.dry_run})


COMMANDS = {
    "init": cmd_init,
    "config": cmd_config,
    "kind": cmd_kind,
    "layout": cmd_layout,
    "theme": cmd_theme,
    "style": cmd_style,
    "new": cmd_new,
    "list": cmd_list,
    "render": cmd_render,
    "check": cmd_check,
    "restyle": cmd_restyle,
    "project": cmd_project,
    "where": cmd_where,
    "keep": cmd_keep,
    "workspace": cmd_workspace,
    "sample": cmd_sample,
}
