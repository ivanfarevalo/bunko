"""Skills Bunko ships for AI agents, and installing them where each agent looks.

One source file per skill. Claude Code reads skills from ~/.claude/skills/NAME/SKILL.md;
Codex reads custom prompts from ~/.codex/prompts/NAME.md. CLAUDE_CONFIG_DIR and
CODEX_HOME move those folders, as they do for the agents themselves.

Someone with two Claude Code accounts on one machine often gives the second its own config
folder (CLAUDE_CONFIG_DIR=~/.claude-work claude). `--claude-dir` installs there too, and the
folder is remembered (~/.config/bunko/skills.json), so every later install updates it as well.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import pkgutil
import sys

from ..storage import config_dir, write_private

SKILLS = ("bunko",)
RETIRED = ("report",)  # earlier names of Bunko's skills, removed on install
AGENTS = ("claude", "codex")


def source(name: str) -> str:
    return pkgutil.get_data(__package__, f"{name}/SKILL.md").decode("utf-8")


def remembered_path() -> str:
    return os.path.join(config_dir(), "skills.json")


def remembered() -> list:
    """The extra Claude Code config folders `--claude-dir` added."""
    try:
        with open(remembered_path(), encoding="utf-8") as handle:
            folders = json.load(handle).get("claude_dirs", [])
    except (OSError, ValueError, AttributeError):
        return []
    return [folder for folder in folders if isinstance(folder, str) and folder]


def remember(add=(), forget=()) -> list:
    """Add and drop extra Claude Code config folders; the list after."""
    gone = {os.path.realpath(os.path.expanduser(folder)) for folder in forget}
    folders = [folder for folder in remembered() if os.path.realpath(folder) not in gone]
    for folder in add:
        path = os.path.abspath(os.path.expanduser(folder))
        if os.path.realpath(path) not in {os.path.realpath(item) for item in folders}:
            folders.append(path)
    write_private(remembered_path(), json.dumps({"claude_dirs": folders}, indent=2) + "\n")
    return folders


def claude_dirs() -> list:
    """Every Claude Code config folder to install into: the usual one, then the remembered ones."""
    usual = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    out, seen = [], set()
    for folder in [usual, *remembered()]:
        real = os.path.realpath(folder)
        if real not in seen:
            seen.add(real)
            out.append(folder)
    return out


def target(agent: str, name: str, base: str | None = None) -> str:
    if agent == "claude":
        base = base or os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
        return os.path.join(base, "skills", name, "SKILL.md")
    base = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
    return os.path.join(base, "prompts", f"{name}.md")


def _places(agents) -> list:
    """(agent, config folder or None) for each place skills go."""
    return [
        (agent, folder)
        for agent in agents
        for folder in (claude_dirs() if agent == "claude" else [None])
    ]


def for_agent(agent: str, text: str) -> str:
    """Codex prompts take only a description in their front matter."""
    if agent != "codex" or not text.startswith("---\n"):
        return text
    front, _, body = text[4:].partition("\n---\n")
    description = next((line for line in front.splitlines() if line.startswith("description:")), "")
    return f"---\n{description}\n---\n{body}" if description else body


def install(agents=AGENTS, names=SKILLS) -> list:
    """Write each skill for each agent; return what was written."""
    written = []
    for agent, base in _places(agents):
        for name in names:
            path = target(agent, name, base)
            text = for_agent(agent, source(name))
            previous = None
            if os.path.exists(path):
                with open(path, encoding="utf-8") as handle:
                    previous = handle.read()
            if previous != text:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as out:
                    out.write(text)
            status = "unchanged" if previous == text else "updated" if previous else "installed"
            written.append({"agent": agent, "skill": name, "path": path, "status": status})
        for name in RETIRED:
            path = target(agent, name, base)
            if _ours(path):
                os.remove(path)
                if agent == "claude":
                    with contextlib.suppress(OSError):  # the folder may hold something else too
                        os.rmdir(os.path.dirname(path))
                written.append({"agent": agent, "skill": name, "path": path, "status": "removed"})
    return written


def _ours(path: str) -> bool:
    """Whether a file at a retired skill's place is Bunko's, and not someone else's skill of that name."""
    try:
        with open(path, encoding="utf-8") as handle:
            return "bunko report" in handle.read()
    except OSError:
        return False


def main(argv: list) -> None:
    parser = argparse.ArgumentParser(
        prog="bunko skill",
        description="Install Bunko's skills for AI agents: /bunko for Claude Code and Codex.",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    add = sub.add_parser("install", help="install or update the skills")
    add.add_argument("--agent", choices=(*AGENTS, "all"), default="all")
    add.add_argument(
        "--claude-dir",
        action="append",
        default=[],
        metavar="DIR",
        help="another Claude Code config folder (a second account's CLAUDE_CONFIG_DIR) to install into, "
        "remembered for later installs; repeat for more",
    )
    add.add_argument(
        "--forget-claude-dir",
        action="append",
        default=[],
        metavar="DIR",
        help="stop installing into a folder added with --claude-dir (its copy of the skill stays)",
    )
    show = sub.add_parser("show", help="print a skill")
    show.add_argument("name", nargs="?", default="bunko", choices=SKILLS)
    args = parser.parse_args(argv)
    if args.action == "show":
        print(source(args.name), end="")
        return
    for folder in args.claude_dir:
        if not os.path.isdir(os.path.expanduser(folder)):
            sys.exit(
                f"bunko skill: no folder {folder}. Give the folder the other Claude Code uses for its "
                "settings: its CLAUDE_CONFIG_DIR."
            )
    if args.claude_dir or args.forget_claude_dir:
        remember(args.claude_dir, args.forget_claude_dir)
    agents = AGENTS if args.agent == "all" else (args.agent,)
    for item in install(agents):
        print(f"{item['status']:<9} {item['agent']:<6} {item['path']}")
    print(OVERVIEW)


def installed() -> bool:
    """Whether the /bunko skill is installed for any agent."""
    return any(os.path.isfile(target(agent, "bunko", base)) for agent, base in _places(AGENTS))


OVERVIEW = """
Bunko is two things:

  A file server.  `bunko` serves any folder read-only in your browser and renders what's
                  in it: Markdown, HTML, PDF, Word, Excel, CSV, code, images, video. With
                  search, favorites, tags, and live reload. Run `bunko` in a folder, or
                  `bunko 8099 ~/notes`.

  A writer, for AI agents.  /bunko in Claude Code or Codex writes your work up as an HTML
                  document, saves it in your library (~/Bunko, a folder per project, outside your
                  repositories), and hands you a link that opens it in Bunko.

Try, in Claude Code or Codex:
  /bunko status update on this week's work, for my manager
  /bunko explain this repo to me
  /bunko explain the algorithms in this pipeline from first principles
  /bunko results of today's experiment, with plots

The first /bunko asks one thing: the default look, or your own. Projects are found from git.
After that, change anything by asking Claude:
  style          colors and fonts               "make a style from our brand deck" (tell it, or show it:
                                                a PDF, a website, an image)
  theme          the page's structure           "use the one-column theme for short updates"
  document kind  report, status, explainer...   "add a document kind for weekly updates"
  workspace      projects that belong together  "put this repo in the Acme workspace"
  layout         folders, and what goes where   "put write-ups in notes/"
  keep           a document in the repository   "keep this explainer in docs/"
  scope          where a change applies         "only for this project" / "everywhere I work"

See your settings: bunko doc config show      A sample page: bunko doc sample
Updating Bunko later? Run `bunko skill install` again to update the skill too."""
