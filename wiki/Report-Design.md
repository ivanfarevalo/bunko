# Design: reports (`/report` and `bunko report`)

**Renamed 2026-11-30:** `/report` is now `/bunko`, `bunko report` is
`bunko doc`, and `report.json` is `doc.json`, because most of what it makes
isn't a report. This page keeps the original names where it records the
decisions as they were made; [docs/documents.md](../docs/documents.md) has
the current ones.

Status: agreed 2026-11-28; phase 1 built and its defaults polished the same day. docs/documents.md describes what's built; this page records the decisions. Phases are at the end. Change this page
when a decision changes, and say why.

## What it's for

Typing `/report` in an agent session (Claude Code, Codex, or any agent that reads
skill files) writes up the work at hand as an HTML report, in a consistent style,
in the right place. Then you get the Bunko link to read it. The link comes early,
so you can watch the report fill in through live reload.

It formalizes a practice that already works by hand: reports written from
instructions in `CLAUDE.md`, a shared stylesheet, and a fixed folder layout. What
it adds:

- **Consistency:** no rebuilding the page from scratch each session.
- **One trigger:** `/report` instead of explaining what you want each time.
- **Portability:** your conventions become settings anyone can change, and
  other agents can use them.
- **A dependable last step:** the link.

## Principles

1. **The agent writes; the tool does the mechanics.** Content, structure, and
   narrative are the agent's job. Where a report goes, its template and
   theme, the folder layout, naming, validation, and the link are done by
   `bunko report` commands, which behave the same every time.
2. **Configurable by conversation, by command, or by hand.** Any setting can be
   changed by asking the agent, by running `bunko report …` yourself, or by
   editing the config file. All three write the same file, so a change
   survives restarts and carries over to every agent. Nothing lives only in an
   agent's context. The skill tells agents to use the commands.
3. **No server required.** Reports are plain HTML files that open straight
   from disk. Bunko adds the link and a way to browse them, but making a
   report doesn't depend on a running server.
4. **Generic at the core, specific in your config.** Nothing in the core knows
   about any one project. Project-specific pieces, such as an embedded video
   player that finds media on the reader's disk, come in through the user's own
   kinds, themes, and builder scripts.

## Concepts

| Term | Meaning |
|---|---|
| **Kind** | A type of report: results, write-up, explainer, or one you add. |
| **Workspace** | The folder for one piece of work (an experiment, a project, a topic). Reports live inside it. |
| **Layout** | How a workspace is laid out: its folder name pattern, subfolders, and where each kind of report goes. |
| **Theme** | How reports look: `template.html`, `style.css`, and optional components. |
| **Root** | Where new workspaces are created. |

"Workspace" here is a report concept. Serving several folders from one Bunko
server is a separate question, covered under [Related](#related-several-folders-in-one-server).

## Configuration

Per user and per folder. *Since 2026-11-29: any folder can be a scope; see "Settings scopes" below.*

- **User:** `~/.config/bunko/report.json`
- **Project:** `.bunko/report.json`, found by walking up from the working folder.
  It overrides the user settings, so a shared repository can carry its own
  kinds and layout.
- **Format:** JSON. Bunko's standard-library rule and its support for Python 3.8 rule out
  TOML (`tomllib` arrived in 3.11). The commands also need to write the
  file, and the standard library can't write TOML or keep its comments. JSON
  covers both, and agents handle it reliably.
- **First run:** `/report` with no config makes the agent propose a root, a
  layout, and a theme, as a question you can accept or adjust. It then saves
  them with `bunko report init`.

### Kinds

A starting definition, to iterate on:

| Field | Purpose |
|---|---|
| `name`, `description` | The agent picks a kind by its description |
| `guidance` | Free text for the agent: tone, length, "interactive charts", "one page" |
| `sections` | Optional starting outline |
| `file` | Naming pattern; default `{slug}.html`, from the title |
| `place` | Where in the workspace it goes (for example `report/`, `notes/`) |
| `builder` | Whether it gets a builder script, so data reports can be rebuilt |
| `theme` | Optional; overrides the default theme |

`guidance` keeps kinds expressive without growing the schema: a very interactive
kind and a terse one differ mostly in what they ask of the agent.

The starter set is **results**, **write-up**, and **explainer**. The agent
picks the kind. When it's unsure, or nothing fits, it asks, offering the likely
kinds plus "something else". A new kind is saved with `bunko report kind add`.

### Layouts

- **`simple`**, the default: `{root}/{slug}/`, reports inside.
- **`experiment`**, a preset: `{root}/{date}_{slug}/` with `src/`, `configs/`,
  `data/`, `runs/`, `results/`, `report/`, and `notes/`.
- Any layout you describe to your agent, saved as your own.

The defaults should stay loose. Revisit them after real use.

### Themes

- Built in: **house**, the default, with the player frame as a component.
- Your own: in `~/.config/bunko/themes/<name>/`, or `.bunko/themes/` in a
  project. `bunko report theme new NAME --from house` starts one from an
  existing theme.
- The theme's CSS is inlined into each report, so reports open from disk and
  travel as one file.
- Semantic colors get general names (`--good`, `--info`, `--warn`, `--bad`,
  `--neutral`), keeping the old ones (`--fg-c`, `--bg-c`, `--fade-c`, `--abs-c`)
  as aliases.

## Commands

| Command | Does |
|---|---|
| `bunko report init` | First-run setup; asks nothing itself, the agent asks you |
| `bunko report config show\|set` | Read or change settings, at user or project level |
| `bunko report kind list\|add\|edit\|remove` | Manage kinds |
| `bunko report layout list\|add\|edit\|use` | Manage layouts |
| `bunko report theme list\|new\|use` | Manage themes |
| `bunko report new KIND "Title"` | Find or create the workspace and the report file, and print the paths and the Bunko link as JSON |
| `bunko report list [WORKSPACE]` | Existing reports, so the agent updates rather than duplicates |
| `bunko report check FILE` | Validate: contents entries, anchors, missing files, server-only dependencies, leaked absolute paths |
| `bunko report bundle FILE` | One self-contained HTML file to send to someone |

All of them print JSON with `--json`, for agents.

## Reports

- **Named for what they are:** `speed-vs-accuracy.html`, not a fixed
  `RESULTS.html`. A workspace can hold many reports.
- **Updated, not duplicated:** the agent lists the workspace's reports first
  and asks when it's unclear whether to update or create.
- **Provenance:** a collapsed "How this was made" panel at the end, with the
  date, the inputs, commits, and the rebuild command. It's closed by default, so it
  doesn't lengthen the report.
- **Findable:** each report carries `<meta>` tags (kind, title, date,
  workspace). Bunko reads them for a Reports section in the sidebar, an
  experiment to evaluate once built.

## Sharing

**Core:** `bunko report bundle` makes one HTML file that opens anywhere. Local
images, styles, and scripts are inlined, and the bundle reports anything it
couldn't include, such as large videos.

**Project-specific, not core:** reports for the overlay video player play
videos from the reader's own copy of the media. That logic belongs in the
player, which is moving there: a control to choose the media folder (a folder
picker where the browser supports it, a typed path otherwise), and a prompt
when a video can't be found. A report embeds the player through the player's
own functions (`embed.assets()` and `embed.block()`) from its builder script.
Bunko only has to keep inlined components intact.

## Skill and plugin

One `SKILL.md` source, two ways to get it:

1. **`bunko skill install`**, first. It writes the skill for Claude Code
   (`~/.claude/skills/report/`) and an equivalent prompt for Codex. It works for
   any agent.
2. **A Claude Code plugin**, later. The same skill, installed in one step from
   the marketplace, with `/bunko` commands, and hooks where they help (for
   example, making sure a server is running).

The Bunko command-line tool does the work in both cases.

## Phases

1. **Core** (built 2026-11-28)
   - The config store, at user and project level, with `init`, `config`,
     `kind`, `layout`, and `theme`.
   - The house theme as the built-in default.
   - `new`, `list`, and `check`.
   - Descriptive names, and updating instead of duplicating.
   - The provenance panel.
   - The skill, and `bunko skill install`.
   - The link at the end.
2. **Sharing and finding:** `bundle`, the meta tags (built: every document
   carries `bunko:` meta tags), and the Reports sidebar section.
3. **Distribution:** the Claude Code plugin, and a helper library for builder
   scripts if they keep repeating code.

## Related: several folders in one server

(Built in 0.6.0; see [Workspaces design](Workspaces-Design.md).)

Today one Bunko process serves one folder. To see work spread across disks:

- **Now:** symlinks inside the served folder (Bunko follows them, with the
  dotfile rule still applied), or several servers, which `bunko servers` and
  `bunko link` already handle.
- **Possible later:** one server with several named roots, each a top-level
  entry in the sidebar. It's a server feature, independent of reports. It's on
  the roadmap for discussion.

## Open questions

- Is the kind definition right? Revisit after the first few real reports.
- Should the default `simple` layout be looser still, or offer more presets?

## Decisions from polishing the defaults (2026-11-28)

- **All reports live in the report folder,** named for what they are. Builders
  go in a `build/` subfolder and each report's files in `data/<report>/`, so
  the report folder stays easy to scan.
- **Layouts are starting points.** They seed a README and folders, carry
  guidelines rather than rules, and agents add what the work needs. A user's
  reorganization can be saved as a named layout (`layout add --from`).
- **A project layout** joins simple and experiment, for long-lived work that
  isn't an experiment.
- **Guidelines at three levels** (general, layout, kind); "guidelines"
  replaces "guidance". The general ones ask for visual, well-organized
  reports, with interactivity only where it helps.
- **Kinds get an `audience`.** Six defaults; less common kinds are presets,
  so the agent chooses from a short list.
- **Every figure with media is a frame:** expandable, resizable, and
  openable in a tab. It's no longer only for embedded players.
- **Themes can extend another** (`theme.json`), which keeps brief small.

## Scope: reports, not projects (2026-11-29)

Bunko owns the reading side: where documents go, how they look, and how
they're found. It doesn't manage projects or agent instructions.

- **No `workspace` command** that scaffolds a project without a report. That's
  a project template tool's job. A workspace exists in Bunko only as the
  folder a report belongs to; `report new` reuses one that's already there.
- **Layouts describe where reports and their files go,** plus a starting set
  of folders. Rules for doing the work (how to record runs, where shared code
  lives) belong in the user's agent instructions (`CLAUDE.md`, `AGENTS.md`),
  which the user and agent maintain. Bunko doesn't write or structure those
  files; a user who wants one in every workspace can add it to their layout's
  starter files.
- The test for a new feature: does it help someone find, read, or present
  what was written?

## Settings scopes: closest wins (2026-11-29)

A `.bunko/` folder anywhere is a scope for the reports under it, beside the
user's own file. Settings come from every scope above a report, and the
closest wins, whole. We chose this over stacking (guidelines adding up from
each level) so a reader can always answer "which rules apply here?" from one
place, and no two levels can contradict each other at writing time. The cost
is that a narrower scope must repeat what it wants to keep from further out;
the agent handles that when the change is made, by showing what would be
replaced. Settings are found from the report's folder, not the working
folder, and `config show --at` names the source of each one. The `/report`
skill asks where each change applies, defaulting to the folder Bunko serves.

## Styles apart from themes (2026-11-30)

Colors and fonts are a **style**; the page's structure is a **theme**. They
were one thing, so giving a folder its own colors meant a matching copy of
every theme (a team's house and a team's brief), and every color change
twice. Now a style is chosen where you are (a scope setting) and a theme by the
kind of document, and any style works with any theme. Themes use only the
style's tokens; the house colors moved into the built-in house style, and
light and dark pages render pixel for pixel as before. Dark colors apply only
on screen, so print always uses the style's light colors. `theme new` extends
its source by default, so a custom theme keeps getting house's improvements.
"Layout" was not used for the page's structure, because it already means a
workspace's folders.

## Workspaces, projects, and experiments (2026-12-02)

"Root" (one global folder that held every piece of work) didn't fit work that
lives in repos: a session in a repo outside the root wasn't in any workspace,
and a setting per session would be lost or differ between sessions. Three
words now, each for one thing:

- **Workspace:** a folder Bunko serves. (One server for many of them was
  built in 0.6.0. Since 0.8 a served folder is just a folder, and
  "workspace" means a group of projects and folders in the library; see
  [Library design](Library-Design.md).)
- **Project:** a folder marked as one, usually a repo. Its settings live in it,
  so every agent session there agrees.
- **Experiment:** a dated folder in an experiments folder, which a workspace or
  a project sets.

A document goes to the closest experiment or project, as git finds a repo.
Projects are optional (a shared workspace like a team's shared folder needs
only an experiments folder), and "project" was preferred to more generic names
because people say it out loud and it fits repos and experiments alike; a
project's experiments are called experiments, not projects, to avoid "a
project with a projects folder". The old `root`, its `layout`, and
`--workspace` are read as the experiments folder, the experiment layout, and
`--experiment`.

## The Bunko folder (2026-12-04)

(Superseded by the library in 0.8: the in-repository `bunko/` folder,
`bunko doc save`, and `--home` were removed. See
[Library design](Library-Design.md).)

Trying 0.6.1 on a new project showed that fitting documents into each repo's
own structure costs more than it gives: `.gitignore` collisions (a `data/`
rule hiding a document's files), a pull request just to see a developer
document, and documents left behind in agent worktrees. Most of what Bunko
writes is for the developer, not the repo.

Decided with Ivan:
- **A visible `bunko/` folder** at the project's top holds its documents,
  notes, and experiments, and ignores itself with its own `.gitignore` (`*`).
  Visible, so it needs no special case in the server and people see it.
  Bunko owns its arrangement (the `bunko` layout), so "layout" no longer
  means fitting around the repo.
- **Settings stay in a hidden `.bunko/`**, also self-ignoring. Kept apart from
  the documents folder so its location (`home`) is a setting: the documents
  folder can be renamed or moved outside the project without touching where
  settings are found.
- **Per project, asked once:** documents in its `bunko/` (default) or a folder
  outside it. Never one global folder by default.
- **After the first document**, the agent says where it went and that it's
  git-ignored, and invites changes: elsewhere, organized differently, or kept
  in the repo (`bunko doc keep`, a copy, only after asking).
- **Worktrees:** the main checkout's `.bunko/` and `bunko/` are the real ones
  (found with `git rev-parse --git-common-dir`). Tested 2026-12-04: an agent
  in a worktree (a session or a subagent) can read the main checkout, but its
  Write and Edit tools refuse to write there, even through a link; only the
  shell can. So the agent writes a copy in the worktree's own `bunko/`, and
  `bunko doc save FILE` copies that one document with its data folder and
  builder, only what changed, like a narrow rsync. Not the whole folder: the
  main one holds other sessions' work. A destination changed meanwhile is
  left alone and reported. An earlier `bunko doc write` (content on standard
  input) was dropped: it made agents rewrite whole files through the shell.
- **Existing setups are left alone**: projects using the `project` layout keep
  writing inside the repo, and folder-wide experiments folders keep working.
- The look question can't be skipped: `bunko doc init` needs `--defaults` or
  `--style`.
