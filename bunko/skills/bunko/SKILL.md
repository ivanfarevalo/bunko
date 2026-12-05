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
> - **where documents are saved**: a git-ignored `bunko/` folder in each
>   project (the default), a folder outside it, or a few kept in the repo;
> - **layout**: folders, and where each kind goes;
> - **scope**: whether a change is for this project or everywhere you work.

In everything you tell the user, say "document kind", not just "kind".

## 1. Settings

Run `bunko doc config show`.

Settings come in two parts, asked at different times:

- **Personal**, asked once ever and saved for the user everywhere (`--scope
  user`): the style (colors and fonts), the theme, `fonts`, and general
  guidelines. These follow the person, whatever they work on.
- **The place's own**, asked once per place and saved in that place's
  `.bunko/` (which git ignores): where documents go, the layout, the
  experiments folder, and any document kinds or guidelines that belong to that
  work. See step 3.

- If `configured` is false, this is the first run. Show the overview, then
  ask one short question: **use the defaults, or personalize?** Default:
  the defaults (the house style and theme, web fonts), so people who just want
  to get going answer once and go. If they choose the defaults, save with
  `bunko doc init --defaults`. If they want their own, ask what they'd like (they can
  describe it, or point you at an example: a PDF, a website, an image), make
  the style as in "Look" below, and save with `bunko doc init --style NAME …`.
  The place is set up in step 3, where the work is.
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
  user (`--scope user`, everywhere they work) or in any folder
  (`--scope FOLDER`, for every document under it). For each setting, the
  closest scope wins whole: guidelines at a narrower scope replace the
  broader ones, they don't add to them. Kinds and layouts are settled by name.
  - Unless the user already said where, ask in one short question, with a
    default. Offer: the workspace (the folder Bunko serves, from `bunko servers`;
    the usual home for shared settings, and the default), just this project or experiment, or the user everywhere. Name the real
    folders. If there's only one sensible place, say where and don't ask.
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

Three words, used the same way with the user:
- a **workspace** is a folder Bunko serves;
- a **project** is a folder marked as one, usually a repo. Its documents go
  in its **Bunko folder**: `bunko/` at its top, which git ignores (it holds
  its own `.gitignore`), or a folder outside the project. Bunko never writes
  into the repo's own folders unless the user asks;
- an **experiment** is a dated folder in an experiments folder, with its own
  code, runs, and documents.

**Find the place the work is about.** It's where the files this session is
working on live (their repository's top folder), not necessarily the folder
the session started in: sessions often start above a repo, or in a
subfolder, or work across several. Not every project is a git repository:
when there's none, decide the project's top folder from what's there (the
folder that holds the work's files and its README, docs, or notes), and pass
it explicitly to the commands below. If it's unclear which project the
document is about, or where its top is, ask. In a git worktree (an agent's
own checkout), Bunko's commands read the main checkout's settings, and the
user reads documents there; see "In a worktree" below. Then run:

    bunko doc where FOLDER

- `covered: true`: the place already has a home for documents. `how` says
  which: inside a project or an experiment (write there), or `workspace`: the
  user chose to keep using the setup of a folder above (`above`), whose
  experiments folder holds the work (the document goes in the matching
  experiment, `bunko doc list NAME`, or a new one). Don't ask anything; go on.
- `covered: false` and `how: workspace`: a folder above (`above`) is set up,
  but this place (a repo inside it, say) hasn't been decided. Ask one short
  question: "Keep using the setup from ABOVE (documents in its experiments
  folder), or give PROJECT its own Bunko folder?" Default: keep. On keep, run
  `bunko doc follow PROJECT` (saved in the user's own settings, so nothing is
  written into the repo) and go on. On its own, set it up as below.
- `covered: false` otherwise: **a project not set up yet**. Ask once, in one
  short question: "Save PROJECT's documents in a `bunko/` folder in it, which
  git ignores, or in a folder outside it?" Default: in it. Name an existing
  outside folder if there's an obvious one (an experiments or notes folder
  the user already keeps). Then save it:
  - in it: `bunko doc project PROJECT`;
  - outside: `bunko doc project PROJECT --home FOLDER`.
  Both write only `PROJECT/.bunko/` (settings, which git ignores) and the
  Bunko folder. Inside it, Bunko owns the arrangement (`docs/`, `notes/`,
  `experiments/<date>_<slug>/`), so there's nothing to fit around the repo's
  own folders.
  Prefer a home inside a folder a running server serves (`bunko servers`),
  using the path the server sees, so documents get a link; otherwise offer
  to serve it, as `link` below says.

**After the first document in a new project**, tell the user once, in a
sentence or two: everything is saved in the Bunko folder (name it), which git
ignores, so none of it goes into the repo. If they want documents saved
somewhere else, organized differently, or some kept in the repo itself, they
can just say so. Then act on what they say:
- keep one in the repo: `bunko doc keep FILE --to FOLDER` copies it (with its
  `data` files, or a whole folder such as an experiment's `src/`) into the
  project, where git sees it. Ask before writing into the repo;
- save a document kind somewhere else from now on, or change the
  arrangement: a layout saved in the project
  (`bunko doc layout add NAME --from bunko --place "write-up=notes" … --scope PROJECT`,
  then `bunko doc config set layout NAME --scope PROJECT`);
- move the whole Bunko folder: `bunko doc project PROJECT --home FOLDER`.

Then run:

    bunko doc new KIND "Title" [--experiment NAME | --in FOLDER]

It finds the experiment or project (or starts a new experiment, with the
experiment layout's folders and files) and the document file, and never
overwrites one. Read its output:

- `link`: give it to the user now. Bunko reloads the page as you write, so
  they can watch it fill in. If it's null, no Bunko serves the folder yet:
  offer to serve it. `bunko FOLDER` (the project, or the experiments folder)
  adds it as a workspace to the user's running server, or starts one, and
  prints the link. Ask first, and say who will be able to read it: everyone
  who can reach that server (`bunko servers` shows its address; a
  `127.0.0.1`/`localhost` one is just this machine). For a folder that should
  stay apart, `bunko --server NAME FOLDER` runs a separate server.
- `existed: true`: a document with this title is already there. Update it, and
  read it first. Don't create a second one.
- `guidelines` (general, then the layout's, then the kind's) and `audience`:
  follow them. They're defaults the user chose, not rigid rules.
- `in` and `folder`: the experiment or project it went to; `home`, a
  project's Bunko folder, where the document is.
- `files_created`: a new experiment's starter files, such as `README.md`. Fill
  them in.
- `data`: the folder for this document's images, video, data files, and PDFs.
  Create it when you need it.
- `builder`: if set, this kind is built from data. Write the content in the
  builder script (it reads results and makes the tables and figures), then run
  it with `python3 BUILDER`. Never edit that document's HTML by hand: the next
  build replaces it.

The layout is a starting point. Add the files and folders the work needs. Save
plans as `PLAN.md` and working notes in `notes/` inside the experiment or
the project's Bunko folder, so the user can read them too.

**In a worktree**, `document` (and `data`, `builder`) are the worktree's own
copy, which your file tools can edit; `main_copy` is the one in the main
checkout, which the link shows. Write and edit the worktree's copy, then copy
it over with `bunko doc save FILE`: it copies just that document, its data
folder, and its builder, only what changed, and nothing else. `bunko doc
check` (step 5) does it too. Save after each round of edits, so the user's
page keeps up. For an experiment's other work (`src/`, `results/`), save
those folders the same way: `bunko doc save FOLDER…`. If `save` reports
`conflicts`, the main checkout's copy changed since yours was made: tell the
user, and don't overwrite it.

If the user reorganizes one and likes it,
offer to save that as a named layout:
`bunko doc layout add NAME --from CURRENT …`.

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
