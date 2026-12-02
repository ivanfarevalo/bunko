# Design: one server, many workspaces

Status: **proposed 2026-12-02, for review.** Nothing here is built yet. Decisions
marked **(decide)** need an answer before building.

## The problem

A Bunko server serves one folder. To read documents from several places (a
work folder, a personal notes folder, a repo elsewhere on disk) you run several
servers on several ports, and `bunko link` has to know which server serves
what. The report kit made this sharper: a project set up anywhere on disk only
gets links if some server happens to serve it.

## The idea

One server serves many **workspaces**. A workspace is a folder Bunko serves,
with a short name. The sidebar lists them; links, search, and favorites work
across all of them. Adding one doesn't start a new server or take a new port.

```
http://localhost:8099/
├── notes      ~/notes
├── resideo    ~/Resideo
└── app        ~/code/app          (added by /bunko when the project was set up)
```

Workspaces, projects, and experiments (see [Report design](Report-Design.md))
fit together: a workspace is what's served; projects and experiments are
folders inside workspaces where documents go.

## How it looks to people

### Commands

```bash
bunko                         # start the server with your saved workspaces (or the current folder, the first time)
bunko ~/notes                 # serve just this folder, for this run, as today
bunko add ~/Resideo           # add a workspace to the running server (and to the saved list)
bunko add ~/code/app --name app
bunko remove app              # stop serving it; nothing on disk changes
bunko workspaces              # what's served, by name and folder
```

`bunko PATH` keeps the `http.server` habit: serve this one folder now, saving
nothing. `bunko` with no folder starts the saved workspaces. **(decide)** Should
`bunko PATH` instead add PATH to the saved list? Recommendation: no; saving is
what `add` is for, so a quick look never changes your setup.

### The sidebar

A **Workspaces** section above Files, one row per workspace: its name, and its
tree when expanded. The breadcrumb starts with the workspace name. With one
workspace the section is a single row, so nothing looks different for people
who use one folder.

Recent, Favorites, and Tags stay where they are and span all workspaces; each
entry shows its workspace when there's more than one.

### Search

Name and content search run across all workspaces, with each result labeled by
its workspace, and a filter for the current one.

## URLs

Every path gets its workspace name as the first segment:

| Today | With workspaces |
|---|---|
| `/#/experiments/x/report.html` (app) | `/#/resideo/experiments/x/report.html` |
| `/experiments/x/report.html` (raw file) | `/resideo/experiments/x/report.html` |

**(decide)** Prefix always, or only once a second workspace is added?
Recommendation: **always**. Prefixing only with two or more workspaces would
change every URL the day a second one is added, breaking links people already
shared.

**Old links keep working.** A URL whose first segment isn't a workspace name is
read as a path in the **first** workspace (the one the server started with) and
redirected to its prefixed URL. So `/#/experiments/x/report.html` from before
still opens, as long as the first workspace is the folder it came from.

**Root-absolute links inside served pages** (`<img src="/img/a.png">`) resolve
against the workspace of the page that asked for them, from the request's
Referer, and fall back to the first workspace. Relative links need nothing,
since raw files keep their folder structure under the prefix.

Names: a folder's base name by default, made URL-safe (`Resideo` → `resideo`),
unique on the server, `--name` to choose. Names can't start with `__`
(`/__bunko/` is the app's own). A workspace name wins over a same-named
top-level folder of the first workspace; `bunko add` warns when that happens.

## Adding and removing: who can, and how

**Adding happens only on your machine**, never through the web page. Otherwise
anyone who can reach the server (on a shared tailnet, say) could make it serve
any folder on your disk.

How `bunko add` reaches a running server: the saved list is a file,
`~/.config/bunko/workspaces.json` (owner-only, `0600`), and the server watches
it and picks up changes within a couple of seconds. Only your user can write
that file, so there's no network control channel to secure.

**Removing from the web page** only hides a workspace, which is safe, but it's
still a change, so: **(decide)**
- recommendation: allowed when the server is local-only (`127.0.0.1`, no
  access control) or when the signed-in user is the server's owner (a new
  `--owner LOGIN`, defaulting to the first `--allow-user`); otherwise the
  command line only.

## Several servers still make sense

Access control is per server: everything one server serves shares its access
mode. Personal notes on `localhost` and team material on the tailnet behind
`--allow-user` are two servers, each with its own workspaces. Saved lists are
per server: `bunko --server team` uses `~/.config/bunko/servers/team.json`; the
default server needs no name. **(decide)** Is that split acceptable, or should
access be per workspace? Recommendation: per server; per-workspace access is
much more code and easy to get wrong.

## What changes inside

| Part | Today | With workspaces |
|---|---|---|
| `paths.Root` | one, on the handler | a `Workspaces` map, name → `Root`; resolving a URL path splits off the name first |
| Routing (`server.route`) | `/<rel>` | `/<name>/<rel>`; unknown first segment → first workspace, redirected |
| API (`/__bunko/api/…?path=`) | path relative to the root | path includes the workspace name |
| Places (recent, favorites, tags) | one file per root (`state/<hash of root>.json`) | one file per server, paths prefixed; the old per-root files are imported, prefixed with their workspace, on first start |
| Search index | one per root | one per workspace, queried together |
| Thumbnails | cached by real path | unchanged |
| Registry (`bunko link`) | one root per server record | the server's workspaces; `link` picks the innermost one across all, and prints `/#/<name>/<rel>` |
| Sidebar | one tree | a Workspaces section; the Files tree is per workspace |
| `/bunko` | links if a server serves the folder | when it sets up a project outside every workspace, it offers to `bunko add` it |

## Build in phases

Each phase ships on its own and keeps old links working.

1. **The core.** `Workspaces` in the server, prefixed URLs with redirects for
   old ones, the API, the registry and `bunko link`. Started with one folder,
   it looks exactly as today, apart from the URL prefix.
2. **Adding and removing.** The saved list, `bunko add`, `remove`, and
   `workspaces`, and the server picking up changes. Several servers by name.
3. **The interface.** The Workspaces section, breadcrumbs, search across
   workspaces, and moving existing favorites, recent files, and tags over.
4. **Finishing.** Removing from the web page (with the owner rule), `/bunko`
   offering to add a new project, and the docs.

## Open questions, in one place

1. `bunko PATH`: serve for this run only (recommended), or also save?
2. URL prefix: always (recommended), or only with two or more workspaces?
3. Removing from the web page: the owner rule above (recommended), or the
   command line only?
4. Access per server (recommended), or per workspace?
