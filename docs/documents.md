# Documents

Bunko can make HTML documents as well as show them: pages in a consistent theme,
saved in a predictable place, that open straight from disk and travel as one
file. AI agents use this through the `/bunko` skill. Everything also works by
hand with `bunko doc`.

- [With an agent: /bunko](#with-an-agent-bunko)
- [Settings](#settings)
- [Document kinds](#document-kinds)
- [The library, projects, workspaces, and experiments](#the-library-projects-workspaces-and-experiments)
- [Themes](#themes)
- [Commands](#commands)
- [Documents built from data](#documents-built-from-data)

## With an agent: /bunko

Install the skill once:

```bash
bunko skill install          # Claude Code (~/.claude/skills) and Codex (~/.codex/prompts)
bunko skill install --claude-dir ~/.claude-work   # also a second Claude Code account's config folder, remembered
bunko skill install --forget-claude-dir ~/.claude-work   # stop updating that one
```

`bunko skill install` follows `CLAUDE_CONFIG_DIR` and `CODEX_HOME` when they're
set, `--agent claude` or `--agent codex` installs for one agent only, and the
folders you add with `--claude-dir` are kept in `~/.config/bunko/skills.json`.
See [cli.md](cli.md#bunko-doc-and-bunko-skill) for every option.

Then, in an agent session, type `/bunko`, or ask for a write-up, status
update, proposal, or review. The agent does the following:

1. **Checks your settings.** The first time, it gives a short overview of what
   it can do and what you can change, then asks one thing: the default look,
   or your own. It also looks for
   document instructions in your `CLAUDE.md` or `AGENTS.md` that would compete
   with the skill, and offers a replacement. It changes nothing without your
   yes.
2. **Picks a kind of document,** or asks you, and can add a new kind.
3. **Finds the project, experiment, or workspace, and the file,** in your
   library. A new project's folder is made on the spot, and the agent asks
   once which workspace the project belongs to. If a document with that
   title exists, it updates that one rather than making a second.
4. **Gives you the Bunko link right away,** so you can watch the document fill
   in.
5. **Writes it, following your guidelines.** Then it checks it with
   `bunko doc check` and fixes what the check finds.

You can change any setting by asking: "put write-ups in notes/", "add a document
kind for weekly updates", "use system fonts". The agent saves the change with the
commands below, so it applies to every later session and every agent.

## Settings

Settings live in scopes:

| File | Applies to |
|---|---|
| `~/.config/bunko/doc.json` | You, everywhere |
| `.bunko/doc.json` in a folder outside any repository | Everything under that folder |
| `bunko.json` in a workspace's library folder | Its settings, and which of its folders are sections |
| `bunko.json` in a project's library folder | That project's settings, and which of its folders are sections |

A document gets its settings from every scope that covers it, and **the
closest one wins**: you, then folder settings above the work (above the
repository, for a project), then the workspace, then the project. Bunko never
writes settings into a git repository.
Nothing adds up across scopes, so there's always one answer to "which
guidelines apply here?". Kinds and layouts are settled by name, so a folder
can add a document kind without hiding the others. `bunko doc config show --at
FOLDER` lists the scopes in effect there, and `from` says where each setting
comes from. A scope's `themes/` and `styles/` folders (in a project's or
workspace's library folder, or a folder's `.bunko/`) hold its themes and styles.

| Setting | Default | Meaning |
|---|---|---|
| `library` | `~/Bunko` | The library folder, outside any git repository |
| `experiments` | none | The experiments folder, where new experiments go. A relative path is relative to the folder whose settings set it (a project's or workspace's `folders/` in the library, say). One in your own settings covers work outside projects and workspaces. (Before 0.5: `root`.) |
| `experiment_layout` | `experiment` | How new experiments are laid out |
| `layout` | `bunko` | How a project's or workspace's library folder is laid out: where its documents go |
| `theme` | `house` | The page's structure (see [Styles and themes](#styles-and-themes)) |
| `style` | `house` | Colors and fonts |
| `fonts` | `web` | `web` loads the theme's fonts from Google Fonts; `system` uses only fonts already on the reader's computer |
| `guidelines` | well organized, visual, interactive where it helps | Guidelines for every document, ahead of the layout's and the kind's |
| `kinds` | six, see below | Types of document, merged by name across the levels |
| `layouts` | bunko, simple, project, experiment | Folder layouts, merged by name |

Change them with the commands, which save to your own file unless you pass
`--scope project` (or `--project`), `--scope workspace`, or `--scope FOLDER`
(a folder outside any repository). Or edit the JSON. A scope can remove a kind or layout by setting it to
`null`. With `/bunko`, the agent asks where a change should apply.

## Document kinds

| Kind | For | Audience | Builder |
|---|---|---|---|
| **results** | What was measured, the numbers, and what they mean | the team | yes |
| **write-up** | A working session: what was decided and done, and why | the team, and you later | no |
| **explainer** | How something works, taught like a lesson | a smart newcomer | no |
| **status** | Progress, next steps, and blockers, on one page | a manager or stakeholder | no |
| **proposal** | The case for a decision: the problem, options, and a recommendation | the people deciding | no |
| **review** | Walking through examples (clips, failures, labels) and what they show | the team | yes |

**Presets** are ready-made kinds that aren't on until you add them:
`comparison` (options scored against criteria), `postmortem` (what went
wrong, why, and what will prevent it, without blame), and `runbook` (step-by-step
instructions for a task or a known problem). See them with
`bunko doc kind presets`.

A kind is defined by:

| Field | Purpose |
|---|---|
| `description` | One line. The agent picks kinds by it. |
| `audience` | Who reads it, which sets the tone and depth |
| `guidelines` | Free text for the agent: what to lead with, length, visuals, interactivity |
| `sections` | The outline a new document starts with |
| `file` | File name pattern, with `{slug}`, `{date}`, and `{kind}`. Default `{slug}.html`, from the title. |
| `place` | The folder inside the project or experiment. Default: the layout decides. |
| `builder` | Whether a script builds the document from data. See [below](#documents-built-from-data). |
| `theme` | A theme for this kind only. Status uses `brief`. |

```bash
bunko doc kind add oncall --preset runbook --audience "whoever is on call"
bunko doc kind add weekly --description "Weekly status for my manager" \
  --guidelines "One page, plain language" --sections "Done,Next,Risks" --theme brief
```

## The library, projects, workspaces, and experiments

| | What it is | Example |
|---|---|---|
| **Library** | The one folder holding your Bunko documents: `~/Bunko` (or `~/BunkoDocs` when `~/Bunko` is a git repository), never inside a repository | `~/Bunko` |
| **Project** | Usually a git repository. Its documents, notes, and experiments live in its `folders/` in the library; a folder elsewhere (a dataset) can be linked there. The repository itself is never written to. | `~/code/app` → `~/Bunko/projects/app/folders/` |
| **Workspace** | Projects (each in one workspace at most) and folders that belong together. Its folders, and its own documents, live in its `folders/` in the library; a folder elsewhere is linked there. | `acme` → `~/Bunko/workspaces/acme/folders/` |
| **Experiment** | A dated folder in an experiments folder, with its own code, runs, and documents | `~/Bunko/projects/app/folders/experiments/20261206_gate-tuning/` |

```
~/Bunko/
├── projects/
│   └── app/
│       ├── bunko.json              which repository it is (path and origin remote), its workspace, its settings
│       ├── styles/                 its own styles, if any
│       └── folders/                what the sidebar shows under the project
│           ├── docs/               documents; docs/build rebuilds them, docs/data holds their files
│           ├── notes/              write-ups, plans, working notes
│           ├── experiments/        made with the first experiment
│           └── clips -> /mnt/data/clips    a folder elsewhere, linked
└── workspaces/
    └── acme/
        ├── bunko.json              settings for everything in it, and which folders are sections
        ├── styles/                 its own styles, if any
        └── folders/                what the sidebar shows under the workspace
            ├── docs/               its own documents
            ├── data/               a folder of its own
            └── experiments -> /mnt/data/experiments    a folder elsewhere, linked
```

**Projects need no setup.** The first document written from inside a git
repository records it as a project and makes its folder in the library; the
agent says where. Every checkout and worktree of the repository is the same
project (Bunko finds the main checkout with `git rev-parse --git-common-dir`),
so a session in an agent's worktree writes to the same files as you, and
nothing is lost when the worktree is removed. A repository that moved is
found again by its `origin` remote. Two repositories with the same folder name
get `app` and `app-2`. A folder without git becomes a project when you say so:
`bunko doc project FOLDER`.

**Projects and workspaces are shaped alike:** settings at the top, out of
sight, and everything else in `folders/`, which the sidebar shows. A folder
elsewhere can be linked in (`bunko doc project --link DIR`), and any folder
there can be a **section**: shown right under the project with an icon of its
own, like Experiments (`--section experiments --icon flask`, or the folder's
⋯ menu in the sidebar).

**Projects made before 0.10** keep their documents at the top of their
folder, shown as Documents, until you move them:
`bunko doc project PROJECT --to-folders` moves everything but the settings
into `folders/`. Links to the old addresses still open the moved files.

**Why outside the repository:** files inside a repository that git ignores
exist only in the checkout that wrote them, and git removes them with a
worktree without a word. Tracked files belong to the code's history. The
library avoids both: one copy, in one place, that git never sees.

**Keeping a document in the repository** is a choice:
`bunko doc keep FILE --to docs/reports` copies it, with its data folder, into
the checkout you're in (a worktree's copy gets committed with its work). The
copy records where it came from, so keeping it again refreshes it and says
what changed; anything else already there is left alone. From then on it's an
ordinary tracked file. A folder, such as an experiment's `src/`, can be kept
the same way.

**Workspaces.** The first document for a project asks, once, whether it
belongs to a workspace: an existing one, a new one (and what else belongs in
it), or none. A project moves to another workspace by being added to it.
Workspace settings apply to its projects, and to every folder it has.

A workspace's folders are what its `folders/` directory holds: folders of its
own, moved or made there, and links to folders elsewhere (`bunko doc
workspace add` makes the link; removing it removes only the link). Its own
documents go there too, in `folders/docs/`. In the sidebar they're under the
workspace's Folders. Any of them can be made a **section** of the workspace
instead: shown right under the workspace with an icon of its own, like
Experiments. Make one from the folder's ⋯ menu in the sidebar, or with
`bunko doc workspace section`; it's saved in the workspace's `bunko.json`
(`"sections": {"experiments": "flask"}`). Bunko's own files (`bunko.json`,
`styles/`) stay out of sight.

```bash
bunko doc where                                     # this folder's project, workspace, and experiments
bunko doc workspace add acme ~/code/app ~/data      # a project, and a folder linked into folders/ (starts the workspace)
bunko doc workspace section acme experiments --icon flask   # a folder shown as a section (--off: back among Folders)
bunko doc workspace list
bunko doc project ~/notes/thesis --alone            # a folder without git, in no workspace
bunko doc new proposal "Shared tracker" --workspace acme
bunko doc keep ~/Bunko/projects/app/folders/docs/design.html --to docs/
```

**Experiments** go in the experiments folder of the project or workspace,
asked for once (the agent suggests `experiments/` in its `folders/`) and
made with the first experiment. An experiments folder in your own settings
covers work outside projects and workspaces only. A document goes to the
**closest experiment or project**: working inside an experiment puts its
documents there.

A layout is a folder's starting point: how a new experiment is named, the
folders and files it begins with, and where each document kind goes. Projects
and workspaces use the `layout` setting (`bunko`), experiments
`experiment_layout`. Agents add files and folders as the work needs them, and
you can rearrange freely. How the work itself is done (running code, recording
runs) belongs in your agent's instructions, such as a `CLAUDE.md`, not in the
layout.

| Layout | Folder | Starts with | Documents | Builders | Document files |
|---|---|---|---|---|---|
| **bunko** | a project's or workspace's library folder | `README.md`, `docs/`, `notes/` | `docs/`; write-ups in `notes/` | `docs/build/` | `docs/data/<document>/` |
| **simple** | `{slug}` | `README.md`, `data/` | top level | `build/` | `data/<document>/` |
| **project** | `{slug}` | `README.md`, `reports/`, `notes/`, `data/` | `reports/`; write-ups in `notes/` | `reports/build/` | `reports/data/<document>/` |
| **experiment** | `{date}_{slug}` | `README.md`, `src/`, `configs/`, `data/`, `runs/`, `results/`, `report/`, `notes/` | `report/`; write-ups in `notes/` | `report/build/` | `report/data/<document>/` |

Each layout also has guidelines for the agent. For example, the experiment
layout asks it to:
- keep the README's status and headline result current;
- save plans as `PLAN.md` and notes in `notes/`;
- build documents from `results/` and `runs/`, and say which runs they used.

`bunko doc new` uses the experiment or project you're in. Otherwise you name an
experiment with `--experiment`: an existing folder whose name ends with the
name's slug is reused, so `gate tuning` finds `20261128_gate-tuning`, and
otherwise a new one starts in the experiments folder. `--workspace NAME`
writes a workspace's own document (in its `folders/`), and `--in FOLDER` any
folder by path.

Save a variation as your own layout, leaving the original untouched:

```bash
bunko doc layout add mine --from experiment --data report/assets --guidelines "…" --scope project
bunko doc layout use mine --experiments --scope project   # for new experiments; without the flag, for documents
```

## Styles and themes

How a document looks is two separate choices:

| | **Style** | **Theme** |
|---|---|---|
| What | Colors and fonts | The page's structure and behavior |
| Built in | `house` | `house` (side contents, for long documents) and `brief` (one column, for short ones) |
| Usually set | Per scope, such as a team's or a client's folder | Per kind: status uses brief, the rest house |

Any style works with any theme. A folder's style colors every kind of document
under it, whichever theme the kind uses.

Both themes have light and dark modes, with a switch on the page that stays in
step with Bunko's own switch when the document is open in Bunko, and print
cleanly with Print → Save as PDF. Under the title, a byline shows the
document's status (**Draft** or **Final**, from `<meta name="bunko:status">`)
and when it was last updated. The house building blocks:

| Block | Use |
|---|---|
| `.takeaway`, `.note`, `.warn`, `.good`, `.bad`, `.analogy` | Callouts; the first `<b>` is the label |
| `table.data` inside `.scroll` | Data tables. Columns sort on click, and `td.num` right-aligns numbers. |
| `figure` with `figcaption`; `figure.pair` | Figures. Any figure with an image, video, chart, or embedded page gets **expand** (a large overlay with side handles for the width) and **open in its own tab**. Add `no-frame` to opt out. |
| `figure.player` | An embedded player, with the same frame |
| `pre` | Code blocks, with a copy button |

### Styles

You don't have to pick colors by hand. Ask `/bunko` for a style and point it
at an example: a brand deck as a PDF, a website, a screenshot. The agent takes
the colors and fonts from it, shows you a sample page, and saves the style
where you want it.

A style is a folder with two files. It needs only the tokens it changes: the
house style's come first on every page, and the style's own override them.

| File | Holds |
|---|---|
| `style.css` | Color and font tokens on `:root`: `--paper`, `--card`, `--ink`, `--muted`, `--line`, `--accent`, `--accent-soft`, `--warm`, `--on-color`, the semantic `--good`, `--info`, `--warn`, `--bad`, `--neutral`, and the fonts `--display`, `--body`, `--mono`. Dark values go under `@media screen and (prefers-color-scheme: dark)` and `@media screen { :root[data-theme="dark"] }`, so printing keeps the light ones. |
| `fonts.html` | The link that loads the fonts. Left out when `fonts` is `system`. |

```bash
bunko doc style new client --scope ~/work/client     # a copy of house's tokens, to edit
bunko doc style use client --scope ~/work/client
bunko doc restyle --style client report/*.html      # switch existing documents; their content stays
```

### Themes

A theme is a folder of plain files:

| File | Holds |
|---|---|
| `template.html` | The page, with `{{title}}`, `{{kicker}}`, `{{summary}}`, `{{contents}}`, `{{sections}}`, `{{provenance}}`, `{{meta}}`, `{{style}}`, `{{script}}`, and `{{fonts}}` |
| `section.html`, `contents-item.html`, `provenance.html` | The repeated pieces |
| `style.css`, `script.js` | Inlined into each document. A theme's CSS uses the style's tokens rather than colors of its own. |
| `theme.json` | `{"extends": "house"}`: this theme adds to house's `style.css` and `script.js` and uses house's files for anything it leaves out. That's how brief works. |

`theme new` starts a theme that **extends** its source, so it keeps getting the
source's improvements and holds only what you add. `--copy` copies every file
instead, for a theme that changes the page itself.

```bash
bunko doc theme new wide --from house                  # extends house; add a style.css with your changes
bunko doc theme new mine --from house --copy           # a full copy, to rework the page
bunko doc theme use wide --scope ~/work/client
```

Styles and themes are found in the project's library folder first
(`~/Bunko/projects/<name>/styles/` or `themes/`), then its workspace's, then the
closest folder scope's `.bunko/styles/` or `.bunko/themes/` and further out,
then `~/.config/bunko/`, then the built-in ones.

Each document carries its own copy of its theme and style, between
`<!-- bunko:theme -->` markers, so it opens anywhere. When a theme improves,
`bunko doc restyle FILE…` replaces that copy with the current one and
leaves the content alone. Put any styles a single document needs in a `<style>`
of its own, outside the markers. To switch a document to a different theme,
render it again.

## Commands

Every command prints JSON.

| Command | Does |
|---|---|
| `bunko doc init --defaults \| --style S [--theme T] [--fonts F] [--library F] [--experiments F] [--experiment-layout L] [--layout L]` | First-time setup. The look is a choice: it refuses to run without `--defaults` or `--style`. |
| `bunko doc where [FOLDER]` | The project (or that it's new), workspace, and experiments folder for work in a folder, and whether to ask about its workspace |
| `bunko doc project [FOLDER] [--name N] [--workspace W \| --alone] [--allow-home]` | Record a folder as a project (default: this git repository), with its folder in the library; put it in a workspace, or in none. FOLDER can also be the project's folder in the library. `--allow-home` is for a project at your home folder, after you agree that everyone who reaches the server sees it. |
| `bunko doc project [FOLDER] --hide-worktrees \| --show-worktrees` | Show only the project's own folders in Bunko, or its repository's checkouts again |
| `bunko doc project [FOLDER] [--link DIR] [--unlink DIR] [--section F [--icon I] [--off]] [--to-folders]` | Link folders into a project's `folders/` (or remove the links), show one of its folders as a section, or move a project made before 0.10 into `folders/` |
| `bunko doc workspace list\|show\|new\|add\|remove [NAME] [PATH…] [--allow-home]` | Workspaces: add or remove projects (a repository, or a project's folder in the library) and folders (linked into its `folders/`); adding a project to another workspace moves it. `--allow-home` as above. |
| `bunko doc workspace section NAME FOLDER [--icon I] [--off]` | Show one of a workspace's folders as a section of its own, with an icon (`folder`, `flask`, `docs`, `database`, `chart`, `box`, `star`); `--off` puts it back among its Folders |
| `bunko doc keep FILE --to FOLDER` | Copy a document (with its data folder) or a folder from the library into the project's repository; again, to refresh the copy |
| `bunko doc config show [--at FOLDER]` / `config set KEY VALUE` | Read the settings in effect, and where each comes from; or change `library`, `experiments`, `experiment_layout`, `layout`, `theme`, `style`, `fonts`, `guidelines` |
| `bunko doc kind list\|presets\|add\|edit\|remove` | Manage kinds |
| `bunko doc layout list\|add\|edit\|remove\|use` | Manage layouts (`add --from L --no-files` leaves out L's starter files) |
| `bunko doc style list\|new\|use` | Manage styles: colors and fonts |
| `bunko doc theme list\|new\|use` | Manage themes: the page's structure |
| `bunko doc new KIND "Title" [--experiment NAME \| --workspace NAME \| --in FOLDER]` | Find the experiment or project (or start an experiment) and the document, never overwriting one. Prints the paths, the guidelines and audience, the document's data folder, and the Bunko link. |
| `bunko doc list [NAME \| FOLDER]` | The documents in an experiment or project, newest first |
| `bunko doc check [--fix] FILE` | Check the contents, links, and paths; `--fix` rebuilds the contents list. Exits 1 on errors. |
| `bunko doc render SPEC -o FILE` | Render a page from a JSON spec, for builder scripts |
| `bunko doc sample [-o FILE] [--theme T] [--style S]` | Write a sample document that shows every building block, in your style: a first look, or a preview while designing a style |
| `bunko doc restyle [--dry-run] [--style S] FILE…` | Update documents to the current version of their theme and style, or switch their style, keeping their content |

Every document carries `<meta name="bunko:…">` tags (kind, theme, style, folder,
status, created, updated), which `list` and the byline read. It also has a collapsed
"How this was made" panel at the end.

## Documents built from data

Kinds with `builder` set, such as results and review, get a script in the
layout's builders folder (`report/build/<name>.py` in the experiment layout).
The script reads your data, makes the tables and figures, and renders the page
through `bunko doc render`. Its paths are relative to itself, so the
folder can move. Rerun it whenever the data changes:

```bash
python3 report/build/speed_vs_accuracy.py
```

For these documents, edit the script, not the HTML. The next build replaces the
page.
