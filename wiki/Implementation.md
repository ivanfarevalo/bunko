# Implementation

How Bunko is built, and why. The file-by-file layout is in
[docs/development.md](../docs/development.md#layout).

## Shape of the system

```
browser ──HTTP──> ThreadingHTTPServer ──> Handler (server.py)
                                            │
          ┌───────────────┬─────────────────┼──────────────┬──────────────┐
       Access       Workspaces         SearchIndex     ContentSearch    Places
     (access.py)    (paths.py)         (index.py)      (contents.py)  (places.py)
                    a Root each,       Survey          text of PDF,
                    Catalog            (survey.py)     Word, Excel
                    (catalog.py)                       (extract.py)
                                                        Thumbnails, Prober (media.py)
                                                        Office (office/)
```

`Workspaces` holds a `Root` for each served folder and the `Catalog`, which
maps the library's paths (`_projects/…`, `_workspaces/…`) to real folders.

- **One process, standard library only.** `http.server.ThreadingHTTPServer`
  with HTTP/1.1 keep-alive, one thread per connection.
- **The handler only does HTTP.** It routes, checks access, and responds.
  Everything else is a service with no knowledge of HTTP, bound to the handler
  by `make_handler(root, index, **services)`. Tests build servers with just the
  services they need.
- **API endpoints are a table.** `/__bunko/api/<name>` looks the name up in
  `ENDPOINTS` or `PATH_ENDPOINTS`. Path endpoints get the resolved path and its
  `stat` result, so the access check happens in exactly one place.

## URLs

| URL | Serves |
|---|---|
| `/` | The app shell (`index.html`) |
| `/#/<workspace>/<path>?line=&q=&t=&sheet=` | A view in the app. Routing is by the hash, so the server never confuses an app route with a file. With one served folder the workspace name is left out. Library paths start with `_projects/` or `_workspaces/`. |
| `/<path>` | The raw file, as `http.server` would serve it, with range requests and ETags |
| `/__bunko/static/...` | The app's own files |
| `/__bunko/api/...` | JSON: `config`, `stat`, `list`, `search`, `grep`, `places`, `library`, `thumb`, `probe`, `office`, `office-part` |

Keeping raw files at their natural paths is what lets served HTML reports load
their own data and images, and lets `curl` keep working.

## Path safety

`Root.resolve` is the single gate. It rejects `..`, null bytes, and encoded
separators, hides dotfiles unless `--hidden` is set, and follows symlinks to
check where they really land. Symlinks may leave the served folder (data often
lives on another disk) but may not reach a dotfile. Credential files
(`*.pem`, `*.key`, `id_rsa*`, `credentials*.json`, …) are hidden even with
`--hidden`. Listings, the name index, content search, and places all use the
same rules.

## Access

`Access.decide` runs on every request and returns a `Decision`:

- **open:** everyone is allowed.
- **tailscale:** Bunko listens on loopback behind `tailscale serve`, which
  strips any identity headers a client sends and adds the real
  `Tailscale-User-Login`. Logins are matched against `--allow-user` patterns.
  The login also keys each person's places.
- **token:** the token arrives once (link, form, or `Authorization: Bearer`),
  then lives in an `HttpOnly` cookie holding an HMAC of it, named by port. The
  token file is re-read when it changes, so rotation needs no restart.

There are three write endpoints, and each requires a custom header and a JSON
content type and checks `Sec-Fetch-Site`, which together stop cross-site
requests:

- `POST /__bunko/api/places`: a person's own recent files, favorites, and tags.
- `POST /__bunko/api/workspaces`: stop serving a folder.
- `POST /__bunko/api/library`: show a folder as a section of a project or
  workspace, written to its `bunko.json` in the library.

The last two are allowed only on a server this machine alone can reach, or for
the server's owner (`--owner`, by default the first `--allow-user`).

## State Bunko keeps

Nothing is written to the served folder. `storage.py` decides where things go:

| What | Where |
|---|---|
| Access token | `~/.config/bunko/token` (mode 0600) |
| Recent, favorites, tags | `~/.config/bunko/state/<hash of root>.json`, a section per user |
| Thumbnails | `~/.cache/bunko/thumbs/`, keyed by path, mtime, and size |
| Name index | `~/.cache/bunko/index/<pid>.<hash>.db`, an SQLite file per server, deleted when it stops |
| Extracted text | `~/.cache/bunko/text/`: the text of PDF, Word, and Excel files, for content search |
| Served folders | `~/.config/bunko/workspaces.json`, or `servers/<name>.json` for a named server |
| Skill installs | `~/.config/bunko/skills.json`: extra Claude config folders to install `/bunko` into |
| The library | `~/Bunko`: documents, notes, and experiments by project and workspace, written by `bunko doc` |
| Service units | `~/.config/systemd/user/bunko-<name>.service` |
| Running servers | `$XDG_RUNTIME_DIR/bunko/servers/<pid>.json` (or `~/.cache/bunko/run/`): folder, address, and public URL, for `bunko link`. Removed on exit; a stale one is dropped when its process or port is gone. |
| Browser preferences | `localStorage`: theme, sidebar width, open folders, collapsed sections, viewer settings |

## Search

- **Names:** a survey (`survey.py`) walks the served folders shallow first and
  writes their paths to an SQLite file, rebuilt in the background when older
  than two minutes. Crowded folders (over 1,000 entries) and collections (50
  or more look-alike subfolders) are indexed by their subfolders' names but
  not walked into, and a budget of two million names caps the rest. The file
  also keeps a map of the folders. Searches rank exact and prefix name matches
  first. With `--no-index` there's no file, and each search reads the disk for
  a few seconds. See the [search design](Search-Design.md).
- **Contents:** by kind of file (documents, data, code), the files come from
  the index by extension; Everything walks the folders live. ripgrep with
  JSON output when installed, otherwise a Python scan. PDF, Word, and Excel
  are read through their cached text (`extract.py`). Both have a time budget
  and result caps, and every hit is re-checked against `Root.resolve`.

## Office files

`bunko/office/` converts Word and Excel with the standard library:

- `common.py` opens the zip and parses XML through a tree builder that strips
  namespaces and refuses any DOCTYPE. Every part is read through a capped
  reader, whatever size the zip claims.
- `word.py` walks the document body into HTML. It resolves styles (headings,
  code, quotes, captions), numbering (Word counts per list definition, so
  lists continue across separate numbering instances), tables with merged
  cells, images, links (only `http`, `https`, and `mailto`), and footnotes.
- `excel.py` streams each sheet with a SAX-style target, keeping only values.
  Shared strings, cell styles, and the 1900 and 1904 date systems decide how
  each value reads.
- `Office` caches the last few results by path, mtime, and size.

The browser sanitizes the Word HTML again with DOMPurify, and loads embedded
images through `office-part`, which serves only raster types from the
document's `word/` folder, under a sandboxing CSP.

## The browser app

- **Native ES modules, no build step.** `static/js/app.js` is the entry point.
  It parses the hash, asks the server for the path's `stat`, and hands a `ctx`
  object to the viewer for that file kind. Viewers live in
  `static/js/viewers/`, grouped by family.
- **The `ctx` contract.** A viewer appends to `ctx.el`, checks `ctx.alive()`
  after every `await` (a newer navigation may have started), and registers
  `ctx.cleanup`, `ctx.mounted`, `ctx.actions` (top-bar buttons), or
  `ctx.reload` as needed. It calls `ctx.rerender()` instead of importing the
  router, which keeps the module graph free of cycles.
- **Large data stays fast.** Text and tables load in chunks with HTTP range
  requests. Tables are virtualized, drawing only the rows on screen. Folders
  draw in batches as you scroll.
- **Live reload** polls `stat` for the open path every 2.5 seconds while the
  tab is visible.
- **Styling** is one stylesheet with design tokens as CSS variables, redefined
  for dark mode.

## Testing

- `tests/test_*.py`: 285 unit tests in ten files (the server, features,
  Office files, the index, content kinds, workspaces, the library view, links,
  and the document kit), many against real servers on loopback ports,
  including hostile inputs (path tricks, entity bombs, oversized parts,
  cross-site writes).
- `tests/e2e.py`: 244 browser checks in Google Chrome over a generated demo
  tree, with screenshots.
- `tests/office_samples.py` writes valid `.docx` and `.xlsx` files from
  scratch. They were also checked against files written by pandoc,
  LibreOffice, and openpyxl.

## Decisions

| Decision | Why |
|---|---|
| Standard library only | Runs on any server with Python, including ones where nothing can be installed. Ships as one `.pyz`. |
| Hash routing, raw files at natural URLs | `http.server` compatibility: reports, `curl`, and relative links keep working. |
| Read-only | Safe to point at real data; keeps the product focused. |
| Tailscale identity as the recommended mode | Real per-person identity and HTTPS without running an auth system. |
| Places stored on the server | They follow a person between devices, and survive clearing the browser. |
| Office conversion on the server | Keeps the client simple. The extracted text feeds content search (0.9.1) and will feed AI questions. |
| ES modules instead of one script | Clear module boundaries without adding a build step. |
| Own color palette and look | Bunko shouldn't imitate any particular product. |
