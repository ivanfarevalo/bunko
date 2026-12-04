"""`bunko doc ...`: settings, themes, and document files, for people and agents.

Every command prints JSON, so an agent can read the result, and a person can too.
Settings changes go to the user's file, or to a folder's with --scope FOLDER (see config.py for how scopes work).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import check as checker
from . import config, defaults, sample, themes, workspace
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
            metavar="user|FOLDER",
            help="where a change is saved: user (the default; you, everywhere) or a folder "
            "(FOLDER/.bunko/doc.json, for every document under it)",
        )
        where.add_argument(
            "--project",
            dest="scope",
            action="store_const",
            const="project",
            help="the nearest folder scope at or above this folder, else this folder",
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
    init.add_argument("--layout", help="layout for projects (default bunko)")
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
        "--workspace",
        dest="experiment",
        metavar="NAME",
        help="an experiment by name (found, or started in the experiments folder) or path; "
        "default: the closest experiment or project (--workspace: its name before 0.5)",
    )
    where.add_argument(
        "--in", dest="folder", metavar="FOLDER", help="a project or experiment folder, by path"
    )

    place = sub.add_parser(
        "where",
        help="whether a place already has a home for documents, and what's there, to set it up",
    )
    place.add_argument(
        "folder", nargs="?", default=".", help="the folder the work is in (default: this one)"
    )

    follow = sub.add_parser(
        "follow",
        help="keep using the setup above this place (a shared experiments folder), without asking again",
    )
    follow.add_argument(
        "folder",
        nargs="?",
        help="the place (default: the top of this git repository, else this folder)",
    )

    keeper = sub.add_parser(
        "keep",
        help="copy a document (with its files) or a folder from Bunko's folder into the repository",
    )
    keeper.add_argument("file")
    keeper.add_argument("--to", required=True, help="a folder in the project, such as docs/reports")
    keeper.add_argument("--project", help="the project (default: the one the file is in)")

    saver = sub.add_parser(
        "save",
        help="copy documents or folders made in a worktree's Bunko folder to the main checkout (what changed)",
    )
    saver.add_argument("paths", nargs="+", metavar="PATH")

    listing = sub.add_parser("list", help="the documents in an experiment or project")
    listing.add_argument(
        "where", nargs="?", help="experiment name, or a folder; default: the one you're in"
    )

    project = sub.add_parser(
        "project",
        help="mark a folder as a project (default: the top of this git repository, else this folder)",
    )
    project.add_argument("path", nargs="?")
    project.add_argument(
        "--home",
        default="bunko",
        help="where its documents go: a folder in it (default bunko, git-ignored) or a path outside it",
    )
    project.add_argument("--layout", help="how its Bunko folder is arranged (default bunko)")
    project.add_argument(
        "--experiments",
        metavar="FOLDER",
        help="an experiments folder inside it, relative to it, such as experiments",
    )
    project.add_argument(
        "--experiment-layout", dest="experiment_layout", help="layout for its experiments"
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
        "-o", "--output", help="where to write it (default: ROOT/bunko-sample/sample.html)"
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
                "project": settings.project,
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
            **workspace.new(settings, args.kind, args.title, args.experiment, args.folder),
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


def cmd_follow(args) -> None:
    given = args.folder or workspace.git_root(os.getcwd()) or "."
    folder = os.path.abspath(os.path.expanduser(given))
    if not os.path.isdir(folder):
        raise ConfigError(f"No folder {folder}")
    place = workspace.where(folder)
    if place["how"] != "workspace":
        raise ConfigError(
            f"Nothing above {folder} to keep using: set it up as a project (`bunko doc project`)"
        )

    def change(data):
        follow = [path for path in data.get("follow", []) if os.path.abspath(path) != folder]
        data["follow"] = [*follow, folder]

    path = config.update(
        change, "user"
    )  # a personal choice: nothing is written into the place itself
    emit({"saved": path, "follows": place["above"], "folder": folder})


def cmd_project(args) -> None:
    given = args.path or workspace.git_root(os.getcwd()) or "."
    folder = config.in_main_checkout(os.path.abspath(os.path.expanduser(given)))
    if not os.path.isdir(folder):
        raise ConfigError(f"No folder {folder}")
    home = args.home
    values = {"project": True, "home": home}
    for key in ("layout", "experiments", "experiment_layout"):
        if getattr(args, key):
            values[key] = getattr(args, key)
    if not args.experiments:  # its experiments live in its Bunko folder too
        values["experiments"] = os.path.join(home, "experiments")
        values.setdefault("experiment_layout", "experiment")
    _validate(values, folder)
    path = config.update(lambda data: data.update(values), folder)
    home_path = os.path.normpath(home if os.path.isabs(home) else os.path.join(folder, home))
    if not os.path.isabs(os.path.expanduser(home)):
        workspace.ignore_itself(home_path)  # a folder in the repo: git never sees it
    created = workspace.create(workspace.at(folder, "project"), home_path)
    emit(
        {
            "saved": path,
            "project": folder,
            "home": home_path,
            "files_created": created,
            **{k: v for k, v in values.items() if k not in ("project", "home")},
        }
    )


def cmd_keep(args) -> None:
    emit(workspace.keep(os.path.abspath(os.path.expanduser(args.file)), args.to, args.project))


def cmd_save(args) -> None:
    emit(workspace.save(args.paths))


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
    saved = None
    if config.worktree_of(
        args.file
    ):  # written in a worktree: copy it to the main checkout, where the link is
        saved = workspace.save([args.file])
    emit(
        {
            "file": os.path.abspath(args.file),
            "saved": saved,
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


def cmd_sample(args) -> None:
    output = os.path.abspath(
        args.output
        or os.path.join(_at_experiments().experiments or os.getcwd(), "bunko-sample", "sample.html")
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
    "save": cmd_save,
    "follow": cmd_follow,
    "sample": cmd_sample,
}
