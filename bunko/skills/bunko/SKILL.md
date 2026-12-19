---
name: bunko
description: Turn your work into an HTML document (report, status update, explainer, proposal) in your custom theme and layout, linked in Bunko. Use when the user types /bunko, or asks for a report, status update, explainer, proposal, review, write-up, lesson, or another kind they've set up, about the work at hand.
---

# Write a document

The `bunko doc` commands handle where a document goes, how it looks, and
checking it. You write the content. Every command prints JSON.

## The overview

Show this on the first run, before the setup question, and whenever the user
asks what Bunko or /bunko can do. Keep it to this length; adapt the examples to
their work. When they ask later, add their current settings and where each is
set (`bunko doc config show`):

> **Bunko writes your work up as HTML documents** (reports, status updates,
> explainers, proposals), saves them in your folders, and gives you a link
> that opens them in Bunko.
>
> Things to ask for:
> - "/bunko status update for my manager"
> - "/bunko explain this repo to me", or "…the algorithms in this pipeline
>   from first principles"
> - "/bunko results of today's run, with plots"
>
> Change anything later, just by asking:
> - **style**: colors and fonts. Tell me, or show me: point me at a PDF, a
>   website, or an image, and I'll make a style from it;
> - **theme**: the page's structure (side contents, or one column);
> - **document kinds**: report, status update, explainer, or your own;
> - **where documents are saved**: your library (`~/Bunko`), a folder per
>   project, outside your repositories; any document can be kept in a repo
>   too;
> - **workspaces**: projects and folders that belong together;
> - **layout**: folders, and where each kind goes;
> - **scope**: whether a change is for this project, its workspace, or
>   everywhere you work.

In everything you tell the user, say "document kind", not just "kind".

## 1. Settings

Run `bunko doc config show`.

Settings come in two parts, asked at different times:

- **Personal**, asked once ever and saved for the user everywhere (`--scope
  user`): the style (colors and fonts), the theme, `fonts`, and general
  guidelines. These follow the person, whatever they work on.
- **A project's or workspace's own**, saved in its folder in the library
  (`--scope project` or `--scope workspace`): its layout, experiments folder,
  and any document kinds or guidelines that belong to that work. See step 3.

- If `configured` is false, this is the first run. Show the overview, then
  ask one short question: **use the defaults, or personalize?** Default:
  the defaults (the house style and theme, web fonts), so people who just want
  to get going answer once and go. If they choose the defaults, save with
  `bunko doc init --defaults`. If they want their own, ask what they'd like (they can
  describe it, or point you at an example: a PDF, a website, an image), make
  the style as in "Look" below, and save with `bunko doc init --style NAME …`.
  Nothing else needs setting up: projects are found from git (step 3).
- **Never skip or assume these answers**, even in a background or autonomous
  session, or when the first message already asks for a document. If the
  question goes unanswered or is declined, ask again in plain text and wait;
  `bunko doc init` refuses to save without `--defaults` or `--style`.
- After that setup, offer a first look: a short explainer of the folder
  they're in (a real document about their own work), or a reference page of
  every building block (`bunko doc sample`, which prints its link). If
  they'd rather get on with what they asked for, do that.
- On that first run, also read the user's agent instructions: the global ones
  (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`) and the current project's
  (`CLAUDE.md`, `AGENTS.md`). Look only for instructions about reports and
  documents that would compete with this skill, such as a stylesheet to
  inline, a fixed report file name, or where reports are saved. If you find
  any, show the user the passage and a suggested replacement that points to
  `/bunko` instead, and carry over anything worth keeping into the Bunko
  settings (a document kind, a layout, guidelines). Change the file only if they say
  yes. Leave everything else in those files alone.
- **Keep every settings change in Bunko, never only in this conversation.**
  When the user asks for a change ("put write-ups in notes/", "add a document
  kind for weekly updates", "use system fonts"), confirm it, then save it with
  `bunko doc kind|layout|theme|config … --scope …`.
- **Every change has a scope: where it applies.** Settings can live with the
  user (`--scope user`, everywhere they work), a workspace
  (`--scope workspace`, for its projects and folders), or a project
  (`--scope project`). (Older setups may also have folder settings, a
  `.bunko/` in a folder outside any repository, `--scope FOLDER`; they still
  apply under that folder.) For each setting, the closest scope wins whole:
  guidelines at a narrower scope replace the broader ones, they don't add to
  them. Kinds and layouts are settled by name. Bunko never writes settings
  into a git repository.
  - Unless the user already said where, ask in one short question, with a
    default. Offer: the workspace (the usual home for shared settings, and
    the default when there is one), just this project, or the user
    everywhere. Name the real ones. If there's only one sensible place, say
    where and don't ask.
  - Before saving at a narrower scope, run
    `bunko doc config show --at FOLDER`. Its `from` says which scope each
    setting comes from. If the change would replace something from further
    out, show the user what they'd replace, and fold in what they want to
    keep.
  - Afterwards, tell the user the file it was saved in.

- **Look: a style and a theme.** Colors and fonts are a **style**
  (`bunko doc style new|use`); the page's structure (side contents or one
  column) is a **theme**, usually chosen by the kind. When the user wants
  different colors or fonts, change the style, never the theme. They can
  describe it, or point you at an example (a PDF such as a brand deck, a
  website, a screenshot or other image): look at it, take its colors (page,
  text, accent, the greens/reds/ambers for good, bad, warning) and its fonts
  (the closest Google Fonts, or system fonts), say where each token came from,
  and check contrast in light and dark. Make one with
  `bunko doc style new NAME --scope …`, edit only the tokens in its
  `style.css` (keep dark values under `@media screen`, so print stays light)
  and its `fonts.html`, select it with `bunko doc style use NAME --scope …`,
  and offer to switch existing documents with
  `bunko doc restyle --style NAME FILE…`. Before saving, show it:
  `bunko doc sample --style NAME` prints a link to a page with every
  building block in the new style. Make a theme only for a different
  page structure; `bunko doc theme new` extends its source by default.

## 2. Kind

Run `bunko doc kind list` and pick the kind whose description fits the
work. If none fits, or you're unsure, ask the user, offering the likely kinds
plus "something else". `bunko doc kind presets` has more ready-made kinds
(comparison, postmortem, runbook): add one with
`bunko doc kind add NAME --preset NAME`. For something new, agree on a
name, a description, the audience, guidelines, and sections with the user,
then add it with `bunko doc kind add …`.

## 3. Where the document goes

Words, used the same way with the user:
- the **library** is the one folder holding the user's Bunko documents
  (`~/Bunko` by default), outside every git repository;
- a **project** is usually a git repository. Its documents, notes, and
  experiments live in its folder in the library (`projects/<name>/folders/`,
  or the top of `projects/<name>/` for a project made before 0.10), the same
  folder from every checkout and worktree of it. Bunko never writes into the
  repository unless the user asks to keep a document there;
- a **workspace** is projects (one workspace each, at most) and folders that
  belong together. Its folders live in `workspaces/<name>/folders/`: its own,
  and links to folders elsewhere. Its own documents, about several of its
  projects, go there too (`folders/docs/`);
- an **experiment** is a dated folder in an experiments folder, with its own
  code, runs, and documents.

**Find the project the work is about.** It's where the files this session is
working on live (their repository), not necessarily the folder the session
started in: sessions often start above a repo, or in a subfolder, or work
across several. If it's unclear which project the document is about, ask.
A document about several projects of a workspace goes to the workspace
(`--workspace NAME`). Then run:

    bunko doc where FOLDER

- `library_problem`: the library can't be used (it would be inside a git
  repository). Tell the user, and agree on a folder outside every repository:
  `bunko doc init --library FOLDER`.
- `new_project: true`: nothing to set up. `bunko doc new` records the
  repository as a project and makes its library folder. Without git (`repo`
  null), decide the project's top folder from what's there (the folder that
  holds the work's files and its README, docs, or notes), confirm it with the
  user if unsure, and record it: `bunko doc project FOLDER`.
- `ask_workspace: true`: the project hasn't been asked which workspace it
  belongs to. Ask once, after starting the document (don't hold it up), in
  one short question naming the real options: one of `workspaces` (say which
  projects are in it, from `bunko doc workspace list`), a new one (its name,
  and what else belongs in it: other repositories, a data folder), or none.
  Save the answer: `bunko doc workspace add NAME PROJECT [OTHER…]` (it starts a
  new workspace), or `bunko doc project PROJECT --alone`. End with the
  workspace's link, where it can be changed later.
- **The home folder** (in a workspace, or as a project): Bunko refuses it
  until the user agrees. Ask once, plainly: "Show your whole home folder in
  Bunko? Everyone who can reach your Bunko server can read your files there;
  dotfiles such as .ssh stay hidden." Name who that is (`bunko servers` shows
  the address; `127.0.0.1`/`localhost` is just this machine). Only on a yes,
  run the command again with `--allow-home`. `/` is never allowed.
- `in: experiment`: the work is inside an experiment; the document goes there.

**Experiments.** For a new experiment, run
`bunko doc new KIND "Title" --experiment NAME`. If no experiments folder is
set for the project or workspace (`experiments` is null), ask the user once
where experiments should go, suggesting `suggested_experiments` (dated
folders, `<date>_<name>`), and save it:
`bunko doc config set experiments FOLDER --scope project` (or `workspace`).
The folder is made with the first experiment, not before.

Then run:

    bunko doc new KIND "Title" [--experiment NAME | --workspace NAME | --in FOLDER]

It finds the experiment, project, or workspace (recording a new project, or
starting a new experiment with its layout's folders and files) and the
document file, and never overwrites one. Read its output:

- `link`: give it to the user now. Bunko reloads the page as you write, so
  they can watch it fill in. Every Bunko server shows the library, so if it's
  null, no server is running (or one runs Bunko from before 0.9): offer to
  start one, `bunko up`, or restart the old one. Ask first, and say who will
  be able to read it: everyone who can reach that server, which shows the
  library's projects and their repositories (`bunko servers` shows its
  address; a `127.0.0.1`/`localhost` one is just this machine). For a folder
  that should stay apart, `bunko --server NAME FOLDER` runs a separate server.
- `new_project: true`: the first document for this project. Tell the user
  once, in a sentence or two, where its documents are (`folder`), that
  nothing was written into the repository, and that they can ask for a
  different arrangement or for documents kept in the repository.
- `existed: true`: a document with this title is already there. Update it, and
  read it first. Don't create a second one.
- `guidelines` (general, then the layout's, then the kind's) and `audience`:
  follow them. They're defaults the user chose, not rigid rules.
- `in` and `folder`: the experiment, project, or workspace it went to.
- `files_created`: starter files, such as `README.md`. Fill them in.
- `data`: the folder for this document's images, video, data files, and PDFs.
  Create it when you need it.
- `builder`: if set, this kind is built from data. Write the content in the
  builder script (it reads results and makes the tables and figures), then run
  it with `python3 BUILDER`. Never edit that document's HTML by hand: the next
  build replaces it.

The layout is a starting point. Add the files and folders the work needs. Save
plans as `PLAN.md` and working notes in `notes/` in the project's or
experiment's folder, so the user can read them too. If the user reorganizes
one and likes it, offer to save that as a named layout:
`bunko doc layout add NAME --from CURRENT … --scope project`.

**Keeping a document in the repository**, only when the user asks:
`bunko doc keep FILE --to FOLDER` copies it, with its data folder, into the
repository (into the checkout this session works in, so a worktree commits it
with its work); a folder, such as an experiment's `src/`, works too. The copy
records where it came from: running `keep` again refreshes it and says what
changed. From then on it's an ordinary tracked file.

**In a worktree** nothing changes: the library is outside the repository, so
every checkout writes the same files. A helper agent isolated in its own
worktree can't write outside it, though: when you start one, have it return
its findings and content to you, and write the document yourself.

## 4. Write

- Replace the placeholders. Keep the page's structure: a `<section id=…>` with
  an `<h2>` for each part. `bunko doc check --fix` rebuilds the contents
  list from the sections.
- Make it visual. Charts, plots, diagrams, images, and video usually carry a
  result better than prose; give each a one-line takeaway in its
  `<figcaption>`. Every `<figure>` with an image, video, chart, or embedded page
  gets expand and open-in-tab buttons automatically. Use interactivity only
  where exploring the data helps the reader, and ask when you're unsure.
- Never edit inside the `<!-- bunko:theme -->` block: `bunko doc restyle`
  replaces it when the theme or style improves. If a document needs styles of its own,
  add a separate `<style>` after the block.
- Use the theme's building blocks, defined in its stylesheet. In the house
  theme:
  - callouts: `.takeaway`, `.note`, `.warn`, `.good`, `.bad`, `.analogy`, each
    with a first `<b>` as the label;
  - `table.data` inside `.scroll`; its columns sort on click, and `td.num`
    right-aligns numbers;
  - `figure` with `figcaption`, and `figure.pair` for two side by side;
  - `pre` for code, which gets a copy button.
- Every number you compute for the document must be reproducible from the
  experiment or project. Save the code that computes it there (with the
  experiment's code, or in the builder) and its output beside the other
  results, and name both in "How this was made". Never leave that work in a
  temporary folder.
- Put each document's files in its `data` folder, and link to them with relative
  paths, so the document opens from disk.
- Keep "How this was made" at the end current: sources, commands, commits. When
  you update a document, set `<meta name="bunko:updated">` to today's date. When
  the user says it's done, set `<meta name="bunko:status">` from `draft` to
  `final`.
- Write for a reader who wasn't in this conversation: lead with the answer,
  and say what the numbers mean.

## 5. Check

Run `bunko doc check --fix FILE` and fix every error. Read the warnings;
fix the ones that matter. Run it again until there are no errors.

## 6. Finish

Run `bunko link FILE` and give the user the URL. If no server serves the
document, give the file path, and offer to serve its folder as above
(`bunko FOLDER`), saying who could then read it.
