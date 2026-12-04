# Documents

Bunko can make HTML documents as well as show them: pages in a consistent theme,
saved in a predictable place, that open straight from disk and travel as one
file. AI agents use this through the `/bunko` skill. Everything also works by
hand with `bunko doc`.

- [With an agent: /bunko](#with-an-agent-bunko)
- [Settings](#settings)
- [Document kinds](#document-kinds)
- [Projects, experiments, and layouts](#projects-experiments-and-layouts)
- [Themes](#themes)
- [Commands](#commands)
- [Documents built from data](#documents-built-from-data)

## With an agent: /bunko

Install the skill once:

```bash
bunko skill install          # Claude Code (~/.claude/skills) and Codex (~/.codex/prompts)
```

Then, in an agent session, type `/bunko`, or ask for a write-up, status
update, proposal, or review. The agent does the following:

1. **Checks your settings.** The first time, it gives a short overview of what
   it can do and what you can change, then proposes where documents go,
   which layout, and which theme, and saves your answers. It also looks for
   document instructions in your `CLAUDE.md` or `AGENTS.md` that would compete
   with the skill, and offers a replacement. It changes nothing without your
   yes.
2. **Picks a kind of document,** or asks you, and can add a new kind.
3. **Finds the experiment or project, and the file.** If a document with that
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
| `.bunko/doc.json` in any folder | Every document under that folder, for everyone who has it |

A document gets its settings from every scope that covers its folder, and **the
closest one wins**: a setting in `~/work/client/.bunko/` replaces the same
setting from your own file, and one in an experiment's folder replaces both.
Nothing adds up across scopes, so there's always one answer to "which
guidelines apply here?". Kinds and layouts are settled by name, so a folder
can add a document kind without hiding the others. `bunko doc config show --at
FOLDER` lists the scopes in effect there, and `from` says where each setting
comes from. A folder's `.bunko/themes/` holds themes for the documents under it.

| Setting | Default | Meaning |
|---|---|---|
| `experiments` | none | The experiments folder, where new experiments go. A relative path is relative to the folder whose settings set it. (Before 0.5: `root`.) |
| `experiment_layout` | `experiment` | How new experiments are laid out |
| `layout` | `project` | How projects are laid out: where their documents go |
| `theme` | `house` | The page's structure (see [Styles and themes](#styles-and-themes)) |
| `style` | `house` | Colors and fonts |
| `fonts` | `web` | `web` loads the theme's fonts from Google Fonts; `system` uses only fonts already on the reader's computer |
| `guidelines` | well organized, visual, interactive where it helps | Guidelines for every document, ahead of the layout's and the kind's |
| `kinds` | six, see below | Types of document, merged by name across the levels |
| `layouts` | simple, project, experiment | Folder layouts, merged by name |

Change them with the commands, which save to your own file unless you pass
`--scope FOLDER` (or `--project`, the nearest scope at or above the working
folder). Or edit the JSON. A scope can remove a kind or layout by setting it to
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

## Projects, experiments, and layouts

Three words for three things:

| | What it is | Examples |
|---|---|---|
| **Workspace** | A folder Bunko serves | `~/work`, `~/notes` |
| **Project** | A folder marked as one, usually a repo. Its documents go in its **Bunko folder**. | `~/work/app` |
| **Experiment** | A dated folder in an **experiments folder**, with its own code, runs, and documents | `~/work/app/bunko/experiments/20261202_gate-tuning` |

**A project's documents stay out of git.** They go in its Bunko folder,
`bunko/` at the project's top, which ignores itself (it holds a `.gitignore`
with `*`), so nothing in it is tracked and Bunko never edits the repo's own
`.gitignore` or folders. The project's settings go in `.bunko/`, which also
ignores itself. Inside the Bunko folder, Bunko owns the arrangement, so it
never has to fit around the repo's own `docs/` or `data/`:

```
~/work/app/                        project
├── .bunko/doc.json                {"project": true, "home": "bunko", "layout": "bunko", …}   (git-ignored)
└── bunko/                         its Bunko folder (git-ignored)
    ├── docs/                      documents; docs/build/ rebuilds them, docs/data/ holds their files
    ├── notes/                     write-ups, plans, working notes
    └── experiments/               its experiments folder
        └── 20261202_gate-tuning/  experiment (documents in report/)
```

The Bunko folder can also be outside the project (`bunko doc project --home
~/notes/app`), such as a folder you already keep notes or experiments in.
To put a document in the repo itself, where git sees it, copy it there:
`bunko doc keep FILE --to docs/reports` copies it with its files (or a whole
folder, such as a winning experiment's `src/`), and nothing else is moved.

**Worktrees.** An agent often works in a git worktree, its own checkout of
the repo. Git-ignored folders exist only in the checkout that has them, so
the main checkout's `.bunko/` and `bunko/` are the real ones: settings are
read there, and you read documents there, where they stay when the worktree
is deleted. Agents limited to their worktree can't write there with their
own file tools, though, so in a worktree `bunko doc new` gives the agent a
copy of the document in the worktree's own `bunko/` (which also ignores
itself) to write, and puts one in the main checkout for the link. `bunko doc
save FILE` then copies that document, its data folder, and its builder to the
main checkout: only what changed, nothing deleted, nothing else touched. A
copy changed in the main checkout since is left alone and reported.
`bunko doc check` saves too, and `save FOLDER` copies a folder, such as an
experiment's `results/`.

A document goes to the **closest experiment or project** above the folder the
agent works in, found the way git finds a repo. Projects are optional: a
workspace can just have an experiments folder.

**Setting up happens where the work is.** The first `/bunko` ever asks one
thing: use the defaults, or personalize your style, theme, and fonts. A new
project is asked one more: its documents in a `bunko/` folder in it
(the default), or in a folder outside it. After the first document, the
agent says where it was saved, and that you can ask for documents to be saved
elsewhere, organized differently, or kept in the repo. `bunko doc where FOLDER`
shows whether a place is set up: inside a project or an experiment, or under a
folder whose settings name an experiments folder for everything in it (a
folder of many repos). A repo in such a folder is asked once whether to keep
using that setup or have its own; keeping it (`bunko doc follow`) is
remembered in your own settings, so nothing is written into the repo. An
experiments folder in your own settings only covers itself. Projects set up
before 0.7 (documents inside the repo, by the `project` layout) keep working
as they are.

```bash
bunko doc where ~/work/app                         # set up yet? and what's there to go on
bunko doc project                                  # this git repository, documents in its bunko/ folder
bunko doc project ~/work/app --home ~/notes/app    # documents outside it
bunko doc keep bunko/docs/design.html --to docs/   # copy one into the repo
bunko doc config set experiments ~/work/experiments --scope ~/work   # a workspace's experiments folder
```

A layout is a folder's starting point: how a new experiment is named, the
folders and files it begins with, and where each document kind goes. Projects
use the `layout` setting, experiments `experiment_layout`. Agents add files and
folders as the work needs them, and you can rearrange freely. How the work
itself is done (running code, recording runs) belongs in your agent's
instructions, such as a `CLAUDE.md`, not in the layout. Marking a project
never adds files to the repo's own folders: its Bunko folder and a new
experiment get their layout's starter files.

| Layout | Folder | Starts with | Documents | Builders | Document files |
|---|---|---|---|---|---|
| **bunko** | the Bunko folder | `README.md`, `docs/`, `notes/`, `experiments/` | `docs/`; write-ups in `notes/` | `docs/build/` | `docs/data/<document>/` |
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
otherwise a new one starts in the experiments folder. `--in FOLDER` names any
project or experiment by path.

Save a variation as your own layout, leaving the original untouched:

```bash
bunko doc layout add mine --from experiment --data report/assets --guidelines "…"
bunko doc layout use mine --experiments     # for new experiments; without the flag, for projects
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

Styles and themes are found in the closest scope's `.bunko/styles/` or
`.bunko/themes/` first, then further out, then `~/.config/bunko/`, then the
built-in ones.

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
| `bunko doc init --defaults \| --style S [--theme T] [--fonts F] [--experiments F] [--experiment-layout L] [--layout L]` | First-time setup. The look is a choice: it refuses to run without `--defaults` or `--style`. |
| `bunko doc where [FOLDER]` | Whether a place has a home for documents yet, and what's there (its git repository, existing `docs`/`notes`/`reports`/`experiments` folders, README) |
| `bunko doc follow [FOLDER]` | Keep using the setup of the folder above this place (its experiments folder), without asking again. Saved in your own settings. |
| `bunko doc project [FOLDER] [--home F] [--layout L] [--experiments F] [--experiment-layout L]` | Mark a folder as a project (default: the top of this git repository, else this folder), with its documents in its git-ignored `bunko/` folder or in `--home` |
| `bunko doc keep FILE --to FOLDER` | Copy a document (with its files) or a folder from the Bunko folder into the project, where git sees it |
| `bunko doc save PATH…` | From a worktree: copy documents (with their data folders and builders) or folders to the same place in the main checkout, only what changed |
| `bunko doc config show [--at FOLDER]` / `config set KEY VALUE` | Read the settings in effect, and where each comes from; or change `experiments`, `experiment_layout`, `layout`, `theme`, `fonts`, `guidelines` |
| `bunko doc kind list\|presets\|add\|edit\|remove` | Manage kinds |
| `bunko doc layout list\|add\|edit\|remove\|use` | Manage layouts (`add --from L --no-files` leaves out L's starter files) |
| `bunko doc style list\|new\|use` | Manage styles: colors and fonts |
| `bunko doc theme list\|new\|use` | Manage themes: the page's structure |
| `bunko doc new KIND "Title" [--experiment NAME \| --in FOLDER]` | Find the experiment or project (or start an experiment) and the document, never overwriting one. Prints the paths, the guidelines and audience, the document's data folder, and the Bunko link. |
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
