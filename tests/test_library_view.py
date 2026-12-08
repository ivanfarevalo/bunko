"""The library's projects and workspaces in the server. Run with: python3 -m unittest discover -s tests"""

import http.client
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import quote

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from bunko import registry
from bunko import server as bunko
from bunko.catalog import Catalog, servable
from bunko.contents import ContentSearch
from bunko.index import SearchIndex
from bunko.paths import Workspaces


def git(*args, cwd):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


class LibraryInTheServer(unittest.TestCase):
    """A library with a project (a repository and one more worktree) in a workspace that lists a data folder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(os.path.realpath(cls.tmp.name))
        cls.base = base
        repo = base / "code" / "app"
        (repo / "src").mkdir(parents=True)
        (repo / "src" / "gate.py").write_text("THRESHOLD = 3\n")
        (repo / "deploy.pem").write_text("secret")
        git("init", "-q", cwd=repo)
        git("add", "-A", cwd=repo)
        git("commit", "-qm", "start", cwd=repo)
        git("worktree", "add", "-q", "-b", "quick", str(base / "trees" / "quick-test"), cwd=repo)
        cls.repo = repo
        lib = base / "Bunko"
        write(lib / "projects" / "app" / "bunko.json", {"repo": str(repo), "workspace": "team"})
        (lib / "projects" / "app" / "docs").mkdir()
        (lib / "projects" / "app" / "docs" / "plan.html").write_text("<h1>Plan</h1>")
        write(lib / "projects" / "notes" / "bunko.json", {"repo": str(base / "plain")})  # no git
        (base / "plain").mkdir()
        (base / "plain" / "idea.md").write_text("# Idea")
        (base / "data").mkdir()
        (base / "data" / "runs.csv").write_text("a,b\n")
        write(
            lib / "workspaces" / "team" / "bunko.json",
            {"folders": [str(base / "data"), "/", str(base / "missing")]},
        )
        cls.lib = lib
        cls.catalog = Catalog(str(lib))
        cls.catalog.refresh()
        roots = Workspaces([("files", str(base / "data"))], catalog=cls.catalog)
        cls.roots = roots
        index = SearchIndex(roots)
        cls.index = index
        handler = bunko.make_handler(roots, index, contents=ContentSearch(roots, index))
        cls.server = bunko.Server(("127.0.0.1", 0), handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        index.refresh()
        while index.building or not index.built_at:
            time.sleep(0.01)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", quote(path, safe="/?=&%"))
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status, body

    def api(self, name, **params):
        query = "&".join(f"{key}={quote(value, safe='')}" for key, value in params.items())
        status, body = self.get(f"/__bunko/api/{name}?{query}")
        return status, json.loads(body)

    def test_the_sidebar_gets_projects_and_workspaces(self):
        status, data = self.api("library")
        self.assertEqual(status, 200)
        app = next(project for project in data["projects"] if project["name"] == "app")
        self.assertEqual(app["documents"], "_projects/app/documents")
        self.assertEqual(app["workspace"], "team")
        trees = [(tree["name"], tree["branch"], tree["main"]) for tree in app["worktrees"]]
        self.assertEqual(trees[0][0::2], ("main", True))
        self.assertEqual(trees[1], ("quick-test", "quick", False))
        notes = next(project for project in data["projects"] if project["name"] == "notes")
        self.assertEqual(notes["worktrees"], [])  # not a git checkout: its folder instead
        self.assertEqual(notes["folder"]["path"], "_projects/notes/folder/plain")
        (team,) = data["workspaces"]
        self.assertEqual(
            (team["projects"], [f["name"] for f in team["folders"]]), (["app"], ["data"])
        )

    def test_library_folders_are_served_at_their_paths(self):
        status, body = self.get("/_projects/app/documents/docs/plan.html")
        self.assertEqual((status, body), (200, b"<h1>Plan</h1>"))
        status, body = self.get("/_projects/app/worktrees/main/src/gate.py")
        self.assertEqual((status, body), (200, b"THRESHOLD = 3\n"))
        status, _ = self.get("/_projects/app/worktrees/quick-test/src/gate.py")
        self.assertEqual(status, 200)
        status, _ = self.get("/_workspaces/team/folders/data/runs.csv")
        self.assertEqual(status, 200)
        status, body = self.get("/_projects/notes/folder/plain/idea.md")
        self.assertEqual((status, body), (200, b"# Idea"))
        _, listing = self.api("list", path="_projects/app/documents")
        self.assertEqual(
            [entry["name"] for entry in listing["entries"]], ["docs"]
        )  # bunko.json hidden

    def test_records_credentials_and_unlisted_paths_stay_hidden(self):
        for path in (
            "/_projects/app/documents/bunko.json",
            "/_workspaces/team/documents/bunko.json",
            "/_projects/app/worktrees/main/deploy.pem",
            "/_projects/app/worktrees/main/.git/config",
            "/_projects/app/worktrees/other/src/gate.py",
            "/_projects/app",
            "/_workspaces/team/folders/root/etc/passwd",
        ):
            status, _ = self.get(path)
            self.assertIn(
                status, (302, 404), path
            )  # an unknown first segment redirects into a served folder
        _, listing = self.api("list", path="_projects/app/worktrees/main")
        self.assertNotIn("deploy.pem", [entry["name"] for entry in listing["entries"]])

    def test_search_covers_documents_and_the_main_checkout_once(self):
        _, found = self.api("search", q="gate.py")
        self.assertEqual(found["results"], ["_projects/app/worktrees/main/src/gate.py"])
        _, found = self.api("search", q="plan")
        self.assertIn("_projects/app/documents/docs/plan.html", found["results"])

    def test_links_to_library_files(self):
        record = {
            "workspaces": [{"name": "files", "root": str(self.base / "data")}],
            "library": [
                {"name": key, "root": root.real} for key, root in self.roots.library_roots().items()
            ],
        }
        doc = self.lib / "projects" / "app" / "docs" / "plan.html"
        self.assertEqual(
            registry.server_for(str(doc), [record])[1], "_projects/app/documents/docs/plan.html"
        )
        tree = self.base / "trees" / "quick-test" / "src" / "gate.py"
        self.assertEqual(
            registry.server_for(str(tree), [record])[1],
            "_projects/app/worktrees/quick-test/src/gate.py",
        )

    def test_a_project_can_hide_its_worktrees(self):
        catalog = Catalog(str(self.lib))
        path = self.lib / "projects" / "app" / "bunko.json"
        record = json.loads(path.read_text())
        try:
            write(path, {**record, "worktrees": False})
            catalog.refresh()
            app = next(project for project in catalog.view["projects"] if project["name"] == "app")
            self.assertEqual(app["worktrees"], [])
            self.assertNotIn("_projects/app/worktrees/main", catalog.roots)
        finally:
            write(path, record)

    def test_changes_to_the_library_show_on_refresh(self):
        catalog = Catalog(str(self.lib))
        catalog.refresh()
        self.assertFalse(catalog.refresh())
        extra = self.lib / "workspaces" / "later"
        write(extra / "bunko.json", {})
        try:
            self.assertTrue(catalog.refresh())
            self.assertIn("_workspaces/later/documents", catalog.roots)
        finally:
            (extra / "bunko.json").unlink()
            extra.rmdir()

    def test_a_project_without_git_can_be_the_home_folder_but_not_above_it(self):
        catalog = Catalog(str(self.lib))

        def folder():
            catalog.refresh()
            notes = next(
                project for project in catalog.view["projects"] if project["name"] == "notes"
            )
            return notes["folder"]

        with mock.patch.dict(os.environ, {"HOME": str(self.base / "plain")}):
            self.assertIsNotNone(folder())  # recorded with --allow-home
        with mock.patch.dict(os.environ, {"HOME": str(self.base / "plain" / "me")}):
            self.assertIsNone(folder())  # it holds the home folder

    def test_home_is_allowed_and_root_and_above_it_are_not(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.base / "code")}):
            self.assertTrue(servable(str(self.base / "code")))
            self.assertFalse(servable(str(self.base)))  # holds the home folder
            self.assertFalse(servable("/"))
            self.assertTrue(servable(str(self.repo)))

    def test_serving_the_home_folder_asks_first(self):
        from bunko.cli import check_reach

        with mock.patch.dict(os.environ, {"HOME": str(self.base / "code")}):
            home = str(self.base / "code")
            with mock.patch("sys.stdin.isatty", return_value=True):
                check_reach([home], False, ask=lambda _prompt: "y")
                with self.assertRaises(SystemExit):
                    check_reach([home], False, ask=lambda _prompt: "")
            with mock.patch("sys.stdin.isatty", return_value=False), self.assertRaises(
                SystemExit
            ) as refused:
                check_reach([home], False)
            self.assertIn("--allow-home", str(refused.exception))
            check_reach([home], True)
            check_reach([str(self.repo)], False)
            for everything in ("/", str(self.base)):
                with self.assertRaises(SystemExit):
                    check_reach([everything], True)


if __name__ == "__main__":
    unittest.main()
