# Features

Everything Bunko does today, by area. The user-facing details, with
screenshots, are in [docs/features.md](../docs/features.md).

## Viewing files

| File types | Viewer | Since |
|---|---|---|
| Markdown | GitHub-flavored, sanitized, with highlighted code, copy buttons, working relative links and images, folded front matter, and an optional outline | 0.1, outline 0.2 |
| HTML | The page itself in a sandboxed frame, with its scripts, styles, and relative assets working, and links inside it tracked in the address bar | 0.1 |
| Images | Fitted, click to zoom, arrow keys to step through the folder | 0.1 |
| Video and audio | The browser's player, plus frame stepping, frame numbers, speed control, and links to an exact moment | 0.1, review tools 0.2 |
| CSV, TSV | A virtualized table that loads in pieces, sorts, and filters, with the delimiter detected | 0.1 |
| JSONL | The same table, with columns from the keys, or as text | 0.2 |
| Word (`.docx`) | A page with headings, lists, tables, images, links, footnotes, and code blocks, with the outline | 0.3 |
| Excel (`.xlsx`) | The table viewer, a tab per sheet, Excel's row numbers, and formatted dates and percentages | 0.3 |
| JSON | Pretty-printed and highlighted | 0.1 |
| PDF | The browser's PDF viewer | 0.1 |
| Code, logs, text | Line numbers, highlighting, and loading in steps for large files | 0.1 |
| Anything else | Sniffed: text shows as text, and binaries get a download card that says why | 0.1 |

## Finding files

- **Name search** (`Ctrl+K`) with ranked results, over an index kept in an
  SQLite file per server. A survey reads shallow folders first; crowded
  folders (over 1,000 entries) and collections (50 or more look-alike
  subfolders) are indexed by their subfolders' names only, within a budget of
  2 million names. `--no-index` reads the folders live instead. *0.1, SQLite
  and survey 0.9.1*
- **Content search** (`Ctrl+Shift+F`) inside files, using ripgrep or a Python
  fallback, by kind of file: Documents (the default), Data, Code, or
  Everything. PDF, Word and Excel are searched by their text. Results open at
  the matching line, highlighted. *0.2, kinds and PDF/Office 0.9.1*
- **Folder tree** with lazy loading and "show more" for huge folders, and
  **galleries** for folders of images and video, with ffmpeg thumbnails. *0.1,
  thumbnails 0.2*

## Personal places

- **Recent** files, **Favorites** with optional nicknames, and **tags**, each
  tag with its own sidebar section. Stored on the server, per Tailscale user.
  *0.3*
- Collapsible sections with a sticky heading for the one you're in. *0.3*

## Living with changing files

- **Live reload** of the open file and folder while the tab is visible, with a
  manual reload for large files. *0.1*
- **Links to everything:** each view has a URL, including a line, a search
  term, a sheet, or a moment in a video. *0.1 to 0.3*

## Reports and links, for people and agents

- **`bunko link PATH`** prints the URL that opens a file in the running
  server that serves it; `bunko servers` lists them. `--public-url` sets the
  address links use, and `bunko link --server NAME` asks one named server.
  *0.4, `--server` 0.7.1*
- **`bunko doc`** makes HTML documents in a consistent theme and folder
  layout: kinds with audiences and guidelines, layouts, the house and brief
  themes, styles (colors and fonts, apart from themes), `check --fix`,
  `restyle`, `sample`, and settings in project, workspace, and folder scopes.
  *0.4, styles 0.4.1, sample 0.4.2, project and workspace scopes 0.8*
- **The `/bunko` skill** for Claude Code and Codex (`bunko skill install`):
  the agent writes the report your way, asks where setting changes apply, and
  hands you the link. `--claude-dir DIR` installs it for a second Claude
  account too. *0.4, `--claude-dir` 0.9.2*

## Workspaces and the library

- **One server, many folders.** `bunko FOLDER` adds a folder to the running
  server (or starts it); `bunko up`, `bunko remove`, and `bunko workspaces`
  manage the saved list, `--temp` serves a folder until the server stops, and
  `--server NAME` runs separate servers. *0.6*
- **The library** (`~/Bunko`): documents, notes, and experiments outside every
  repository, by project (recognized from git, one per repository, whatever
  the worktree) and by workspace. `bunko doc keep` copies a document into the
  repository. *0.8*
- **Library sections in the sidebar:** every workspace and project, each
  project's worktrees, kept out with `--hide-worktrees` or `bunko
  --no-library`. *0.9, every workspace listed 0.9.1*
- **`folders/` and sections.** A workspace's and a project's folders live in
  its `folders/` (folders of its own and links to folders elsewhere), and a
  folder can be shown right under its owner with an icon:
  `bunko doc workspace section`, `bunko doc project --link/--section`, or the
  folder's ⋯ menu. `bunko doc project --to-folders` moves an older project.
  *Workspaces 0.9.1, projects 0.10*

## Access and running

- **Access modes:** open (the default, like `http.server`), Tailscale identity
  behind `tailscale serve` (recommended), or an access token. *0.2*
- **Dotfile protection,** including through symlinks, and refusal of path
  tricks. *0.1* Credential files are hidden even with `--hidden`, serving
  your home folder needs a yes, and `/` is refused. *0.9*
- **Runs anywhere:** in the foreground, in tmux, as a systemd user service
  (`bunko service`), or as a single `.pyz` file. *0.1, service 0.2*

## Interface

- Resizable sidebar, light and dark themes, a phone layout with a drawer,
  keyboard shortcuts, and a Settings panel. *0.1 to 0.2*
