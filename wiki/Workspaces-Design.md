# Design: one server, many workspaces

Status: **agreed 2026-12-02** (Ivan's answers are under "Decisions" at the end). **All four phases built and
released in 0.6.0** (2026-12-03). The command written here as `bunko add` shipped as `bunko FOLDER`: run in
a folder while your server runs, it adds the folder.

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
├── acme       ~/Acme
└── app        ~/code/app          (added by /bunko when the project was set up)
```

Workspaces, projects, and experiments (see [Report design](Report-Design.md))
fit together: a workspace is what's served; projects and experiments are
folders inside workspaces where documents go.

## How it looks to people

### Commands

```bash
bunko                         # serve this folder: start the server if it isn't up, and add the folder as a workspace
bunko ~/Acme                  # the same, for that folder
bunko ~/code/app --name app   # choose the workspace's name
bunko up                      # start the server with the saved workspaces, adding nothing (for tmux, services)
bunko remove app              # stop serving it; nothing on disk changes
bunko workspaces              # what's served, by name and folder
```

`bunko` and `bunko PATH` behave the same: if no server is running, that command
becomes the server (in the foreground, as today) with the folder as a
workspace; if one is running, the folder is added to it, the command prints
the link, and returns. Workspaces added this way are saved, so `bunko up`
brings them all back. Hiding one in the web page, or `bunko remove`, takes it
out again.

### The sidebar

A **Workspaces** section above Files, one row per workspace: its name, and its
tree when expanded. The breadcrumb starts with the workspace name. With one
workspace the section is a single row, so nothing looks different for people
who use one folder. (Since 0.9 the served folders sit under **Files**, and
"Workspaces" is the library's section: see [Library design](Library-Design.md).)

Recent, Favorites, and Tags stay where they are and span all workspaces; each
entry shows its workspace when there's more than one.

### Search

Name and content search run across all workspaces, with each result labeled by
its workspace, and a filter for the current one.

## URLs

Every path gets its workspace name as the first segment:

| Today | With workspaces |
|---|---|
| `/#/experiments/x/report.html` (app) | `/#/acme/experiments/x/report.html` |
| `/experiments/x/report.html` (raw file) | `/acme/experiments/x/report.html` |

Always prefixed, from the first workspace: prefixing only once a second one is
added would change every URL that day, breaking links people already shared.
The prefix is the workspace's short **name**, not its absolute path: a path in
the URL would show the disk's layout (`/home/you/…`) to everyone with a link,
make URLs long, and break when a folder moves or the link is opened from
another machine.

**Old links keep working.** A URL whose first segment isn't a workspace name is
read as a path in the **first** workspace (the one the server started with) and
redirected to its prefixed URL. So `/#/experiments/x/report.html` from before
still opens, as long as the first workspace is the folder it came from.

**Root-absolute links inside served pages** (`<img src="/img/a.png">`) resolve
against the workspace of the page that asked for them, from the request's
Referer, and fall back to the first workspace. Relative links need nothing,
since raw files keep their folder structure under the prefix.

Names: a folder's base name by default, made URL-safe (`Acme` → `acme`),
unique on the server, `--name` to choose. Names can't start with `__`
(`/__bunko/` is the app's own; since 0.9 they can't start with `_` at all,
which the library's paths use). A workspace name wins over a same-named
top-level folder of the first workspace. (The warning planned for that case
wasn't built.)

## Adding and removing: who can, and how

**Adding happens only on your machine**, never through the web page. Otherwise
anyone who can reach the server (on a shared tailnet, say) could make it serve
any folder on your disk.

How `bunko add` reaches a running server: the saved list is a file,
`~/.config/bunko/workspaces.json` (owner-only, `0600`), and the server watches
it and picks up changes within a couple of seconds. Only your user can write
that file, so there's no network control channel to secure.

**Removing from the web page** only hides a workspace, which is safe, but it's
still a change, so it's allowed when the server is local-only (`127.0.0.1`, no
access control) or when the signed-in user is the server's owner (a new
`--owner LOGIN`, defaulting to the first `--allow-user`); otherwise only from
the command line.

## Several servers still make sense

Access control is per server: everything one server serves shares its access
mode. Personal notes on `localhost` and team material on the tailnet behind
`--allow-user` are two servers, each with its own port and workspaces.

- **Naming a server.** `bunko --server team …` (or `BUNKO_SERVER=team`) picks a
  server; its saved list is `~/.config/bunko/servers/team.json`. Without a
  name, it's your default server. Everything downstream (`bunko link`,
  `/bunko`, `bunko remove`) uses the server that serves the path, or the one
  named, or your default.
- **Several people on one machine** each get their own servers without doing
  anything: saved lists live in each person's home, the running-server records
  in each person's runtime folder, and a busy port moves to the next free one.
  A shared server is simply one person's server that others can read; only its
  owner can add to it.

## What changes inside

| Part | Today | With workspaces |
|---|---|---|
| `paths.Root` | one, on the handler | a `Workspaces` map, name → `Root`; resolving a URL path splits off the name first |
| Routing (`server.route`) | `/<rel>` | `/<name>/<rel>`; unknown first segment → first workspace, redirected |
| API (`/__bunko/api/…?path=`) | path relative to the root | path includes the workspace name |
| Places (recent, favorites, tags) | one file per root (`state/<hash of root>.json`) | one file per server, paths prefixed; the old per-root files are imported, prefixed with their workspace, on first start |
| Search index | one per root | one per workspace, queried together (since 0.9.1: one SQLite file per server, covering every workspace) |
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

## Decisions (2026-12-02)

1. `bunko` and `bunko PATH` start the server if needed and add the folder as a
   saved workspace; `bunko up` starts the saved ones without adding.
2. URLs are prefixed with the workspace name, always.
3. Removing from the web page: on a local-only server, or by the server's
   owner.
4. Access control is per server; several named servers, and one per person,
   are supported.
