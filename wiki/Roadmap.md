# Roadmap

Where Bunko is going, in the order we expect to get there. The reasons behind
the order are in [Goals and plan](Goals-and-Plan.md), and finished work moves
to [Phases](Phases.md).

## Now: a security review

A sweep of the server, the viewers, the library's writes, and the release
process for gaps, then closing the ones that matter, before the agent work
adds new ways in.

## Next: `bunko service` on macOS

`bunko service` with launchd on macOS, as it uses systemd user units on Linux.

## Done: a companion for AI agents

`bunko link` (0.4.0), documents for agents with `/bunko` and `bunko doc`
(0.4.0, see [Report design](Report-Design.md)), and Word, Excel, and PDF in
content search with kinds (0.9.1, see [Search design](Search-Design.md)). The
items left from this phase are in the backlog below.

## Then: ask your files

The staged plan (tools over MCP, our own agent loop, retrieval, evaluation,
safety) is in [Agent design](Agent-Design.md); this section is the first
sketch it grew from.

An **Ask** panel next to search, where you type a question in plain language
("which runs used the 480x864 input, and what did they score?") and get an
answer that cites the files it came from, with each citation opening the file
at that spot.

### How it would work

1. **Retrieve.** Content search already finds matching lines across the tree,
   and name search finds files. A question becomes a few searches, plus the file
   you have open, which narrows thousands of files to a few dozen passages.
2. **Ask a model.** Those passages go to a model as documents, with an
   instruction to answer only from them and cite what it used.
3. **Show the answer with sources.** Each claim links to `file:line`, using the
   same links content search results use today (`#/path?line=N&q=...`).

Retrieval stays on the server. The model only sees the passages Bunko chose,
and the UI shows exactly which ones before anything is sent.

### Providers

The core stays dependency-free. Each provider is an optional extra, configured
on the server and never in the browser:

| Provider | How | Data leaves the machine |
|---|---|---|
| **Claude** | The official `anthropic` Python SDK (`pip install "bunko[claude]"`), Messages API with document content blocks and citations enabled, so answers point to exact passages. The default model would be `claude-opus-5-5`, configurable. | Yes, to Anthropic |
| **OpenAI** | The official `openai` Python SDK | Yes, to OpenAI |
| **Local** | Any OpenAI-compatible endpoint: Ollama, llama.cpp's server, vLLM, LM Studio | No |

A sketch of the configuration (not final):

```bash
ANTHROPIC_API_KEY=... bunko 8100 ~/reports --ask claude
OPENAI_API_KEY=...    bunko 8100 ~/reports --ask openai --ask-model <model>
bunko 8100 ~/reports --ask local --ask-url http://localhost:11434/v1 --ask-model <model>
```

### Images and video

Vision-capable models, whether hosted or local VLMs, can look at what Bunko
already renders:

- Ask about an image or the current video frame ("is the person in this frame
  partly occluded?").
- Ask across a folder of frames, using the thumbnail pipeline to send small
  images instead of originals.
- Sample frames from a video with ffmpeg and ask about the clip.

### Privacy and safety rules

These hold before anything ships:

- **Off by default.** Nothing is sent anywhere unless the server is started
  with `--ask`.
- **Same access rules as everything else.** Retrieval goes through the same
  checks as file requests, so dotfiles and hidden symlink targets never reach a
  model. Only signed-in users can ask.
- **You see what's sent,** passage by passage, before it's sent.
- **Keys stay on the server,** read from the environment and never exposed to
  the browser.
- **Limits:** a cap on passages and tokens per question, and a per-day budget
  for hosted providers.
- **Local-first:** a local endpoint is a first-class option, not an
  afterthought, for folders that must not leave the machine.

## Later: team use

- ~~**Several folders in one server,**~~ each a named top-level entry, instead
  of symlinks or several servers. *Done in 0.6.0;* see
  [Workspaces design](Workspaces-Design.md).

What a team or organization would need beyond today's access modes:

- **Per-folder permissions,** so one server can share some folders with some
  people.
- **Simpler sign-in** for people outside a tailnet, such as single sign-on.
- **PowerPoint (`.pptx`)** as a slide-by-slide view, and older Office formats
  through an optional converter.
- **An audit log** of who opened what, for folders that need one.

## Backlog

Wanted, not scheduled; picked up as they become useful.

- **A Docker image,** built by the same workflow, for home servers and teams.
- **A check of Windows support.**
- **Documents, phase 2:** `bundle` (a document and its data as one file), a
  Reports sidebar section, and a Claude Code plugin. The library's sections may
  cover the Reports section.
- **A "Changed recently" section** in the sidebar: files modified in the last
  few hours, so what an agent just wrote is one click away. Recent (files you
  opened) covers part of this.
- **Tag rename and delete in the same in-app box** as favorites, replacing the
  browser's prompt and confirm dialogs.

## Other ideas

- **A workspace switcher at the top of the sidebar.** Choose a workspace
  there (with search under it), and the whole sidebar becomes that
  workspace's: its home, documents, projects and folders, favorites kept per
  workspace, and help and settings at the bottom. Today every workspace is
  listed at once under Workspaces; the switcher would suit people who live in
  one workspace at a time. Open question: what the sidebar shows before a
  workspace is chosen.

- **Annotation overlays.** Draw boxes from COCO or YOLO label files on images
  and video frames, for reviewing detection datasets and model output.
- **Side-by-side compare** of two images, two videos in sync, or two text files
  as a diff.
- **Jupyter notebooks** rendered with their outputs.
- **Diagrams and math** in Markdown (Mermaid, KaTeX), loaded only when a page
  uses them.
- **Thumbnail cache pruning,** by age or total size.
- **PDF thumbnails** in galleries.
- **Sharing tags** with everyone on the server, alongside personal ones.
- **Smart sections**, such as "modified today" or "every PLAN.md", defined by a
  saved search.

Suggestions and pull requests are welcome. See [docs/development.md](../docs/development.md).
