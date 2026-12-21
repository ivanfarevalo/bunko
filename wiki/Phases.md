# Phases

The project's history, from the first question to now. Each phase lists what
it set out to do, what it delivered, and what it taught us. Release notes for
users are in the [changelog](../CHANGELOG.md).

The project was called "shelf" until 2026-11-24, when it was renamed Bunko,
because "shelf" was already taken by several projects.

## Phase 0: Research (early November 2026)

**Question.** `python -m http.server` is the quickest way to look at files on
a remote machine, but it only lists them. Is there an open-source server that
renders them nicely, with a sidebar for the folder tree and search?

**Findings.** Popular file servers and browsers focus on managing files:
uploading, sharing, permissions. They render few formats, or need a database,
Docker, or a build to run. None was a single dependency-free command that
renders Markdown, HTML reports, tables, and video in place.

**Decision.** Build one, with `http.server`'s simplicity as the constraint:
standard-library Python and no front-end build step.

## Phase 1: A better `http.server` (0.1.0)

**Delivered.**

- The app shell: a sidebar with the folder tree and name search, and a main
  pane with a viewer for each file type (Markdown, HTML, images, video, audio,
  CSV and TSV tables, JSON, PDF, code, and text).
- Raw files at their natural URLs, with range requests, so video seeks and
  served HTML reports keep working.
- Dotfile protection, including through symlinks, and live reload.
- A single-file `.pyz` build for machines where nothing can be installed.

**Learned.** Large real-world folders and files drive the design: tables and
text needed chunked loading and virtualization, and folders needed batched
drawing, to stay fast.

## Phase 2: Safe to share (0.2.0, 2026-11-11)

**Why.** Binding to a Tailscale address made files visible to everyone on a
shared tailnet, so access control came first.

**Delivered.**

- Access modes: Tailscale identity behind `tailscale serve` (recommended), and
  access tokens (the weaker option), plus a warning when a server is open to
  the network.
- Content search with ripgrep or a Python fallback, opening results at the
  matching line.
- Video review tools: frame stepping, frame numbers from ffprobe, speed, and
  links to an exact moment.
- ffmpeg thumbnails, JSONL tables, the Markdown outline, and the Settings
  panel.
- `bunko service` for systemd user services, alongside running in tmux.
- Documentation for users: features, security, deployment, and the CLI.

**Learned.** Without care, a test run writes to the real config folder: tests
now isolate `XDG_CONFIG_HOME` and `XDG_CACHE_HOME`.

## Phase 3: A place to work from (0.3.0, 2026-11-11 to 2026-11-13)

**Delivered.**

- Recent files, favorites, and tags in the sidebar, stored on the server per
  Tailscale user, through Bunko's only write endpoint.
- Collapsible sections, with only the current section's heading sticky.
- Nicknames for favorites, edited in a small box rather than a browser prompt.
- Word and Excel files, converted with the standard library.

**Learned.** Hand-written test files can pass every unit test and still be
invalid Office files. Converting real files written by pandoc, LibreOffice,
and openpyxl found four bugs (list numbering across numbering instances, code
styles, doubled footnote superscripts, repeated bookmark ids), all now covered
by tests.

## Phase 4: A maintained project (0.3.0, 2026-11-24 to 2026-11-26)

**Why.** Bunko is meant to be an open-source project others can use and
contribute to. That needs a repository, a development setup, and code that is
easy to read and change.

**Delivered.**

- Its own Git repository.
- uv for the environment, ruff for Python, Biome for JavaScript and CSS, and
  pre-commit to run them, also in CI.
- A code review against the design practices in
  [docs/development.md](../docs/development.md#practices):
  - `server.py` split into `paths.py` (path rules), `index.py` (name search),
    and the HTTP layer.
  - API endpoints and places operations dispatched from tables instead of long
    `if` chains.
  - Repeated config-directory and private-file code moved into `storage.py`.
  - `office.py` split into a package: safe reading, Word, and Excel.
  - The 2,700-line `app.js` split into 22 ES modules, with no import cycles.
  - Broad `except Exception` handlers narrowed to the errors that can happen.
- A positioning that doesn't lean on any other product: its own palette and
  description.
- A README that leads with how to launch it, this wiki, and development docs.
- The new name, **Bunko** (文庫, "a library" in Japanese): the command,
  package, config folders, URLs, and docs.

- Published at github.com/ivanfarevalo/bunko on 2026-11-25, with CI on Linux
  and macOS (Python 3.8 to 3.13) and browser tests. Getting CI green found a
  macOS-only test assumption, a hover race in the browser tests, and a newer
  Chrome logging the blocked test injections; DOMPurify was updated to 3.5.0.
- Listening on 127.0.0.1 by default, and a release workflow: PyPI by trusted
  publishing, a GitHub release with `bunko.pyz`, and an `install.sh` one-liner.

- **Released 0.3.0** on 2026-11-26: on PyPI (`uvx bunko`), and as a GitHub
  release with `bunko.pyz` and the `install.sh` one-liner.

## Phase 5: A companion for AI agents (0.4.0, 2026-11-26 to 2026-11-29)

**Why.** Agents write plans and reports into the folders Bunko serves. Bunko
should hand out links to them, and help agents write reports worth reading.

**Delivered:**

- `bunko link PATH` and `bunko servers`: each running server records its
  folder and URL, so a link to any file can be printed. Files reached through
  a symlinked folder in a served root get links too.
- `bunko doc` and the `/bunko` skill (design: [Report design](Report-Design.md)).
  Built as `bunko report` and `/report`, and renamed before release because
  most of what it makes isn't a report: status updates, explainers,
  proposals, lessons. `/bunko` can't collide with another tool's "docs"
  skill; old names and `report.json` settings still work.
  - Settings changed by command or conversation, in **scopes**: the user's
    file and a `.bunko/` in any folder, the closest winning. Found from where
    the report goes, including by its real path behind a symlinked root.
  - Six kinds with audiences, plus presets; simple, project, and experiment
    layouts; house and brief themes. Every figure with media expands into a
    resizable overlay; the report's light/dark switch follows Bunko's.
  - `check --fix`, `restyle` (a report onto the current version of its
    theme), and `bunko skill install` for Claude Code and Codex.
  - On its first run, the skill offers to replace competing report rules in
    `CLAUDE.md` / `AGENTS.md`, and every computed number must come from code
    saved in the workspace.
- First real use, on 2026-11-29: Ivan set `/report` up for his experiments
  and wrote a status report with it. Each problem it hit became a fix:
  the root behind a symlink got no links; the setup proposed the wrong path;
  chart labels were clipped; init froze the default guidelines into the
  user's file; a number came from a script left in a temporary folder.
- The overlay video player now owns its media folder (a folder picker or a
  typed path), so reports embed it with two calls and Bunko needs no media
  logic. Checked: Bunko serves DVC-symlinked media with correct types.
- Fixes found along the way:
  - Symlinks are served with the type their own name implies.
  - A slow first load of places can no longer undo a new favorite.
  - The Biome hook now covers every front-end file.

**Decided.** Bunko owns the reading side (where documents go, how they look,
how they're found), not projects or agent instructions: no `workspace`
command, and no writing to `CLAUDE.md` except by the skill, with consent.
Settings scopes use "closest wins" rather than stacking, so there's always one
answer to which rules apply. Project-specific pieces, such as the overlay
video player's embedding, live in the user's config and the player, not in
Bunko. See [Report design](Report-Design.md).

**Learned.**
- A race in a test is worth reproducing before calling it flaky: the "flaky"
  favorites test was a real stale-overwrite bug. And a test meant to
  reproduce a bug has to fail without the fix first.
- One real session found more than the test suite did. The fastest way to
  harden the report kit was to use it on real work and turn each snag into a
  fix and a test.
- Symlinked roots are normal (a data drive behind a home folder), so every
  path-based lookup (links, workspaces, scopes, builders) has to treat the
  real path and the configured one as the same place.

**Released 0.4.0** on 2026-11-30: on PyPI, and as a GitHub release with
`bunko.pyz` and `install.sh`. **0.4.1** followed on 2026-12-01: styles (colors
and fonts) apart from themes (the page), after setting up documents for a work team
showed one style needed a copy of every theme. **0.4.2**, the same day, gave new
users a first look: what Bunko is, what to ask, and `bunko doc sample`.
**0.5.0** (2026-12-02) replaced the single root with projects and
experiments, found the way git finds a repo, so documents go where the work is.
**0.6.0** (2026-12-03): one server, many folders. Workspaces, saved and added
from any terminal with `bunko FOLDER`, named servers, the sidebar's Workspaces
section and scoped search, and stopping a workspace from the page. See
[Workspaces design](Workspaces-Design.md).
**0.6.1**, the same day: setup happens where the work is. The first run asks
only defaults-or-personalize; each place is set up once, with a suggested
layout read from the repo, and a repo under a set-up folder is asked whether
to keep that setup or have its own.
**0.7.0** (2026-12-04): trying 0.6.1 on a second machine showed
per-repo layouts fight the repo (ignore rules, a PR just to see a document)
and that documents written in an agent's worktree get stranded there. Each
project now gets its own git-ignored `bunko/` folder that Bunko arranges,
always in the main checkout; keeping something in the repo is opt-in
(`bunko doc keep`).
**0.7.1** (2026-12-05): `bunko link --server NAME`, and `BUNKO_SERVER` honored
by `bunko link` and `bunko doc` links, so a script's own server gives its links.
**0.8.0** (2026-12-07): using 0.7 from agent worktrees showed that
git-ignored documents inside a repository get copied, duplicated, and lost
with worktrees. Documents now live in one library outside every repository,
projects are recognized from git with nothing to set up, and workspaces group
projects and folders. See [Library design](Library-Design.md).

**0.9.0** (2026-12-07): the library in the sidebar. Workspace and
Projects sections above Files, with each project's Documents and Worktrees (its
repository's checkouts), named groupings drawn apart from real folders, and
links into the library from `bunko link` and `bunko doc`.

**0.9.1** (2026-12-09): search that fits in a few megabytes. The name index
moved from memory to an SQLite file per server, built by a survey that walks
shallow folders first and indexes crowded folders and collections by their
subfolders' names only: on 2.4 million files, about 40 MB of memory instead
of 1.9 GB. Content search reads kinds of file (Documents, Data, Code,
Everything), PDF, Word, and Excel included, and `--no-index` keeps no index.
The sidebar lists every workspace and reads like a menu, and a workspace's
folders live in its `folders/` in the library, with any of them shown as a
section with an icon. See [Search design](Search-Design.md).
**0.9.2** (2026-12-09): `bunko skill install --claude-dir DIR` installs
`/bunko` into a second Claude Code config folder too, and remembers it.
**0.10.0** (2026-12-18): projects take the shape workspaces have. A project's
documents, notes, and experiments live in its `folders/`, with its settings
above, out of sight. Projects link folders and have sections
(`bunko doc project --link`, `--section`). Older projects keep working until
`--to-folders` moves them, and links to their old addresses still open the
moved files.

**Next.** A security review, then `bunko service` on macOS. `bundle`, the
Reports sidebar section, and the Claude Code plugin are in the
[Roadmap](Roadmap.md)'s backlog.

## What comes next

See the [Roadmap](Roadmap.md) for the next steps (a security review, then
`bunko service` on macOS) and the phases after: "ask your files" and team
use.
