"""Document themes, and rendering a page from a theme.

A theme is a folder of plain files: template.html (the page), section.html,
contents-item.html and provenance.html (snippets), style.css, and an optional
script.js. Placeholders are written {{name}}. A theme may leave a file out to
use the house theme's.

Themes are found by name in the project's .bunko/themes/, then
~/.config/bunko/themes/, then the themes built into Bunko. A path works too.
"""

from __future__ import annotations

import json
import os
import pkgutil
import re
import shutil
from html import escape

from ..storage import config_dir
from .config import ConfigError, Settings, scope_file

BUILT_IN = {"themes": ("house", "brief"), "styles": ("house",)}
STYLE_FILES = ("style.css", "fonts.html")
FILES = (
    "template.html",
    "section.html",
    "contents-item.html",
    "provenance.html",
    "style.css",
    "script.js",
    "fonts.html",
    "theme.json",
)
STACKED = (
    "style.css",
    "script.js",
)  # a theme that extends another adds to these instead of replacing them
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def _built_in(name: str, filename: str, kind: str = "themes") -> str | None:
    try:
        data = pkgutil.get_data("bunko.doc", f"{kind}/{name}/{filename}")
    except (OSError, KeyError):
        return None
    return data.decode("utf-8") if data is not None else None


def search_dirs(settings: Settings, kind: str = "themes") -> list:
    """Theme (or style) folders, closest scope first, then the user's."""
    return [os.path.join(folder, kind) for folder in settings.scope_dirs] + [
        os.path.join(config_dir(), kind)
    ]


def locate(name: str, settings: Settings, kind: str = "themes") -> str | None:
    """The folder of a user or scope theme (or style), or None for a built-in one."""
    noun = kind[:-1]
    if os.sep in name or name.startswith("."):
        path = os.path.abspath(os.path.expanduser(name))
        if os.path.isdir(path):
            return path
        raise ConfigError(f"No {noun} folder at {path}")
    for folder in search_dirs(settings, kind):
        path = os.path.join(folder, name)
        if os.path.isdir(path):
            return path
    if name in BUILT_IN[kind]:
        return None
    known = ", ".join(available(settings, kind))
    raise ConfigError(f"No {noun} named {name!r}. Known {kind}: {known}")


def available(settings: Settings, kind: str = "themes") -> list:
    names = set(BUILT_IN[kind])
    for folder in search_dirs(settings, kind):
        if os.path.isdir(folder):
            names.update(
                entry for entry in os.listdir(folder) if os.path.isdir(os.path.join(folder, entry))
            )
    return sorted(names)


class Style:
    """Colors and fonts: a style.css of tokens, and the fonts.html that loads its fonts. Any style works with any
    theme. A style without a fonts.html uses the house style's."""

    def __init__(self, name: str, settings: Settings):
        self.name = name
        self.folder = locate(name, settings, "styles")

    def file(self, filename: str) -> str:
        if self.folder:
            path = os.path.join(self.folder, filename)
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as handle:
                    return handle.read()
        else:
            text = _built_in(self.name, filename, "styles")
            if text is not None:
                return text
        return (_built_in("house", filename, "styles") or "") if filename == "fonts.html" else ""


class Theme:
    def __init__(self, name: str, settings: Settings):
        self.name = name
        self.settings = settings
        self.folder = locate(name, settings)
        manifest = self.own("theme.json")
        self.manifest = json.loads(manifest) if manifest else {}

    def own(self, filename: str) -> str | None:
        """This theme's own copy of a file, without falling back to another theme."""
        if self.folder:
            path = os.path.join(self.folder, filename)
            if not os.path.isfile(path):
                return None
            with open(path, encoding="utf-8") as handle:
                return handle.read()
        return _built_in(self.name, filename)

    @property
    def parent(self):
        """The theme named in theme.json's "extends", or house, for any file this theme leaves out."""
        name = self.manifest.get("extends") or ("house" if self.name != "house" else None)
        return Theme(name, self.settings) if name and name != self.name else None

    def file(self, filename: str) -> str:
        own = self.own(filename)
        parent = self.parent
        if filename in STACKED and self.manifest.get("extends") and parent:
            return parent.file(filename) + "\n" + (own or "")
        if own is not None:
            return own
        return parent.file(filename) if parent else ""

    def render(self, spec: dict, style: str | None = None) -> str:
        """A complete page from a spec: title, kicker, summary, sections, meta, provenance. style: the colors and
        fonts, by default the configured style."""
        style = style or self.settings.data.get("style") or "house"
        used = set()
        contents, bodies = [], []
        for index, section in enumerate(spec.get("sections", []), 1):
            section_id = section.get("id") or unique(slugify(section["title"]), used)
            used.add(section_id)
            values = {
                "id": escape(section_id),
                "number": f"{index:02d}",
                "label": escape(section.get("label") or f"{index:02d}"),
                "title": escape(section["title"]),
                "body": section.get("body", ""),
            }
            contents.append(fill(self.file("contents-item.html"), values).strip())
            bodies.append(fill(self.file("section.html"), values).strip())
        page = {
            "title": escape(spec["title"]),
            "kicker": escape(spec.get("kicker", "")),
            "summary": spec.get("summary", ""),
            "meta": meta_tags({**spec.get("meta", {}), "theme": self.name, "style": style}),
            **self.assets(style),
            "contents": "\n".join(contents),
            "sections": "\n".join(bodies),
            "provenance": self.provenance(spec.get("provenance", {})),
        }
        return fill(self.file("template.html"), page)

    def assets(self, style: str | None = None) -> dict:
        """The script, font link, and stylesheet a page inlines: the theme's, then the style's tokens after it."""
        look = Style(style or self.settings.data.get("style") or "house", self.settings)
        web_fonts = self.settings.data.get("fonts", "web") == "web"
        fonts = (
            self.own("fonts.html") if self.folder else None
        )  # an older user theme may carry its own
        css = [
            self.file("style.css").strip(),
            "/* style: house */",
            Style("house", self.settings).file("style.css").strip(),
        ]
        if (
            look.name != "house"
        ):  # a style sets only what it changes; house's tokens fill in the rest
            css += [f"/* style: {look.name} */", look.file("style.css").strip()]
        return {
            "script": self.file("script.js").strip(),
            "fonts": (fonts or look.file("fonts.html")).strip() if web_fonts else "",
            "style": "\n".join(css),
        }

    def head(self, style: str | None = None) -> str:
        """The theme's block of a page's head, with its style: what restyle replaces."""
        found = THEME_BLOCK.search(self.file("template.html"))
        block = found.group(0) if found else HEAD_TEMPLATE
        return fill(block, self.assets(style))

    def provenance(self, facts: dict) -> str:
        if not facts:
            return ""
        rows = []
        for label, value in facts.items():
            if value in (None, "", []):
                continue
            if isinstance(value, (list, tuple)):
                value = "<br>".join(f"<code>{escape(str(item))}</code>" for item in value)
            else:
                value = escape(str(value))
            rows.append(f"<dt>{escape(label)}</dt><dd>{value}</dd>")
        return fill(self.file("provenance.html"), {"rows": "\n".join(rows)}).strip()


THEME_BLOCK = re.compile(r"<!-- bunko:theme -->.*?<!-- /bunko:theme -->", re.S)
# Documents made before the theme block was marked: the script, an optional font link, and the stylesheet, in order.
UNMARKED_BLOCK = re.compile(
    r"<script>\n.*?\n</script>\s*(?:<link[^>]*fonts\.googleapis[^>]*>\s*)?<style>\n.*?\n</style>",
    re.S,
)
HEAD_TEMPLATE = (
    "<!-- bunko:theme -->\n<script>\n{{script}}\n</script>\n{{fonts}}\n<style>\n{{style}}\n</style>\n"
    "<!-- /bunko:theme -->"
)


def fill(template: str, values: dict) -> str:
    return PLACEHOLDER.sub(lambda match: str(values.get(match.group(1), "")), template)


def meta_tags(meta: dict) -> str:
    return "\n".join(
        f'<meta name="bunko:{escape(key)}" content="{escape(str(value))}">'
        for key, value in meta.items()
        if value not in (None, "")
    )


def slugify(text: str) -> str:
    slug = re.sub(r"[^\w]+", "-", text.lower(), flags=re.UNICODE).strip("-_")
    return slug or "section"


def unique(slug: str, used: set) -> str:
    candidate, number = slug, 2
    while candidate in used:
        candidate = f"{slug}-{number}"
        number += 1
    return candidate


def new_theme(
    source: str, name: str, settings: Settings, scope: str | None = None, copy: bool = False
) -> str:
    """Start a theme in a scope's themes folder, and return its folder. By default it extends `source`: a
    theme.json naming it, so the new theme keeps getting the source's improvements and changes only what it adds.
    copy=True copies every file instead, for a theme that changes the page itself."""
    target = os.path.join(os.path.dirname(scope_file(scope)), "themes", name)
    if os.path.exists(target):
        raise ConfigError(f"A theme named {name!r} already exists at {target}")
    origin = Theme(source, settings)
    if not copy:
        os.makedirs(target)
        with open(os.path.join(target, "theme.json"), "w", encoding="utf-8") as out:
            out.write(json.dumps({"extends": source}) + "\n")
        return target
    if origin.folder:
        shutil.copytree(origin.folder, target)  # also copies any extra assets
        return target
    os.makedirs(target)
    for filename in FILES:
        text = origin.own(filename)
        if text is not None:
            with open(os.path.join(target, filename), "w", encoding="utf-8") as out:
                out.write(text)
    return target


def new_style(source: str, name: str, settings: Settings, scope: str | None = None) -> str:
    """Start a style in a scope's styles folder as a copy of another, ready to edit, and return its folder."""
    target = os.path.join(os.path.dirname(scope_file(scope)), "styles", name)
    if os.path.exists(target):
        raise ConfigError(f"A style named {name!r} already exists at {target}")
    origin = Style(source, settings)
    os.makedirs(target)
    for filename in STYLE_FILES:
        with open(os.path.join(target, filename), "w", encoding="utf-8") as out:
            out.write(origin.file(filename))
    return target
