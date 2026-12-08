"""Command line: `bunko [PORT] [DIR] [options]`, plus `bunko service` and `bunko token`."""

from __future__ import annotations

import argparse
import getpass
import os
import signal
import socket
import sys
import threading
import time

from . import __version__, registry, saved
from .access import Access, TokenStore, is_loopback
from .catalog import Catalog, find_library
from .contents import ContentSearch
from .index import DEFAULT_MEMORY, SearchIndex, parse_size
from .media import Prober, Thumbnails
from .paths import HOME_WARNING, Root, Workspaces, reach, workspace_name
from .places import Places
from .server import DEFAULT_PORT, Server, bind, make_handler

EPILOG = """examples:
  bunko                          serve the current folder on port 8000 (or the next free one)
  bunko 8099 ~/reports           choose the port and folder
  bunko 8100 ~/reports --allow-user you@example.com
                                 recommended on a shared network: put `tailscale serve` in front
  bunko 8100 ~/reports -b 0.0.0.0 --token
                                 reachable from any network, with an access token

subcommands:
  bunko link PATH [--line N]                                 print the URL that opens PATH in a running bunko
  bunko servers                                              list the running servers
  bunko doc new|list|check|init|config|kind|layout|theme     make and check documents (see docs/documents.md)
  bunko skill install                                        install /bunko for Claude Code and Codex
  bunko service install|uninstall|status|logs|restart|list   run as a systemd user service
  bunko token [--new] [--port N]                             show or replace the access token

docs: https://github.com/ivanfarevalo/bunko/tree/main/docs"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bunko",
        description="Serve a folder read-only, with a browser UI that renders its files.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "target", nargs="*", help="a port number and/or folders, each served as a workspace"
    )
    parser.add_argument("-p", "--port", type=int, help=f"port (default {DEFAULT_PORT})")
    parser.add_argument(
        "-d",
        "--directory",
        action="append",
        dest="directories",
        help="a folder to serve as a workspace (default: the current one); repeat for more",
    )
    parser.add_argument(
        "-b",
        "--bind",
        default="127.0.0.1",
        help="address to listen on (default: 127.0.0.1, this machine only; 0.0.0.0 for every network)",
    )
    parser.add_argument("--hidden", action="store_true", help="also show and serve dotfiles")
    parser.add_argument(
        "--allow-home",
        action="store_true",
        help="serve your home folder without asking first",
    )
    parser.add_argument(
        "--index-memory",
        metavar="SIZE",
        default=None,
        help="memory for the name-search index, such as 128M or 1G (default 256M); 0 searches the disk instead",
    )
    parser.add_argument(
        "--no-index",
        action="store_true",
        help="keep no name-search index: a name search reads the disk, for up to a few seconds",
    )
    parser.add_argument(
        "--no-library",
        action="store_true",
        help="don't show your Bunko library's projects and workspaces (and their repositories)",
    )
    parser.add_argument(
        "--temp",
        action="store_true",
        help="serve the folders only until the server stops, without saving them",
    )
    parser.add_argument(
        "--name", help="the workspace's name, for one folder (default: from its own)"
    )
    parser.add_argument(
        "--owner",
        metavar="LOGIN",
        help="who may stop serving workspaces from the web page (default: the first --allow-user); "
        "on a server only this machine reaches, anyone may",
    )
    parser.add_argument(
        "--server",
        metavar="NAME",
        help="a named server, with its own port and workspaces (default: yours, or $BUNKO_SERVER)",
    )
    parser.add_argument(
        "--public-url",
        metavar="URL",
        help="the address people use to reach this server, for `bunko link` (e.g. behind a proxy)",
    )

    access = parser.add_argument_group("access control (see docs/security.md)")
    access.add_argument(
        "--allow-user",
        action="append",
        default=[],
        metavar="LOGIN",
        help="allow this Tailscale user; repeat for more, wildcards allowed (*@example.com). "
        "Requires -b 127.0.0.1 and `tailscale serve` in front",
    )
    access.add_argument("--token", action="store_true", help="require an access token")
    access.add_argument(
        "--new-token",
        action="store_true",
        help="replace the token before starting (implies --token)",
    )
    access.add_argument(
        "--token-file", metavar="PATH", help="where the token lives (default ~/.config/bunko/token)"
    )

    media = parser.add_argument_group("media")
    media.add_argument(
        "--no-thumbnails", action="store_true", help="don't generate thumbnails with ffmpeg"
    )
    media.add_argument(
        "--cache-dir", metavar="PATH", help="thumbnail cache (default ~/.cache/bunko)"
    )

    parser.add_argument("-v", "--verbose", action="store_true", help="log every request")
    parser.add_argument("--version", action="version", version="bunko " + __version__)
    return parser


def parse_args(argv=None):
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)  # options anywhere: bunko 8099 --server team ~/work
    given = []
    for item in args.target:
        if item.isdecimal() and not os.path.isdir(item):
            if args.port is not None:
                parser.error("more than one port given")
            args.port = int(item)
        else:
            given.append(item)
    if given or args.directories:  # folders named directly first, then each -d, in order
        args.directories = [*given, *(args.directories or [])]
    if args.new_token:
        args.token = True
    if args.allow_user and args.token:
        parser.error("choose one of --allow-user and --token")
    if args.public_url and not args.public_url.startswith(("http://", "https://")):
        parser.error("--public-url must start with http:// or https://")
    if args.allow_user and not is_loopback(args.bind):
        parser.error(
            "--allow-user trusts identity headers from `tailscale serve`, so bunko must listen "
            "only on loopback. Leave out -b, or use -b 127.0.0.1 (see docs/security.md)."
        )
    return args


def token_command(argv) -> None:
    parser = argparse.ArgumentParser(
        prog="bunko token", description="Show or replace the access token."
    )
    parser.add_argument(
        "--new", action="store_true", help="replace it; every signed-in browser must sign in again"
    )
    parser.add_argument("--port", type=int, help="print a sign-in link for this port")
    parser.add_argument("--host", default=socket.gethostname(), help="host name for the link")
    parser.add_argument("--token-file", metavar="PATH")
    args = parser.parse_args(argv)
    store = TokenStore(args.token_file)
    token = store.rotate() if args.new else store.ensure()
    if args.new:
        print(
            f"New token saved to {store.describe()}. Running servers pick it up on the next request."
        )
    if args.port:
        print(f"http://{args.host}:{args.port}/?token={token}")
    else:
        print(token)


def main(argv=None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["service"]:
        from .service import main as service_main

        return service_main(argv[1:])
    if argv[:1] == ["token"]:
        return token_command(argv[1:])
    if argv[:1] == ["link"]:
        return link_command(argv[1:])
    if argv[:1] == ["servers"]:
        return servers_command(argv[1:])
    if argv[:1] == ["skill"]:
        from .skills import main as skill_main

        return skill_main(argv[1:])
    if argv[:1] in (["doc"], ["report"]):  # "report": the name before 0.4.0
        from .doc.cli import main as doc_main

        return doc_main(argv[1:])

    if argv[:1] == ["up"]:
        return serve(argv[1:], adding=False)
    if argv[:1] == ["remove"]:
        return remove_command(argv[1:])
    if argv[:1] == ["workspaces"]:
        return workspaces_command(argv[1:])
    return serve(argv)


def serve(argv, adding: bool = True) -> None:
    """Serve folders: add them to the running server, or start one with the saved workspaces and them.

    adding=False is `bunko up`: start with the saved workspaces only, or say where the server already runs."""
    args = parse_args(argv)
    if adding:
        check_reach(args.directories or ["."], args.allow_home)
    try:
        name = saved.server_name(args.server)
        if not adding and args.directories:
            raise saved.SavedError(
                "bunko up starts the saved workspaces; to add a folder, run `bunko FOLDER`"
            )
        record = running_server(name)
        if record is not None:
            if not adding:
                print(f"The {describe(name)} is already running: {record['url']}")
                return None
            return add_to_running(name, record, args)
        saved.drop_temp(name)  # left over from a server that didn't stop cleanly
        if adding or not saved.load(name):
            saved.add(name, args.directories or ["."], temp=args.temp, name=args.name)
    except saved.SavedError as error:
        sys.exit(f"bunko: {error}")
    entries = [entry for entry in saved.load(name) if os.path.isdir(entry["root"])]
    for entry in saved.load(name):
        if not os.path.isdir(entry["root"]):
            print(f"bunko: skipping {entry['name']}: {entry['root']} isn't there", file=sys.stderr)
    if not entries:
        sys.exit("bunko: none of the saved workspaces' folders are there")
    server = build_server(args, [(entry["name"], entry["root"]) for entry in entries])
    print_banner(server, args)
    port = server.server_address[1]
    url = args.public_url or registry.public_url(args.bind, port, access_mode(args))
    handler = server.RequestHandlerClass
    handler.server_name = name
    handler.owner = args.owner or (args.allow_user[0] if args.allow_user else None)
    handler.local_only = is_loopback(args.bind)

    def record_now():
        served = [(key, root.real) for key, root in handler.root.roots.items()]
        library = [(key, root.real) for key, root in handler.root.library_roots().items()]
        return registry.register(
            served, args.hidden, args.bind, port, url, server=name, library=library
        )

    record = record_now()
    threading.Thread(
        target=watch_saved, args=(name, handler, args.hidden, record_now), daemon=True
    ).start()
    # systemd stops services with SIGTERM; exiting through Python lets `finally` clean up.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        registry.unregister(record)
        saved.drop_temp(name)
        server.server_close()
    return None


def check_reach(folders, allowed: bool, ask=input) -> None:
    """Refuse the filesystem root, and folders holding the home folder; serve the home folder itself only once
    the user says yes (or passed --allow-home)."""
    for given in folders:
        how = reach(given)
        if how == "everything":
            sys.exit(
                f"bunko: won't serve {os.path.abspath(os.path.expanduser(given))}: it holds every home folder. "
                "Serve your own, or the folders you need."
            )
        if how != "home" or allowed:
            continue
        warning = HOME_WARNING.format(path=os.path.expanduser("~"))
        if not sys.stdin.isatty():
            sys.exit(f"bunko: {warning} To serve it anyway, run again with --allow-home.")
        print(warning, "`bunko servers` shows who can reach it.", file=sys.stderr)
        if ask("Serve it? [y/N] ").strip().lower() not in ("y", "yes"):
            sys.exit("bunko: not served")


def describe(name: str) -> str:
    return "Bunko server" if name == saved.DEFAULT else f"Bunko server {name!r}"


def running_server(name: str):
    """The record of this user's running server with that name, or None."""
    for record in registry.running():
        if record.get("server", saved.DEFAULT) == name:
            return record
    return None


def add_to_running(name: str, record: dict, args) -> None:
    """Add folders to a running server through its saved list, and print their links once it serves them."""
    if "workspaces" not in record:
        sys.exit(
            f"bunko: a Bunko from before workspaces is running at {record['url']}, and can't take more folders. "
            "Restart it, or start another server with --server NAME."
        )
    if args.port is not None and args.port != record["port"]:
        print(
            f"bunko: the {describe(name)} already runs on port {record['port']}; adding to it",
            file=sys.stderr,
        )
    added = saved.add(name, args.directories or ["."], temp=args.temp, name=args.name)
    for _ in range(50):  # it checks its list every half second
        live = running_server(name) or record
        served = {item["name"] for item in live.get("workspaces", [])}
        if all(entry["name"] in served for entry in added):
            break
        time.sleep(0.1)
    for entry in added:
        print(registry.app_url(record["url"], entry["name"]))
    return


def watch_saved(name: str, handler, show_hidden: bool, record_now) -> None:
    """Keep the running server's workspaces in step with its saved list, and its library sections with the
    library."""
    path = saved.list_path(name)

    def stamp():
        try:
            return os.stat(path).st_mtime_ns
        except OSError:
            return None

    seen = stamp()
    ticks = 0
    while True:
        time.sleep(0.5)
        ticks += 1
        catalog = handler.root.catalog
        if catalog and ticks % 4 == 0 and catalog.refresh():
            handler.index.built_at = 0
            handler.index.refresh()
            record_now()
        now = stamp()
        if now == seen:
            continue
        seen = now
        entries = [entry for entry in saved.load(name) if os.path.isdir(entry["root"])]
        if not entries:
            continue  # keep serving what it serves rather than nothing
        roots = {entry["name"]: Root(entry["root"], show_hidden) for entry in entries}
        current = {key: root.real for key, root in handler.root.roots.items()}
        if {key: root.real for key, root in roots.items()} == current:
            continue
        handler.root.roots = roots
        handler.index.built_at = 0  # stale: walk the new set
        handler.index.refresh()
        record_now()


def remove_command(argv) -> None:
    parser = argparse.ArgumentParser(
        prog="bunko remove", description="Stop serving a workspace. Nothing on disk changes."
    )
    parser.add_argument("workspace", help="its name, or its folder")
    parser.add_argument("--server", help="a named server (default: yours, or $BUNKO_SERVER)")
    args = parser.parse_args(argv)
    try:
        name = saved.server_name(args.server)
        entry = saved.remove(name, args.workspace)
    except saved.SavedError as error:
        sys.exit(f"bunko remove: {error}")
    print(f"Stopped serving {entry['name']} ({entry['root']}).")


def workspaces_command(argv) -> None:
    parser = argparse.ArgumentParser(
        prog="bunko workspaces",
        description="The workspaces a server serves, or will when it starts.",
    )
    parser.add_argument("--server", help="a named server (default: yours, or $BUNKO_SERVER)")
    args = parser.parse_args(argv)
    try:
        name = saved.server_name(args.server)
    except saved.SavedError as error:
        sys.exit(f"bunko workspaces: {error}")
    record = running_server(name)
    entries = saved.load(name)
    print(
        f"{describe(name)}: "
        + (f"running at {record['url']}" if record else "not running (start it: bunko up)")
    )
    for entry in entries:
        note = "  (until it stops)" if entry.get("temp") else ""
        print(f"  {entry['name']:<16} {entry['root']}{note}")
    if not entries:
        print("  none saved yet: run `bunko` in a folder to serve it")


def link_command(argv) -> None:
    parser = argparse.ArgumentParser(
        prog="bunko link",
        description="Print the URL that opens a file or folder in the running bunko that serves it.",
    )
    parser.add_argument("path", nargs="?", default=".", help="file or folder (default: current)")
    parser.add_argument("--line", type=int, metavar="N", help="open a text file at this line")
    parser.add_argument(
        "--server",
        help="ask this named server (default: $BUNKO_SERVER, else whichever serves the path most closely)",
    )
    args = parser.parse_args(argv)
    path = os.path.expanduser(args.path)
    if not os.path.exists(path):
        sys.exit(f"bunko link: no such file or folder: {args.path}")
    name = registry.server_named(args.server)
    records = registry.running_named(name)
    if name and not records:
        sys.exit(f"bunko link: no Bunko server named {name!r} is running (see `bunko servers`)")
    found = registry.server_for(path, records)
    if found is None:
        folder = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
        if name:
            problem = f"the Bunko server {name!r} doesn't serve"
            start = f"bunko --server {name} {folder}" if name != "default" else f"bunko {folder}"
        else:
            problem, start = "no running bunko serves", f"bunko {folder}"
        sys.exit(f"bunko link: {problem} {os.path.abspath(path)}\n  serve it with: {start}")
    record, rel = found
    if registry.is_hidden(rel) and not record["hidden"]:
        sys.exit(f"bunko link: {rel} is a dotfile path, which the server at {record['url']} hides")
    print(registry.app_url(record["url"], rel, args.line))


def servers_command(argv) -> None:
    argparse.ArgumentParser(
        prog="bunko servers", description="List the running servers."
    ).parse_args(argv)
    records = registry.running()
    for record in records:
        name = record.get("server", "default")
        named = "" if name == "default" else f"  [{name}]"
        print(f"{record['url']}  {record['root']}{named}  (pid {record['pid']})")
    if not records:
        print("No bunko servers running.")


def access_mode(args) -> str:
    return "tailscale" if args.allow_user else "token" if args.token else "open"


def index_memory(args) -> int:
    if getattr(args, "no_index", False):
        return 0
    given = getattr(args, "index_memory", None)
    if given is None:
        return DEFAULT_MEMORY
    try:
        return parse_size(given)
    except ValueError as error:
        sys.exit(f"bunko: --index-memory: {error}")


def build_server(args, folders=None) -> Server:
    """Set up the workspaces ([(name, folder)]; by default the folders given), their services, and the socket."""
    if folders is None:
        folders = []
        for given in args.directories or ["."]:
            directory = os.path.abspath(os.path.expanduser(given))
            if not os.path.isdir(directory):
                sys.exit("bunko: not a directory: " + directory)
            folders.append((workspace_name(directory, [name for name, _ in folders]), directory))
    library = None if getattr(args, "no_library", False) else find_library()
    catalog = Catalog(library, args.hidden) if library else None
    if catalog:
        catalog.refresh()
    root = Workspaces(folders, args.hidden, catalog)
    index = SearchIndex(root, index_memory(args))
    tokens = TokenStore(args.token_file) if args.token else None
    if tokens and args.new_token:
        tokens.rotate()
    elif tokens:
        tokens.ensure()
    handler = make_handler(
        root,
        index,
        contents=ContentSearch(root, index),
        thumbs=Thumbnails(args.cache_dir, enabled=not args.no_thumbnails),
        prober=Prober(),
        places=Places(root),
    )
    server = bind(handler, args.bind, args.port or DEFAULT_PORT, args.port is not None)
    # The cookie name includes the port, which is only known once bound.
    handler.access = Access(access_mode(args), server.server_address[1], tokens, args.allow_user)
    server.verbose = args.verbose
    index.refresh()
    return server


def ways_to_reach(port: int) -> str:
    """For a plain `bunko`: how to open it from another machine, and the other ways to run it, one line each."""
    user = getpass.getuser()
    remote = (os.environ.get("SSH_CONNECTION") or "").split()
    host = (
        remote[2] if len(remote) == 4 else socket.gethostname()
    )  # the address this SSH session came in on
    forward = f"ssh -L {port}:localhost:{port} {user}@{host}"
    lead = (
        "  You're on a remote machine: from your laptop, forward the port, then open the link above"
        if remote
        else "  Only this machine can connect. From another computer, forward the port"
    )
    return "\n".join(
        [
            f"{lead}:",
            f"      {forward}",
            "  Or run it another way:",
            "      your tailnet, named people:  bunko --allow-user you@example.com"
            f"   (then: sudo tailscale serve --bg --https={port} http://127.0.0.1:{port})",
            "      anyone with a token:         bunko -b 0.0.0.0 --token",
            "      every network, no login:     bunko -b 0.0.0.0"
            "   (anyone who can reach this machine can read these files)",
            "  More: docs/security.md",
        ]
    )


def print_banner(server: Server, args) -> None:
    """Say what is served, where, and how it's protected."""
    handler = server.RequestHandlerClass
    port = server.server_address[1]
    mode = handler.access.mode
    notes = ["read-only"]
    if args.hidden:
        notes.append("dotfiles visible")
    memory = handler.index.memory
    notes.append(f"name index up to {memory // 2**20} MB" if memory else "no name index")
    notes.append(
        {
            "open": "no access control",
            "token": "token required",
            "tailscale": "Tailscale users: " + ", ".join(args.allow_user),
        }[mode]
    )
    folders = ", ".join(
        f"{root.real} as {name}" if len(handler.root.roots) > 1 else root.real
        for name, root in handler.root.roots.items()
    )
    print(f"bunko {__version__}  serving {folders} ({'; '.join(notes)})")

    exposed = args.bind in ("0.0.0.0", "::")
    links = [f"http://{'localhost' if exposed else args.bind}:{port}/"]
    if exposed:
        links.append(f"http://{socket.gethostname()}:{port}/")
    if mode == "token":
        if sys.stdout.isatty():
            token = handler.access.tokens.current()
            links = [link + "?token=" + token for link in links]
        else:
            # Never write the secret into service logs.
            print(f"  token: run `bunko token --port {port}` to print a sign-in link")
    for link in links:
        print("  " + link)
    if mode == "tailscale":
        print(
            f"  put Tailscale in front:  tailscale serve --bg --https={port} http://127.0.0.1:{port}"
        )
    if is_loopback(args.bind) and mode == "open" and sys.stdout.isatty():
        print(ways_to_reach(port))
    elif is_loopback(args.bind) and mode != "tailscale":
        print(
            f"  only this machine can connect. From elsewhere: ssh -L {port}:localhost:{port} "
            f"{socket.gethostname()}, or choose an address with -b (see docs/security.md)."
        )
    if mode == "open" and not is_loopback(args.bind):
        print(
            "  warning: anyone who can reach this address can read these files. See docs/security.md."
        )
    if sys.stdout.isatty():
        from .skills import installed

        if not installed():
            print(
                "  tip: `bunko skill install` adds /bunko, so Claude Code and Codex can write documents here."
            )
    sys.stdout.flush()


if __name__ == "__main__":
    main()
