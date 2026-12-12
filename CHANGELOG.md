# Changelog

## Unreleased (0.10.0)

Projects take the shape workspaces have.

- **A project's documents, notes, and experiments live in its `folders/`**
  (`~/Bunko/projects/<name>/folders/`), with its `bunko.json` and `styles/`
  above it, out of sight. New projects start this way. In the sidebar a
  project shows its sections, its Folders, and its Worktrees.
- **Projects link folders and have sections,** as workspaces do:
  `bunko doc project --link DIR` (`--unlink DIR`), and
  `--section FOLDER --icon I` (`--off`), or the folder's ⋯ menu.
- **Projects made before 0.10 keep working as they are,** shown as
  Documents. `bunko doc project PROJECT --to-folders` moves one into the new
  shape, and links to its old addresses still open the moved files.
- `bunko doc project` also takes a project's folder in the library.
- A relative folder setting (`experiments`) in a project's or workspace's
  `bunko.json` is now relative to its `folders/` when it has one.

## 0.9.2

- **`bunko skill install --claude-dir DIR`** also installs /bunko into another
  Claude Code config folder, such as a second account's `CLAUDE_CONFIG_DIR`.
  The folder is remembered, so later installs update it too;
  `--forget-claude-dir DIR` drops it.

## 0.9.1

Search that fits in a few megabytes, content search by kind of file, and a
sidebar that reads like a menu, with a workspace's folders in one place.

- **The index is an SQLite file** in `~/.cache/bunko/index/`, one per server,
  deleted when it stops. On a folder of 2.4 million files the server went
  from 1.9 GB of memory (and an incomplete index) to about 40 MB, with a
  67 MB file and searches in about 50 ms.
- **The index decides how far to read each folder,** walking shallow folders
  first. Crowded folders (more than 1,000 entries) and collections (50 or more
  subfolders that look alike: a sweep's runs, a dataset's clips) are indexed
  with their subfolders' names but not walked into, and a budget of 2 million
  names caps the rest. A 2.4-million-file folder indexes about 400,000 names
  in about 5 seconds. The index also keeps a map of the folders, for search
  and, later, for agents.
- **Content search reads kinds of file:** Documents (the default), Data, Code,
  or Everything, chosen by chips under the search box. The first three read
  the files the index knows, so a search of the documents finishes in a
  fraction of a second instead of stopping at the time limit; Everything
  reads every folder live.
- **PDF, Word and Excel are searchable by their text,** extracted once and
  cached; PDFs need `pdftotext`.
- **`--no-index`** keeps no index: name search then reads the folders for a
  few seconds per search.
- **The sidebar lists every workspace** under a Workspaces section, in place
  of one workspace at a time with a picker, and every section and grouping
  indents what's inside it, Files included.
- **A workspace's folders live in one place:** `workspaces/<name>/folders/`
  in the library, holding folders of its own and links to folders elsewhere.
  `bunko doc workspace add` links a folder there (it used to list it in
  `bunko.json`; listed folders still show), and a workspace's own documents
  go there too. Its `bunko.json` and `styles/` no longer show in the sidebar.
- **Workspace sections:** any of a workspace's folders can be shown right
  under the workspace with an icon of its own, from the folder's ⋯ menu or
  `bunko doc workspace section`.
- **The sidebar reads like a menu:** section headings are small uppercase
  labels with their arrow on the right, and groupings (a workspace, Projects,
  a project, Worktrees, Folders) are full-size items with their own icons.
  Rows are a little taller.
- **Each file is indexed once:** library folders inside a served folder (a
  repository, a workspace's folder), or that a served folder links to at its
  top, no longer add a second copy.

## 0.9.0

Your workspaces and projects in the sidebar.

- **Workspaces and Projects sections.** Above Files, like Recent and
  Favorites: the workspace you last picked (▾ switches), with its Documents,
  Projects, and Folders; and every project. They're names, drawn as headings;
  Documents, each worktree, and each folder are real files.
- **A project's Worktrees:** its repository's main checkout and every other
  `git worktree`, appearing and going as they're added and removed. A project
  without git shows its own folder. Keep a
  repository out with `bunko doc project PATH --hide-worktrees`, or the whole
  library with `bunko --no-library`.
- **Links into the library.** `bunko doc` and `bunko link` links to library
  documents and repository files now open in any running server.
- Name and content search cover documents, workspace folders, and each
  repository's main checkout.
- **Your home folder needs a yes; `/` is refused.** `bunko ~` asks before
  serving your home folder (`--allow-home` skips the question), and
  `bunko doc workspace add` and `bunko doc project` refuse it without
  `--allow-home`. The filesystem root, and folders like `/home` that hold
  every home folder, are never served.
- **Credential files are hidden everywhere** (`*.pem`, `*.key`, `id_rsa*`,
  `credentials*.json`, …), even with `--hidden`.
- The served folders' heading is always **Files** (it said "Workspaces" with
  several), and their rows use the folder icon.
- Served folders can't be named with a leading `_`, which the library's paths
  use.

## 0.8.0

Your documents in one library, outside every repository.

- **The library.** Documents, notes, and experiments live in one folder,
  `~/Bunko` (or `~/BunkoDocs` when `~/Bunko` is a git repository, or one you
  choose with `bunko doc init --library`), never inside a git repository:
  `projects/<name>/` for each project, `workspaces/<name>/` for each
  workspace.
- **Projects need no setup.** The first document from inside a git repository
  records it and makes its library folder. Every checkout and worktree of the
  repository is the same project, so agents in worktrees write to the same
  files, and nothing is lost when a worktree is removed. A repository that
  moved is found by its `origin` remote. Nothing is written into the
  repository; its settings live in its library folder (`bunko.json`,
  `--scope project`). `bunko doc project FOLDER` records a folder without git.
- **Workspaces** group projects (one workspace each) and other folders:
  `bunko doc workspace list|show|new|add|remove`. Their settings
  (`--scope workspace`) apply to their projects and folders, and
  `bunko doc new --workspace NAME` writes a document about several projects.
  `/bunko` asks once per project which workspace it belongs to.
- **Experiments** folders are asked for once per project or workspace (the
  suggestion is `experiments/` in its library folder) and made with the first
  experiment. One in your own settings covers work outside projects and
  workspaces only.
- **Keeping a document in the repository:** `bunko doc keep FILE --to FOLDER`
  copies it with its data folder into the checkout you're in, and records its
  source, so keeping it again refreshes the copy and says what changed.
- `bunko doc check`: a link to a missing file is a warning, not an error
  (images and other embedded files still are).
- Removed with 0.7's in-repository folder: the `bunko/` and self-ignoring
  `.bunko/` folders in repositories, worktree copies and `bunko doc save`,
  `bunko doc follow`, and `project --home`. `bunko doc new --workspace` now
  names a workspace (its old meaning, an experiment, is `--experiment`).
  Folder settings (`.bunko/doc.json`) still apply, and can be changed, outside
  repositories.

## 0.7.1

- `bunko link --server NAME` asks that named server for the address, and
  `bunko link` and the links `bunko doc` prints follow `BUNKO_SERVER`, like
  the other commands. Before, they asked every running server and took the
  one serving the path most closely, so a script's own server and your main
  one serving the same folder could give either address. `bunko servers`
  shows each server's name.

## 0.7.0

Each project's documents in its own git-ignored Bunko folder.

- **The Bunko folder.** A project's documents, notes, and experiments go in
  `bunko/` at its top, which git ignores (it holds its own `.gitignore`), so
  nothing Bunko writes is tracked and the repo's own folders and `.gitignore`
  are never touched. Bunko owns the arrangement inside it (`docs/`, `notes/`,
  `experiments/<date>_<slug>/`: the new `bunko` layout, now the default for
  projects), so there's no layout to fit around the repo. A new project is
  asked one thing: documents in its `bunko/` folder, or in a folder outside it
  (`bunko doc project --home FOLDER`). A project's `.bunko/` settings folder
  ignores itself too, when Bunko makes it.
- **Keeping a document in the repo** is a choice: `bunko doc keep FILE --to
  FOLDER` copies it, with its files, or a whole folder such as an experiment's
  `src/`, into the project.
- **Worktrees.** The main checkout's Bunko folder is the real one, whichever
  worktree a session runs in, so documents end up where you look and outlive
  the worktree. Agents whose file tools are limited to their worktree write
  a copy in the worktree's own (git-ignored) `bunko/`, and `bunko doc save
  FILE` copies just that document, its data folder, and its builder to the
  main checkout, only what changed; `bunko doc check` saves too. A copy
  changed in the main checkout meanwhile is never overwritten.
- **The look is always asked.** `bunko doc init` refuses to run without
  `--defaults` or `--style`, and `/bunko` asks again rather than assume
  defaults, even in background sessions.
- `bunko doc layout add --from L` warns when L's starter files (a README
  naming its folders) may no longer match a changed arrangement; `--no-files`
  leaves them out.
- Projects set up before 0.7 keep their documents where they are.

## 0.6.1

Setting up where the work is.

- **Setting up where the work is.** The first `/bunko` asks one thing: use
  the defaults, or personalize your style, theme, and fonts (`bunko doc init`
  with no options saves the defaults, so it isn't asked again). Each place is
  set up when it's first used, with a suggestion you take or change: it finds
  the project the session's work is about, not just the folder it started
  in (a git repository's top folder, or, without git, the folder that holds
  the work), reads it (its top level, README, docs, existing notes, reports,
  and experiments folders), and proposes a layout that fits, saved in that
  place so no session asks again. `bunko doc where FOLDER` says whether a
  place is set up and what's there. An experiments folder set in a folder
  above covers everything under it; one set only in your own settings
  covers just itself.
- A repo inside a folder that's set up (one whose settings name a shared
  experiments folder) is asked once: keep using that setup, or set up its
  own. Keeping it (`bunko doc follow`) is remembered in your own settings,
  without writing anything into the repo.
- `bunko doc project` marks the top of the git repository by default, not
  the folder you're in.

## 0.6.0

One server, many folders.

- **Workspaces.** Bunko can serve several folders at once, each as a
  workspace under a short name from its own (`bunko ~/notes ~/work`, or `-d`
  for each), and every URL starts with that name: `/#/work/notes/plan.md`.
  With one folder the app looks as before. Old links, and root-absolute links
  inside served pages, still open in the right folder. Search, content
  search, favorites, recent files, tags, and `bunko link` cover every
  workspace; saved places move under the first workspace on their own.
- **One server, many folders.** `bunko` in a folder starts your server if it
  isn't running, or adds the folder to the one that is, and prints its link.
  Workspaces are saved, so `bunko up` brings them all back; `bunko remove`
  and `bunko workspaces` manage them, and `--temp` serves a folder only until
  the server stops. The running server picks up changes from its saved list,
  which only you can write, so folders are never added through the web page.
  `--server NAME` runs separate servers, each with its own port, workspaces,
  and access settings; each `bunko service` is its own named server. Options
  can come anywhere on the command line.
- With several workspaces, the sidebar lists them under **Workspaces**, each
  showing the folder it serves on hover, and the search box offers **Only in**
  the workspace you're in, for names and contents alike (`?in=NAME` in the
  API). Recent files and favorites from other workspaces show which they're
  in.
- **Stop serving a workspace from the page:** hover it in the sidebar and
  click × twice. On a server only this machine reaches, anyone may; behind
  Tailscale or a token, only the server's owner (`--owner LOGIN`, by default
  the first `--allow-user`). Adding a workspace stays a command-line action.
- `/bunko` offers to serve a project or experiments folder that no server
  serves yet, after saying who would be able to read it.
- A plain `bunko` start says how to reach it: the exact `ssh -L` command to
  forward the port from your laptop (it notices when you're on a remote
  machine over SSH), and one line each for the other ways to run it: your
  tailnet with named people, a token, or every network.
- Styles can come from an example: point `/bunko` at a PDF, a website, or an
  image, and it makes a style from its colors and fonts, then shows a sample
  page before saving it.

## 0.5.0

Projects and experiments: documents go where the work is.

- **Projects and experiments.** A document goes to the closest experiment or
  project above where the agent works, found the way git finds a repo:
  - a **project** is a folder marked as one (`bunko doc project`), usually a
    repo; its documents go inside it, by its layout, and every session there
    finds the same settings;
  - an **experiment** is a dated folder in an **experiments folder**, which a
    workspace or a project sets (`experiments`).
  Projects are optional, and marking one adds no files to it. `bunko doc new`
  takes `--experiment NAME` or `--in FOLDER`; `layout use --experiments` sets
  the layout for experiments.
- Renamed: `root` is now the experiments folder (`experiments`), and the
  layout it used is `experiment_layout`; `--workspace` is `--experiment`.
  Older settings and flags keep working and mean what they did.

## 0.4.2

A first look for new users.

- **A first look.** `bunko skill install` explains what Bunko is (a file
  server, and a writer for AI agents), with prompts to try and the settings
  you can change by asking: style, theme, document kind, layout, and scope.
  The first `/bunko` run opens with a short overview and offers a sample.
  The server suggests the skill when it isn't installed.
- **`bunko doc sample`** writes a sample document with every building block,
  in your style: a first look, or a preview while designing a style.
- `bunko doc init --style`.
- The `/bunko` skill's description leads with what it makes, since the skill
  menu shows only its first words.
- The house theme no longer ends each section with a "↑ contents" link; the
  side contents is always in reach.

## 0.4.1

Styles: colors and fonts, chosen apart from the page's structure.

- **Styles: colors and fonts, apart from themes.** A style (`bunko doc style
  new|use|list`) sets the color and font tokens; a theme sets the page's
  structure. Any style works with any theme, so one style per folder colors
  every kind of document, house or brief. `restyle --style NAME` switches
  existing documents without touching their content. House's colors moved
  into the built-in house style; documents look the same.
- `bunko doc theme new` makes a theme that extends its source, so it keeps
  getting improvements; `--copy` copies every file as before.
- Printing uses the style's light colors, and dark colors apply only on
  screen.

## 0.4.0

A companion for AI agents: links to any file, and HTML documents written your
way.

- **`bunko link PATH`** prints the URL that opens a file or folder in the
  running Bunko that serves it, with `--line N` for text files, including
  files reached through a symlinked folder. `bunko servers` lists the running
  servers. Scripts and AI agents can now end with a link. `--public-url` sets
  the address it uses for servers behind a proxy; under `--allow-user`, Bunko
  uses your Tailscale HTTPS name.
- **`bunko doc`** makes HTML documents (results reports, status updates,
  explainers, proposals, and more) in a consistent theme and folder layout,
  and checks them. See docs/documents.md.
  - **Kinds:** results, write-up, explainer, status, proposal, and review,
    each with an audience and guidelines; presets add comparison,
    postmortem, and runbook.
  - **Layouts:** simple, project, and experiment. Each starts a workspace
    with a README, and keeps builders and each document's files in their own
    folders.
  - **Themes:** house (side contents) and brief (one column). Both have a
    Draft/Final byline, a light/dark switch that follows Bunko's, print
    styles, code blocks with copy, callouts, and sortable tables, and any
    figure with media expands into a resizable overlay or opens in a tab.
    `fonts: system` avoids web fonts.
  - **Settings in scopes:** your own file, and a `.bunko/` in any folder for
    the documents under it; the closest scope wins. Settings are in
    `doc.json`. Every change takes
    `--scope user|FOLDER`, and `config show --at FOLDER` says where each
    setting comes from.
  - `check --fix` rebuilds the contents; `restyle` moves documents onto the
    current version of their theme without touching their content; `render`
    builds a page from a JSON spec, for builder scripts.
- **`/bunko`** for Claude Code and Codex, installed with `bunko skill
  install`. The agent picks or asks for the kind of document, finds or creates
  the workspace, hands you the link at once, writes the document following
  your guidelines, and checks it. It asks where a settings change should apply,
  offers on its first run to replace competing report rules in `CLAUDE.md` or
  `AGENTS.md` (with your approval), and keeps the code behind any number it
  computes in the workspace.
- Fix: a symlinked file is served with the type its own name implies, not its
  target's. Content-addressed caches such as DVC's link `clip.mp4` to an entry
  with no extension, which came back as `application/octet-stream`.
- Fix: a favorite or tag added right after the page opened could vanish from
  the sidebar, when the page's slower first load of places arrived after it.

## 0.3.0

- **Renamed from shelf to Bunko.** The command and package are `bunko`, its
  files live in `~/.config/bunko` and `~/.cache/bunko`, and its URLs sit under
  `/__bunko/`.
- **Recent files, favorites, and tags** at the top of the sidebar. Star and tag
  buttons sit in the top bar, and each tag gets its own section. Sections
  collapse, and the heading of the section you're in sticks to the top as the
  sidebar scrolls. Stored on the server per served folder, and per person under
  `--allow-user`.
- **Nicknames for favorites,** shown in place of the file name with the full
  path beside it. Set them when starring, from the star again, or with ✎ in the
  sidebar.
- **Word and Excel files.** `.docx` opens as a page with headings, lists,
  tables, images, footnotes, and an outline. `.xlsx` opens in the table viewer
  with a tab per sheet and Excel's row numbers. Both are converted on the server
  with the standard library. Older `.doc` and `.xls` files explain why they
  don't open.
- **Listens on 127.0.0.1 by default,** so a new server is private to its machine.
  Reaching it from elsewhere takes `-b`, an SSH tunnel, or Tailscale Serve.
- A new color palette, in light and dark.
- DOMPurify updated to 3.5.0, for its sanitizer security fixes.
- Paging through files with the arrow keys doesn't count toward Recent.
- Dropped browser connections no longer print tracebacks.
- Bunko's first write endpoint (`/__bunko/api/places`), protected against
  cross-site requests. The served folder is still never written.

## 0.2.0

- **Access control:**
  - Tailscale identity (`--allow-user`, behind `tailscale serve`).
  - Access tokens (`--token`, `bunko token`) with a sign-in page, an
    `HttpOnly` cookie, rotation without restart, and Bearer support for scripts.
  - A warning at startup when the server is open to the network.
- **Search inside files**, using ripgrep or a Python fallback. Results open the
  file at the matching line, highlighted.
- **Video review tools:** frame stepping, frame numbers and frame rate from
  ffprobe, speed control, keyboard shortcuts, and links to an exact time
  (`?t=`).
- **Thumbnails** for large images and video posters, generated by ffmpeg and
  cached.
- **JSONL as tables,** with a switch to show them as text.
- **Outline beside Markdown,** optional and remembered.
- **Settings panel:** theme, viewer options, keyboard shortcuts, and who you're
  signed in as.
- **`bunko service`:** install, inspect, and remove systemd user services.
- **Links into files:** `?line=` and `?q=`.
- Fix: natural sort now compares names without their extension first, so
  `clip.mp4` sorts before `clip2.webm`.
- The command line moved to `bunko.cli`.

## 0.1.0

- First version: a browser UI for a folder, with Markdown, HTML,
  images, video, CSV and TSV tables, PDF, code, and text viewers, name search,
  live reload, dotfile protection, and range requests.
