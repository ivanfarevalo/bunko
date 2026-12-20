# Design: the library, projects, and workspaces

Status: **agreed 2026-12-06** with Ivan, after review (settings and "Other
folders" settled 2026-12-07). Replaces the in-repo Bunko folder of 0.7. Built:
the library in 0.8, the browser sections in 0.9, a workspace's `folders/` and
sections in 0.9.1, projects' `folders/` in 0.10.

## Why

0.7 put each project's documents in a git-ignored `bunko/` folder inside its
repository. Using it from agent sessions on a real project showed that
ignored files inside a repository are the problem:

- **Ignored files exist only in the checkout that wrote them.** A session in
  a git worktree has its own `bunko/`, so 0.7 copied documents between the
  worktree and the main checkout. `bunko doc check` did it silently, even
  when the check failed, and agents copied other documents into the worktree
  to clear link errors, leaving stale copies to conflict later.
- **Ignored files are lost with the worktree.** Git and Claude Code remove a
  worktree with `git worktree remove --force`; ignored files "don't count",
  so nothing warns. Claude Code removes a helper agent's worktree as soon as
  the agent finishes if `git status` is clean, which ignored files never
  change. A test agent's document was deleted this way.
- **No hook can prevent that.** Claude Code's `WorktreeRemove` hook runs only
  for worktrees a custom `WorktreeCreate` hook made; its own git worktrees are
  removed with nothing to intercept. A Stop hook or a PreToolUse hook can make
  the agent ask first, but only for the cases they see.

What agents may write, tested 2026-12-04 and 2026-12-05 with Claude Code:

| Who | Its worktree | The main checkout | Outside the repository |
|---|---|---|---|
| A session working in a worktree | yes | **no** (Write and Edit refuse, even through a link) | **yes** |
| A helper agent isolated in a worktree | yes | no | **no** |
| Either, through the shell | yes | yes | yes |

## The idea

Documents live in **one library folder, outside every repository.** Every
session, in a main checkout or any worktree, writes to the same path. There's
nothing to copy, promote, or lose, and git never sees it. A document someone
wants in the repository is copied there on request, and from then on it's an
ordinary tracked file that git handles like code.

| Word | What it is |
|---|---|
| **Library** | The one folder holding all of a person's Bunko documents: `~/Bunko`, or `~/BunkoDocs` if `~/Bunko` is a git repository. Never inside a repository. |
| **Project** | Usually a git repository. Its documents, notes, and experiments live in the library, in `projects/<name>/`. The repository itself is untouched. |
| **Workspace** | A name and a list: projects, and other folders from anywhere on disk, that belong together. Not a folder. Its own documents (about several projects) live in `workspaces/<name>/`. |
| **Folder** | Any other folder a workspace includes: a data drive, an experiments folder, notes. |
| **Worktree** | A git worktree of a project, found with `git worktree list`. Shown in the project; documents never live in one. |
| **Experiment** | A dated folder in an experiments folder, as today. A project's experiments live in its library folder. |

```
~/Bunko/                              the library
├── projects/
│   ├── kibitz/
│   │   ├── bunko.json                which repository it is; its layout, kinds, guidelines
│   │   ├── docs/                     documents (docs/build, docs/data as in 0.7's bunko layout)
│   │   ├── notes/
│   │   └── experiments/20261206_quick-test/   made with the first experiment
│   └── app-2/                        a second repository also called app
└── workspaces/
    └── acme/
        ├── bunko.json                its projects and folders
        ├── docs/                     documents about several of its projects
        └── experiments/              made with its first experiment
```

(Since 0.9.1 for workspaces and 0.10 for projects, everything but `bunko.json`
and `styles/` lives in a `folders/` directory: `projects/kibitz/folders/docs/`,
`workspaces/acme/folders/experiments/`, and links to folders elsewhere. A
workspace is a folder in the library after all. See
[In the browser](#in-the-browser).)

## Projects

**Recognized from git, wherever the session is.** Bunko finds the repository
of the folder a command runs in (its main checkout, through
`git rev-parse --git-common-dir`, so every worktree maps to the same
project), and looks it up in the library: each project's `bunko.json`
records the main checkout's path, and its `origin` remote. A repository that
moved is found by its remote and its new path recorded. Without git, the
agent decides the project's top folder, as in 0.6.1.

**Set up without a setup question.** The first document for a new project
creates its library folder and tells the user, once, where it is and that
nothing was written into the repository. Names come from the repository's
folder; a name already taken by another repository gets `-2`, `-3`.

**One question, once: its workspace.** When a project is in no workspace, the
agent asks at its first document, without holding the document up:

> "analytics isn't in a workspace yet. Is it part of one?
> 1. Acme (with toolkit, player)
> 2. A new workspace: what's it called, and what else belongs in it (other
>    repositories, a data folder)?
> 3. No, it stands alone."

The answer is saved in the project's `bunko.json`, so "stands alone" is never
asked again, and the reply ends with the workspace's link, where it can be
changed later.

**Settings** live with the documents, never in a repository:

| Level | File | Holds |
|---|---|---|
| You | `~/.config/bunko/doc.json` (as today) | the look, general guidelines, where the library is |
| Workspace | `~/Bunko/workspaces/<name>/bunko.json` | its projects and folders, and settings for everything in it |
| Project | `~/Bunko/projects/<name>/bunko.json` | which repository it is, its workspace, its layout, kinds, guidelines |

The closest wins: project, then workspace, then you.

Folder scopes (a `.bunko/` in a folder, such as `~/Acme/.bunko`) are still
read, so existing setups keep working, but nothing new is saved in one:
workspace settings do that job. (Changed while building 0.8: folder settings
can still be changed outside repositories. See
[Decided after review](#decided-after-review).)

## Documents

- `bunko doc new` resolves the project and writes in
  `~/Bunko/projects/<name>/` (its `folders/` since 0.10), by its layout. From a worktree it's the same
  path, so the link and the file are the same for every session.
- **Helper agents isolated in a worktree can't write there.** The skill tells
  them to return their content to the session that started them, which
  writes it.
- **Two sessions editing one document:** Claude Code's Write and Edit already
  refuse a file that changed since it was read, so Bunko adds nothing.
- **Keeping a document in the repository:** `bunko doc keep FILE --to FOLDER`
  copies it, with its data folder, into the checkout the session is in (a
  worktree's copy gets committed with the rest of its work). The copy
  records its source in a `<meta name="bunko:kept-from">`, and running `keep`
  again refreshes it, showing what changed. One-way and on request: never a
  live link.
- **Links** from a library document to a tracked file in the repository
  point at the main checkout. A link to a file missing there is a note, not
  an error, and is never "fixed" by copying.
- Writing straight into a repository folder is still possible
  (`bunko doc new --in FOLDER`), as a plain tracked file Bunko doesn't
  manage.

## Workspaces

A workspace is a saved list in the library (`workspaces/<name>/bunko.json`):

```bash
bunko doc workspace new acme
bunko doc workspace add acme ~/Acme/analytics ~/Acme/toolkit         # projects
bunko doc workspace add acme /mnt/data/acme/experiments             # a folder
bunko doc workspace remove acme ~/Acme/toolkit                       # the list only
```

(Since 0.9.1, `workspace add` puts a link to a folder in the workspace's
`folders/`, and `remove` takes the link out; the folder itself never moves.
Projects are still listed in `bunko.json`.)

**A project belongs to one workspace at most.** Related work shares a
workspace, and nothing foreseen needs a project in two; adding it to another
moves it. Documents about one project go to the project, those about several
to their workspace.

### In the browser

Built in 0.9. The sidebar gets sections like Recent and Favorites, above
Files:

```
Recent
Favorites
Workspaces 2
  ◇ Acme                      the first with something in it starts open
    Documents                 ~/Bunko/workspaces/acme
    Projects 2
      analytics
        Documents             ~/Bunko/projects/analytics
        Worktrees 2
          main       master   the main checkout
          quick-test quick    from git worktree list; appears and goes live
      toolkit
    Folders 1
      experiments
  ◇ kibitz
Projects 3                    every project, in a workspace or not
Files                         the served folders ("Other folders")
```

- **Names look like headings; folders look like files.** A workspace,
  Projects, a project, Worktrees, and Folders are groupings, drawn in the
  muted heading style with no folder icon, and aren't links. Documents, each
  worktree, and each folder are real folders: links, with the file tree
  below them. (Since 0.9.1 groupings are full-size rows with icons of their
  own, so the sidebar reads like a menu; they still aren't links.)
- **A project appears in both places**, under its workspace and under
  Projects. Bunko is read-only, so showing it twice is harmless.
- **Worktrees, not "Code":** the main checkout is the first worktree. A
  project without git shows its own folder, under its name, instead.
- **Paths** no served folder can have (their names never start with `_`):
  `_projects/<project>/folders/<folder>/…`,
  `_projects/<project>/worktrees/<tree>/…`,
  `_projects/<project>/folder/<name>/…` (a project without git),
  `_workspaces/<name>/folders/<folder>/…`, and
  `_projects/<project>/documents/…` and `_workspaces/<name>/documents/…` for
  what's at the top of the library folder (a project from before 0.10, or a
  workspace's older files). Breadcrumbs show the project or workspace as a
  name, not a link.
- **Every server shows its owner's library**, refreshed every two seconds;
  `--no-library` turns it off, and `bunko doc project --hide-worktrees`
  keeps one repository out. The running server records these folders, so
  `bunko link` and `bunko doc` links reach them.
- **Guards**, since agents write the library: no folder named in it (a
  project's repository or folder, a workspace's folders) may be `/` or a
  folder holding the home folder. The home folder itself is allowed after a
  yes (agreed 2026-12-07: handy on a laptop): `bunko ~` asks in the terminal,
  and the `bunko doc` commands that record a folder refuse it without
  `--allow-home`, so the agent asks the user first. `bunko.json` is hidden.
- **A workspace's folders are one directory** (0.9.1):
  `workspaces/<name>/folders/`, holding folders of its own and links to
  folders anywhere on disk, which stay where they are. Its own documents go
  there too. The sidebar shows them under Folders; `bunko.json` and `styles/`
  beside it stay out of sight, and a workspace's Documents row shows only
  for older files still at its top. Before 0.9.1 a workspace listed folders
  in its `bunko.json` (`"folders"`); those still show.
- **Projects are shaped the same** (0.10): `projects/<name>/folders/`
  holds docs/, notes/, experiments/ and linked folders, with `bunko.json`
  and `styles/` above it out of sight, and sections work the same. A project
  made before 0.10 keeps its documents at the top (shown as Documents) until
  `bunko doc project --to-folders` moves them; links to the old addresses
  (`_projects/<p>/documents/<folder>/…`) lead to the moved files. Relative
  folder settings (`experiments`) count from `folders/` when there is one.
- **Sections** (0.9.1): any of a workspace's folders can be shown right
  under the workspace, with an icon of its own, instead of under Folders,
  for what the workspace is mostly about (its experiments, say). Made from
  the folder's ⋯ menu (on a server only this machine reaches, or for its
  owner) or `bunko doc workspace section`, and saved in the workspace's
  `bunko.json` (`"sections": {"experiments": "flask"}`), so every server
  shows it.
- Search covers documents, workspace folders, and each main checkout (not the
  other worktrees, which would repeat it). A workspace folder that a served
  folder already reaches, inside it or through a link at its top, is searched
  there, once.

**Experiments** in a project or a workspace start in its library folder,
`experiments/<date>_<name>/` (in its `folders/` since 0.9.1 for workspaces
and 0.10 for projects). The folder is made with the first experiment,
not before, and the agent asks once where experiments should go, suggesting
that one. Layouts stay defaults: any arrangement can be saved instead.

**Hidden everywhere:** dotfiles and dot-folders, as today, and credential
files (`*.pem`, `*.key`, `id_rsa*`, `credentials*.json`, `*.p12`) in every
workspace. Search skips `node_modules`, `__pycache__`, `site-packages`, and
`venv`.

### Workspaces and servers

**One server shows all your workspaces,** each a grouping under Workspaces.
A separate named server (`bunko --server NAME`) is for a different access
rule, such as a team server on the tailnet; each person runs their own.
Quick serving stays as it is: `uvx bunko FOLDER` with no Bunko running serves
that folder, `bunko --temp FOLDER` adds one for this run only, and
`bunko --server NAME FOLDER` starts a separate server on its own port.

## Setup, after this

1. First run, once: use the defaults, or personalize the look (as 0.6.1).
2. The library: `~/Bunko`, or `~/BunkoDocs` when `~/Bunko` is a git
   repository (Bunko's own source, say), or a folder the user names. Bunko
   adds it to the server so links work.
3. A new project: no setup question. The agent says where its documents
   went, and asks once which workspace it belongs to, if any.
4. A first experiment: where experiments go, with a suggestion.

## Moving from 0.7 and earlier

- **0.7 projects with `bunko/` inside the repository:** no migration (only
  Ivan used 0.7; he moves his by hand). Bunko ignores them.
- **Projects with the 0.5 `project` layout** (documents in the repository's
  own folders, tracked): they're tracked files already, so they stay. New
  documents go to the library unless `--in` says otherwise.
- **Folder scopes and experiments folders** (`~/Acme/.bunko`,
  `experiments` settings) keep working unchanged. A workspace can list such
  an experiments folder as one of its folders.
- `bunko doc save`, the worktree copies, and `main_copy` are removed.

## Phases

1. **0.8, the library and workspaces' lists.** The library and its guard;
   projects recognized from git and recorded in the library; project settings
   in `bunko.json`; documents in the library from any checkout; experiments
   made when first needed, asked once; `keep` remembering its source; links
   to the repository as notes; named workspaces as lists, with
   `bunko workspace` commands and the once-per-project question; 0.7's
   in-repository folder and worktree copying removed; the skill and docs.
2. **0.9, workspaces in the browser.** The workspace section with its
   picker, Projects (Documents, Worktrees), Folders, and Documents; Files for
   served folders; credential files hidden; search skipping heavy folders.
   (0.9.1 lists every workspace instead, and the picker is gone.)

## Decided after review

- `bunko FOLDER` while your server runs adds the folder to it, as since 0.6;
  it shows loose under "Other folders" until it's put in a workspace or
  removed.
- A project is in one workspace at most (2026-12-07), so there's no question
  of whose settings apply.
- While building 0.8: folder settings (a `.bunko/doc.json`) can still be
  changed outside repositories, since the problem was only ever writing into
  repositories; the workspace commands are `bunko doc workspace …` until 0.9
  settles the names of today's served folders; an experiments folder in the
  user's own settings covers only work outside projects, repositories, and
  workspaces.
- 0.9, agreed 2026-12-07: repositories are shown by default; projects are
  listed under Projects as well as their workspace; one workspace at a time,
  with a picker (replaced in 0.9.1 by listing every workspace); groupings
  drawn as named sections, distinct from folders;
  a project's checkouts are all "Worktrees", the main one first, instead of
  a separate "Code".
- The library's guard names the repository it found. Found while checking:
  `~` itself was a git repository with no commits (a stray `uv init` from
  2025-11-02), which made every folder in it look like part of a repository.
