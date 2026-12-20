# Command-line reference

```
bunko [PORT] [FOLDER ...] [options]
bunko up [options]
bunko remove WORKSPACE
bunko workspaces
bunko servers
bunko link PATH [--line N] [--server NAME]
bunko doc new|list|check|where|keep|project|workspace|... (see documents.md)
bunko skill install|show ...
bunko service install|uninstall|status|logs|restart|list ...
bunko token [--new] [--port N]
```

## Serving

`PORT` and the folders can be given in any order, as positional arguments or
with `-p` and `-d`. A number that isn't also an existing folder is taken as the
port.

Each folder is served as a **workspace**, under a short name made from its own
(`~/Acme` is `acme`), and every URL starts with that name:
`/#/acme/experiments/…`. With one folder, the app looks as it always has;
with several, the sidebar and breadcrumbs start above them. Links from before
workspaces still work: a path without a workspace name opens in the first
folder.

**One server, many folders.** `bunko` serves the folder you're in (or the
folders you name) and saves it as a workspace:

- if your server isn't running, that command starts it, in the foreground,
  with every saved workspace;
- if it is running, the folder is added to it, the command prints its link,
  and returns.

So `bunko` in any folder, from any terminal, adds it to the same server.
`bunko up` starts the server with the saved workspaces and adds nothing (for
tmux or a service); `bunko remove NAME` stops serving one (nothing on disk
changes); `bunko workspaces` lists them. `--temp` serves a folder only until the
server stops, for a quick look that leaves nothing saved.

**Your library's projects and workspaces.** Every server also shows the
projects and workspaces in your Bunko library (`~/Bunko`, see
[documents.md](documents.md#the-library-projects-workspaces-and-experiments)),
as sections of the sidebar above Files:

- **Workspaces**: each workspace, with its sections (folders shown right
  under it, each with its own icon), its Projects, and its other Folders;
- **Projects**: every project, in a workspace or not. Each has its sections,
  its Folders (its `folders/` in the library: documents, notes, experiments,
  linked folders), and its Worktrees: the repository's main checkout first,
  then every other `git worktree`, as they come and go. A project without git
  shows its own folder instead. A project made before 0.10 shows Documents.

The groupings (a workspace, Projects, a project, Worktrees, Folders) are
names, not folders; sections, Documents, each worktree, and each folder are
real files. They live at paths no served folder can have:
`/#/_projects/<project>/folders/<folder>/…`,
`/#/_projects/<project>/worktrees/<worktree>/…`,
`/#/_projects/<project>/folder/<folder>/…` (a project without git),
`/#/_projects/<project>/documents/…` (a project made before 0.10),
`/#/_workspaces/<workspace>/folders/<folder>/…`, and
`/#/_workspaces/<workspace>/documents/…` (loose files at a workspace's top), so
`bunko link` and `bunko doc` links point there. A link to a file a project kept
under `documents/` before it moved into `folders/` opens the file where it is
now. Name search covers documents, folders, and each
repository's main checkout, each file once: a library folder that a served
folder already reaches (inside it, or through a link at its top) is searched
there. On a server only this machine can reach, or for its owner, a
project's or workspace's folder has a ⋯ menu that makes it a section, or puts
it back. A project keeps its repository out with
`bunko doc project PATH --hide-worktrees`; a server keeps the whole library out
with `--no-library`.

The saved list is `~/.config/bunko/workspaces.json`, readable only by you. A
running server watches it, which is how `bunko FOLDER` reaches it: only you can
add folders to your server, and never through its web page.

**Several servers.** Access control is per server, so personal notes on
`localhost` and team folders on the tailnet are two servers: `--server team`
(or `BUNKO_SERVER=team`) names one, with its own port and saved list
(`~/.config/bunko/servers/team.json`). Without a name it's your default server.
Each person on a machine has their own servers.

| Option | Default | Meaning |
|---|---|---|
| `-p, --port N` | 8000 | Port. Without one, Bunko uses 8000 or the next free port. With one, it fails if the port is taken. |
| `-d, --directory DIR` | current folder | A folder to serve, as a workspace. Repeat for more; folders named without `-d` come first. |
| `-b, --bind ADDR` | `127.0.0.1` | Address to listen on. The default keeps it to this machine; a Tailscale IP limits it to the tailnet; `0.0.0.0` opens it to every network. |
| `--hidden` | off | Also list and serve dotfiles |
| `--temp` | off | Serve the folders only until the server stops, without saving them |
| `--allow-home` | off | Serve your home folder without asking first (it asks in a terminal, and refuses otherwise) |
| `--no-index` | off | Keep no name-search index: a name search reads the folders instead, for up to 3 seconds |
| `--no-library` | off | Don't show your library's projects and workspaces, or their repositories |
| `--name NAME` | from the folder | The workspace's name, for one folder |
| `--server NAME` | your default server | A named server, with its own port and workspaces |
| `--public-url URL` | worked out | The address people use to reach this server, for [`bunko link`](#bunko-link). Set it behind a reverse proxy, or when the guess is wrong. |
| `--no-thumbnails` | off | Don't run ffmpeg for gallery thumbnails |
| `--cache-dir DIR` | `~/.cache/bunko` | Where thumbnails are cached |
| `-v, --verbose` | off | Log every request to stderr |
| `--version` | | Print the version |

**Name search** (`Ctrl+K`) looks names up in an index: an SQLite file on
disk, not in memory, so the server stays small (about 40 MB with a
500,000-name index). Each server keeps its own file in `~/.cache/bunko/index/`,
builds it when it starts, rebuilds it in the background every couple of
minutes while you search, and deletes it when it stops. As a guide, 500,000
names take about 70 MB of disk and a search about 50 ms.

The index is built by a walk that decides how far to read each folder,
shallow folders first:

- **Crowded folders** (more than 1,000 entries) are indexed with their
  subfolders' names but not their files, and not walked into.
- **Collections** (50 or more subfolders that look alike, such as a sweep's
  runs or a dataset's clips) are indexed with their subfolders' names, and not
  walked into. Bunko compares a sample of the subfolders' contents, with
  numbers and hashes ignored.
- **A budget** of 2 million names (about 300 MB of disk) caps the rest; since
  the walk is shallow first, what's left out is the deepest.

Crowded folders and collections are still there to browse, and Contents
search reads them when set to Everything. On a 2.4-million-file research
folder the index holds about 400,000 names and builds in about 5 seconds.

- **`--no-index`** keeps no file: each name search then reads the folders for
  up to 3 seconds and shows what it found.

## Access control

See [security.md](security.md). `--allow-user` and `--token` can't be combined.

| Option | Meaning |
|---|---|
| `--allow-user LOGIN` | Allow this Tailscale user. Repeat it for more users; wildcards work (`'*@example.com'`). Requires a loopback address (the default) and `tailscale serve` in front. |
| `--token` | Require an access token, creating one if needed |
| `--new-token` | Replace the token, then start. Implies `--token`. |
| `--token-file PATH` | Where the token lives (default `~/.config/bunko/token`) |

The `BUNKO_TOKEN` environment variable, when set, overrides the token file.

## `bunko link`

Prints the URL that opens a file or folder in the running Bunko that serves
it. Useful in scripts, and for AI agents, which can end their work with a
link to the report they just wrote.

| Command | Does |
|---|---|
| `bunko link report/RESULTS.html` | The app URL for that file |
| `bunko link train.log --line 420` | Opens a text file at line 420 |
| `bunko link` | The current folder |
| `bunko link --server team report.html` | Ask the server named `team` (or set `BUNKO_SERVER=team`) |
| `bunko servers` | Every running server, with its URL, folder, and name |

Each server records its folder and URL in `$XDG_RUNTIME_DIR/bunko/servers/`
(or `~/.cache/bunko/run/servers/`) while it runs. When folders nest, the
innermost server wins, unless `--server NAME` or `BUNKO_SERVER` names the
server to ask, as a script that starts its own server does. The URL is `--public-url` if one was given; your
Tailscale HTTPS name under `--allow-user`, when `tailscale` can report it;
otherwise the address the server listens on. `bunko link` exits with status 1,
and says why, when no running server serves the path or the path is hidden.

## `bunko doc` and `bunko skill`

Making and checking documents: see [documents.md](documents.md).

| Command | Does |
|---|---|
| `bunko skill install` | Install or update `/bunko` for Claude Code (`~/.claude/skills/bunko/`) and Codex (`~/.codex/prompts/bunko.md`) |
| `bunko skill install --agent claude` | Only one agent: `claude`, `codex`, or `all` (the default) |
| `bunko skill install --claude-dir DIR` | Also install into another Claude Code config folder (a second account's `CLAUDE_CONFIG_DIR`). Remembered in `~/.config/bunko/skills.json`, so later installs and upgrades update it too. Repeat for more. |
| `bunko skill install --forget-claude-dir DIR` | Stop installing into a folder added with `--claude-dir` (its copy stays) |
| `bunko skill show [NAME]` | Print a skill (default `bunko`) |

## `bunko token`

| Command | Does |
|---|---|
| `bunko token` | Print the token, creating it if needed |
| `bunko token --port 8100` | Print a sign-in link (`--host` changes the host name) |
| `bunko token --new` | Replace the token. Running servers pick it up on their next request. |

## `bunko service`

See [deployment.md](deployment.md#as-a-systemd-user-service).

| Command | Does |
|---|---|
| `bunko service install --name NAME -- ARGS...` | Write `~/.config/systemd/user/bunko-NAME.service` to run `bunko ARGS...`, then enable and start it |
| `bunko service install --name NAME --print -- ARGS...` | Print the unit file instead |
| `bunko service list` | Every Bunko service and its state |
| `bunko service status --name NAME` | `systemctl --user status` |
| `bunko service logs --name NAME` | Follow the journal |
| `bunko service restart --name NAME` | Restart, for example after upgrading |
| `bunko service uninstall --name NAME` | Stop, disable, and remove the unit |

`--name` defaults to `default`. Each service is its own server, named after it,
so two services never add their folders to one another.

## Environment

| Variable | Effect |
|---|---|
| `BUNKO_TOKEN` | Use this token instead of the token file |
| `BUNKO_SERVER` | The server commands are about, when `--server` isn't given, including the server `bunko link` and `bunko doc` links come from |
| `XDG_CONFIG_HOME` | Base for `bunko/token`, `bunko/state/`, `bunko/workspaces.json`, `bunko/servers/`, `bunko/skills.json`, `bunko/doc.json`, `bunko/themes/`, `bunko/styles/`, and systemd user units (default `~/.config`) |
| `XDG_CACHE_HOME` | Base for `bunko/thumbs`, the name index `bunko/index/`, extracted PDF and Office text `bunko/text/`, and `bunko/run/` (default `~/.cache`) |
| `CLAUDE_CONFIG_DIR` | Where `bunko skill install` puts the Claude Code skill (default `~/.claude`) |
| `CODEX_HOME` | Where `bunko skill install` puts the Codex prompt (default `~/.codex`) |
| `XDG_RUNTIME_DIR` | Base for `bunko/servers/`, the records `bunko link` reads (default `~/.cache/bunko/run`) |

## HTTP endpoints

Raw files are served at their natural paths. The app and its API live under
`/__bunko/`:

| Path | Returns |
|---|---|
| `/` | The app |
| `/<path>` | The raw file, with range requests. A folder redirects to the app. |
| `/__bunko/api/config` | Server info, the signed-in user, and which optional tools are available |
| `/__bunko/api/list?path=` | A folder's entries |
| `/__bunko/api/stat?path=` | Type, size, and modification time |
| `/__bunko/api/search?q=` | Names matching every word. `&in=NAME` keeps to one served folder. |
| `/__bunko/api/grep?q=` | Matching lines inside files. `&kinds=documents,data,code` picks kinds (none: everything); `&in=NAME` as above. |
| `/__bunko/api/thumb?path=` | A JPEG thumbnail, or 404 |
| `/__bunko/api/probe?path=` | Video frame rate, frame count, duration, and codec, or 404 |
| `/__bunko/api/office?path=&sheet=` | A Word document as HTML, or an Excel sheet as rows |
| `/__bunko/api/office-part?path=&part=` | An image inside a Word document |
| `/__bunko/api/library` | The library's projects (folders and sections, worktrees, Documents for ones made before 0.10) and workspaces (folders and sections, projects), or 404 with `--no-library`. A `POST` of `{"op": "section", "workspace" or "project": NAME, "folder": NAME, "icon": ICON or null}` makes or unmakes a section. |
| `/__bunko/api/workspaces` | A `POST` of `{"op": "remove", "name": NAME}` stops serving a folder |
| `/__bunko/api/places` | Your recent files, favorites, and tags. A `POST` with a JSON change updates them. |
| `/__bunko/logout` | Clears the token cookie |

Every `POST` needs the `X-Bunko-Request: 1` header. The `library` and `workspaces`
changes are allowed only on a server that listens on this machine alone, or for
its owner (`--owner`, or the first `--allow-user`). The API is internal and may change between versions.
