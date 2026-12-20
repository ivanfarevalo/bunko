# Bunko wiki

Project notes for Bunko: what it is, where it's going, how it's built, and
what has been done so far. User documentation lives in [docs/](../docs/), and
the [README](../README.md) covers installing and launching.

| Page | What's there |
|---|---|
| [Overview](Overview.md) | What Bunko is, who it's for, and what it deliberately isn't |
| [Goals and plan](Goals-and-Plan.md) | The high-level goal, the plan in stages, and open questions |
| [Features](Features.md) | Everything Bunko does today, by area, with links to the details |
| [Implementation](Implementation.md) | How it's built: the server, the browser app, storage, security, and key decisions |
| [Phases](Phases.md) | The project's history, phase by phase, from the first research to now |
| [Roadmap](Roadmap.md) | What's next, including "ask your files" with LLMs |
| [Library design](Library-Design.md) | Built in 0.8 (workspaces in the browser: 0.9; `folders/` and sections: 0.9.1; projects' `folders/`: 0.10): one library folder for documents, projects recognized from git, named workspaces |
| [Workspaces design](Workspaces-Design.md) | Built in 0.6.0: one server serving many folders |
| [Search design](Search-Design.md) | Built in 0.9.1: a map of the folders (normal, crowded, collections) that guides name and content search |
| [Agent design](Agent-Design.md) | Plan: Bunko as tools (MCP), an Ask panel with its own agent loop, retrieval, evaluation, safety |
| [Report design](Report-Design.md) | The agreed design for `/bunko` and `bunko doc` (first called `/report` and `bunko report`) |

## Status

**Version 0.10.0**, released 2026-12-18. As of that day:

- Public at [github.com/ivanfarevalo/bunko](https://github.com/ivanfarevalo/bunko),
  with CI on Linux and macOS and a tag-driven release workflow.
- Renamed from "shelf" to **Bunko** (文庫, "a library" or "a collection of
  books" in Japanese) on 2026-11-24.
- Released 0.3.0 on 2026-11-26: `uvx bunko`, `uv tool install bunko`, or the
  `install.sh` one-liner.
- Released 0.4.0 on 2026-11-30, the companion for AI agents: `bunko link` and
  `/bunko` (documents), in use for Ivan's experiment reports. See
  [Phases](Phases.md#phase-5-a-companion-for-ai-agents-040-2026-11-26-to-2026-11-29).
- Released 0.6.0 on 2026-12-03: one server serving many folders.
- Released 0.8.0 and 0.9.0 on 2026-12-07: the library (projects from git,
  named workspaces) and its sections in the sidebar.
- Released 0.9.1 and 0.9.2 on 2026-12-09: an SQLite name index built by a
  survey of the folders, content search by kind of file (PDF, Word, Excel
  included), a workspace's `folders/` and sections, and
  `bunko skill install --claude-dir`.
- Released 0.10.0 on 2026-12-18: projects take the `folders/` shape
  workspaces have.

## Keeping the wiki current

- Finish a phase: add what was done to [Phases](Phases.md), and move items
  out of the [Roadmap](Roadmap.md).
- Add a feature: list it in [Features](Features.md), and document it for users
  in `docs/features.md`.
- Change how something works: update [Implementation](Implementation.md),
  including the reason for the decision.
