"""Document settings, in scopes: built-in defaults, the user's file, then a .bunko/doc.json in any folder.

Settings for a document come from every scope that covers its folder, outermost first, and the closest one wins:
a setting replaces the same setting from further out, whole. Kinds and layouts are settled by name, so adding one
never hides the others, and null removes one. The user's file is ~/.config/bunko/doc.json.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess

from ..storage import config_dir, write_private
from . import defaults, library

FILE = "doc.json"
OLD_FILE = "report.json"  # the name before 0.4.0; still read, and renamed on the next change
PROJECT_DIR = ".bunko"

DEFAULTS = {
    "experiments": None,  # the experiments folder: where new experiments go
    "experiment_layout": "experiment",
    "library": None,  # the library folder: ~/Bunko by default (see library.locate)
    "layout": "bunko",  # the layout of a project's (or workspace's) folder in the library
    "theme": "house",
    "style": "house",
    "fonts": "web",
    "guidelines": defaults.GUIDELINES,
    "kinds": defaults.KINDS,
    "layouts": defaults.LAYOUTS,
}

SCALARS = (
    "experiments",
    "experiment_layout",
    "layout",
    "theme",
    "style",
    "fonts",
    "guidelines",
    "library",
)
RECORD = (
    "repo",
    "origin",
    "workspace",
    "folders",
    "worktrees",
)  # what a library bunko.json says about itself, not settings
OLD_KEYS = {"root": "experiments"}  # names before 0.5, still accepted


def modernize(layer: dict) -> dict:
    """A settings layer in today's terms. Before 0.5, "root" held the folder that new work went in and "layout" its
    layout; those are the experiments folder and the experiment layout now."""
    if "root" not in layer:
        return layer
    layer = dict(layer)
    root = layer.pop("root")
    layer.setdefault("experiments", root)
    if "layout" in layer and "experiment_layout" not in layer:
        layer["experiment_layout"] = layer.pop("layout")
    return layer


FONTS = ("web", "system")


def worktree_of(path: str) -> tuple[str, str] | None:
    """(the worktree's top folder, the main checkout's) when path is inside a linked git worktree, such as an
    agent's; None in a main checkout, a submodule, or outside git."""
    folder = os.path.abspath(os.path.expanduser(path))
    while not os.path.exists(os.path.join(folder, ".git")):
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent
    if not os.path.isfile(
        os.path.join(folder, ".git")
    ):  # a main checkout has a .git folder; a worktree, a file
        return None
    try:
        done = subprocess.run(
            ["git", "-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    common = done.stdout.strip()
    if done.returncode != 0 or os.path.basename(common) != ".git":
        return None  # a submodule, a bare repository, or git too old to say
    return folder, os.path.dirname(common)


def in_main_checkout(path: str) -> str:
    """The same path in the repository's main checkout, when it's inside a linked worktree.

    Every checkout and worktree of a repository is the same project. Elsewhere, the path is returned as it is."""
    path = os.path.abspath(os.path.expanduser(path))
    pair = worktree_of(path)
    return os.path.join(pair[1], os.path.relpath(path, pair[0])) if pair else path


class ConfigError(ValueError):
    """A setting that can't be used, with a message for the user."""


def layer_of(path: str) -> dict:
    """A scope's settings: a .bunko/doc.json, or a library project's or workspace's bunko.json without its record."""
    data = modernize(read(path))
    if os.path.basename(path) == library.FILE:
        data = {key: value for key, value in data.items() if key not in RECORD}
    return data


def settings_file(folder: str) -> str:
    """The settings file in a folder: doc.json, or the older report.json while it's the only one there."""
    path = os.path.join(folder, FILE)
    old = os.path.join(folder, OLD_FILE)
    return old if not os.path.exists(path) and os.path.isfile(old) else path


def user_path() -> str:
    return settings_file(config_dir())


def scope_dirs(start: str | None = None) -> list:
    """Every .bunko folder at or above `start`, outermost first. Each is a scope: settings, themes, or both."""
    found = []
    folder = os.path.abspath(os.path.expanduser(start or os.getcwd()))
    while True:
        candidate = os.path.join(folder, PROJECT_DIR)
        if os.path.isdir(candidate):
            found.append(candidate)
        parent = os.path.dirname(folder)
        if parent == folder:
            return found[::-1]
        folder = parent


def scope_files(start: str | None = None) -> list:
    """Every .bunko/doc.json at or above `start`, outermost first."""
    return [
        settings_file(folder)
        for folder in scope_dirs(start)
        if os.path.isfile(settings_file(folder))
    ]


def _inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([folder, path]) == folder
    except ValueError:  # different drives on Windows
        return False


def through_root(path: str, roots: list) -> str:
    """path as it sits under a configured root, when it was given by the real location behind a symlinked root.

    Scopes are found by walking up the path, so ~/work/experiments/x (a symlink to a data drive) and the drive's
    own path to x must be walked the same way to get the same settings.
    """
    path = os.path.abspath(os.path.expanduser(path))
    for root in roots:
        if _inside(path, root):
            return path
        real_root = os.path.realpath(root)
        real = os.path.realpath(path)
        if real_root != root and _inside(real, real_root):
            rest = os.path.relpath(real, real_root)
            return root if rest == "." else os.path.join(root, rest)
    return path


def scope_file(scope: str | None, start: str | None = None) -> str:
    """The file a change goes to. scope: "user" (or None); "project" or "workspace", the library's settings for the
    project or workspace the working folder belongs to (a new project is recorded first); or a folder: a library
    project's or workspace's folder, else its .bunko/doc.json, which is never inside a git repository."""
    if scope in (None, "user"):
        return user_path()
    here = Settings(start)
    if scope == "project":
        if here.project:
            return os.path.join(here.project, library.FILE)
        top = library.repository_of(in_main_checkout(here.start))
        if not top or here.library is None:
            raise ConfigError(
                "Not in a project. Run from inside one, or record it with `bunko doc project FOLDER`."
                + (f" {here.library_problem}" if here.library_problem else "")
            )
        folder, _ = library.add_project(here.library, in_main_checkout(top))
        return os.path.join(folder, library.FILE)
    if scope == "workspace":
        if not here.workspace:
            raise ConfigError(
                "Not in a workspace: add the project to one with `bunko doc workspace add NAME`."
            )
        return os.path.join(here.workspace, library.FILE)
    folder = os.path.abspath(os.path.expanduser(scope))
    if not os.path.isdir(folder):
        raise ConfigError(
            f"No folder {folder} for --scope; use user, project, workspace, or an existing folder"
        )
    if os.path.isfile(os.path.join(folder, library.FILE)):
        return os.path.join(folder, library.FILE)
    repo = library.repository_of(folder)
    if repo:
        raise ConfigError(
            f"{folder} is in the git repository {repo}, and Bunko writes nothing into repositories: "
            "use --scope project (its folder in your library), workspace, or user."
        )
    return settings_file(os.path.join(folder, PROJECT_DIR))


def scope_folder(scope: str | None) -> str | None:
    """The folder a scope covers, so settings can be checked as they apply there; None for the user scope."""
    if scope in (None, "user"):
        return None
    if scope in ("project", "workspace"):
        return os.path.dirname(scope_file(scope))
    return os.path.abspath(os.path.expanduser(scope))


def read(path: str | None) -> dict:
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path) as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise ConfigError(f"Can't read {path}: {error}") from None
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must hold a JSON object")
    return data


def write(path: str, data: dict, private: bool = True) -> None:
    """User settings are private; a project's are shared with whoever shares the project."""
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if private:
        write_private(path, text)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w") as out:
        out.write(text)
    os.replace(temp, path)


def merge(base: dict, override: dict, sources: dict | None = None, source: str = "") -> dict:
    """override on top of base, the closest scope winning; records in sources where each setting came from."""
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key in ("kinds", "layouts") and isinstance(value, dict):
            out.setdefault(key, {})
            for name, entry in value.items():
                if entry is None:
                    out[key].pop(name, None)  # a scope can remove a kind
                    if sources is not None:
                        sources.pop(f"{key}.{name}", None)
                else:
                    out[key][name] = entry
                    if sources is not None:
                        sources[f"{key}.{name}"] = source
        else:
            out[key] = value
            if sources is not None:
                sources[key] = source
    return out


class Settings:
    """The settings in effect for documents in a folder (by default the working one), and where each came from.

    Scopes, broadest first: built-in defaults, the user's file, .bunko/doc.json folder scopes at or above the work
    (above the repository, for a project's documents in the library), the workspace's bunko.json, then the
    project's."""

    def __init__(self, start: str | None = None):
        self.user_file = user_path()
        self.user = modernize(read(self.user_file))
        self.start = os.path.abspath(os.path.expanduser(start or os.getcwd()))
        try:
            self.library = library.locate(self.user)
            self.library_problem = None
        except library.LibraryError as error:
            self.library, self.library_problem = None, str(error)
        mapped = in_main_checkout(self.start)
        self.project = library.project_for(self.library, mapped) if self.library else None
        record = library.read(os.path.join(self.project, library.FILE)) if self.project else {}
        self.repo = record.get("repo")
        self.workspace = (
            library.workspace_for(self.library, mapped, self.project) if self.library else None
        )
        self.in_repository = bool(library.repository_of(mapped))
        in_library = self.library and _inside(mapped, self.library)
        anchor = (
            (self.repo or mapped) if in_library else mapped
        )  # a project's folder scopes are above its repo
        anchor = through_root(anchor, self._roots(anchor))
        self.folders = scope_dirs(anchor)  # outermost first
        self.scopes = [(path, layer_of(path)) for path in scope_files(anchor)]
        for folder in (self.workspace, self.project):
            if folder:
                path = os.path.join(folder, library.FILE)
                self.scopes.append((path, layer_of(path)))
        self.layout_name = None  # set for an experiment or a project, whose layouts differ
        self.sources = {}
        self.data = merge({}, DEFAULTS, self.sources, "built-in")
        for path, layer in [(self.user_file, self.user), *self.scopes]:
            self.data = merge(self.data, layer, self.sources, path)

    def _roots(self, start: str | None) -> list:
        """The configured roots that could hold start: the user's, and any set by a scope above it."""
        roots = []
        layers = [("", self.user)] + [(path, layer_of(path)) for path in scope_files(start)]
        for source, layer in layers:
            root = layer.get("experiments")
            if not root:
                continue
            root = os.path.expanduser(root)
            if not os.path.isabs(root):
                base = (
                    os.path.dirname(os.path.dirname(source)) if source else os.path.expanduser("~")
                )
                root = os.path.join(base, root)
            roots.append(os.path.normpath(root))
        return roots[::-1]  # closest first

    @property
    def configured(self) -> bool:
        return bool(self.user or any(layer for _, layer in self.scopes))

    @property
    def scope_dirs(self) -> list:
        """The folders whose themes/ and styles/ apply, closest first: the project's and workspace's in the
        library, then .bunko folders."""
        return [folder for folder in (self.project, self.workspace) if folder] + self.folders[::-1]

    def folder_setting(self, key: str) -> str | None:
        """A setting that names a folder, absolute; a relative one is relative to the folder of the scope that set
        it (a library project's or workspace's folders/, or its own folder when it has none; the folder above a
        .bunko), or to home for the user's own."""
        value = self.data.get(key)
        if not value:
            return None
        value = os.path.expanduser(value)
        if os.path.isabs(value):
            return os.path.normpath(value)
        source = self.sources.get(key, "")
        if os.path.basename(source) == library.FILE:
            base = os.path.dirname(source)
            if os.path.isdir(os.path.join(base, library.FOLDERS)):
                base = os.path.join(base, library.FOLDERS)
        elif os.path.basename(os.path.dirname(source)) == PROJECT_DIR:
            base = os.path.dirname(os.path.dirname(source))
        else:
            base = os.path.expanduser("~")
        return os.path.normpath(os.path.join(base, value))

    @property
    def experiments(self) -> str | None:
        """The experiments folder, absolute. One set only in the user's own settings doesn't reach projects,
        repositories, or workspaces: they choose their own."""
        own = self.project or self.workspace or self.in_repository
        if own and self.sources.get("experiments") == self.user_file:
            return None
        return self.folder_setting("experiments")

    def kind(self, name: str) -> dict:
        kind = self.data["kinds"].get(name)
        if kind is None:
            known = ", ".join(sorted(self.data["kinds"]))
            raise ConfigError(f"No document kind named {name!r}. Known kinds: {known}")
        return kind

    def layout(self, name: str | None = None) -> dict:
        name = name or self.layout_name or self.data["layout"]
        layout = self.data["layouts"].get(name)
        if layout is None:
            known = ", ".join(sorted(self.data["layouts"]))
            raise ConfigError(f"No layout named {name!r}. Known layouts: {known}")
        return layout

    def guidelines(self, kind: str) -> list:
        """Everything the agent should follow for a document: general, layout, then kind."""
        parts = [
            self.data.get("guidelines"),
            self.layout().get("guidelines"),
            self.kind(kind).get("guidelines"),
        ]
        return [part for part in parts if part]

    def folder_for(self, key: str) -> str:
        """A layout's folder for builders ("builders") or document files ("data"), inside a project or experiment."""
        return self.layout().get(key, key if key == "data" else "build")

    def place(self, kind: str) -> str:
        """The folder, inside a project or experiment, where documents of this kind go."""
        explicit = self.kind(kind).get("place")
        if explicit is not None:
            return explicit
        places = self.layout().get("places", {})
        return places.get(kind, places.get("*", ""))


def update(change, scope: str | None = None) -> str:
    """Apply change(data) to a scope's file, and return the file's path."""
    path = scope_file(scope)
    data = modernize(read(path))
    change(data)
    if os.path.basename(path) == library.FILE:
        library.write(path, data)
        return path
    target = os.path.join(os.path.dirname(path), FILE)  # an older report.json moves to doc.json
    write(target, data, private=os.path.dirname(target) == config_dir())
    if target != path:
        os.remove(path)
    return target
