# Search design: a map of the folders, and search that uses it

Status: **built** in 0.9.1 (December 2026). Replaces the fixed "more
than 1,000 entries" rule of the 0.9.1 work in progress.

## The problem

Bunko serves research folders, and research folders hold bulk: a tuning
sweep with 2,000 runs of 750 output files each, image sets with 40,000
frames, clip folders with a video per event. One such folder can hold more
files than everything else combined. Nobody searches for run #1,412's
`evaluation.json` by name, but an index that lists it costs memory or disk,
and a content search that reads it runs out of time before reaching the
documents people meant.

A fixed limit per folder doesn't settle it. 900 folders of 900 folders of 900
files never trips a 1,000-entry rule, and still adds 729 million names.

## A map first

The index walks the folders **breadth first**, shallow folders before deep
ones, and records what it finds about each folder in a `folders` table beside
the names. As it goes, it decides how far to read each folder:

| Kind | How it's recognized | What's indexed |
|---|---|---|
| **Normal** | everything else | its files and subfolders, and it's walked into |
| **Crowded** | more than 1,000 entries | its subfolders' names, not its files; not walked into |
| **Collection** | 50 or more subfolders that share a shape (see below) | its subfolders' names; not walked into |

**A shape** is the set of names inside a folder, with digits and hex runs
folded (`run_0042.log` and `run_0043.log` are the same name). Bunko samples
up to eight subfolders, spread across the listing. If most of them share a
shape with the first, the folder is a collection: a sweep's runs, a dataset's
clips, a camera's days. The collection's row in the map keeps the shared
names ("config.json, run.log, out/"), so it can be described without being
read.

Why 50 similar subfolders, not fewer: a folder of experiments often has a
few dozen subfolders laid out the same way (README, notes, `runs/`), and
those are exactly what people read. Collections that matter for size come in
hundreds or thousands; on a real 2.4-million-file research folder, 50 and 100
gave nearly the same index (405,000 and 409,000 names).

**A budget** caps the rest: 2 million names by default (about 300 MB of
disk). Because the walk is breadth first, what's left out when the budget runs
out is the deepest material, and the footer says the index is full.

The index stays an SQLite file on disk (`~/.cache/bunko/index/`), so the
server's memory doesn't grow with the folders.

## Content search uses the map

Content search gets **kinds**, chosen by chips under the search box:

| Kind | Files |
|---|---|
| **Documents** (the default) | Markdown, HTML, text, PDF, Word, Excel |
| **Data** | CSV, JSON, YAML, TOML, XML, logs |
| **Code** | source files and notebooks |
| **Everything** | every file, read live from disk |

For the first three, the files come from the index: every file of that kind
outside crowded folders and collections. ripgrep reads exactly those, so a
search of the documents is complete in a fraction of a second instead of stopping at
the time limit halfway through a dataset. **Everything** keeps today's live
walk, collections included, for the rare search that needs it.

**PDF, Word and Excel** are searched through their text: Word and Excel with
Bunko's own reader (`bunko/office/`), PDF with `pdftotext` when it's
installed (an optional tool, like ffmpeg). The text is cached by file, size
and modification time in `~/.cache/bunko/text/`, so each file is converted
once.

## Later

- **git as a signal.** In a repository, `git ls-files` lists the files worth
  indexing, and ignored folders are usually data or outputs.
- **Content search inside a collection,** by starting the search from that
  folder.
- **The map for agents.** The `folders` table describes the tree in a few
  hundred rows; see [Agent design](Agent-Design.md).
