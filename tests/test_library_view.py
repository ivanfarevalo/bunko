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


class ProjectFolders(unittest.TestCase):
    """A project in today's shape (folders/, with a section), and one from before it, moved later."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(os.path.realpath(cls.tmp.name))
        (base / "clips").mkdir()
        (base / "clips" / "a.mp4").write_text("")
        lib = base / "Bunko"
        new = lib / "projects" / "new"
        write(
            new / "bunko.json",
            {"repo": str(base / "nowhere"), "sections": {"experiments": "flask"}},
        )
        (new / "folders" / "docs").mkdir(parents=True)
        (new / "folders" / "docs" / "plan.html").write_text("<h1>Plan</h1>")
        (new / "folders" / "experiments").mkdir()
        (new / "folders" / "clips").symlink_to(base / "clips")
        old = lib / "projects" / "old"
        write(old / "bunko.json", {"repo": str(base / "nowhere")})
        (old / "docs").mkdir(parents=True)
        (old / "docs" / "notes.html").write_text("<h1>Notes</h1>")
        cls.old = old
        cls.catalog = Catalog(str(lib))
        cls.catalog.refresh()
        roots = Workspaces([("served", str(base / "clips"))], catalog=cls.catalog)
        index = SearchIndex(roots, enabled=False)
        handler = bunko.make_handler(roots, index, server_name="t", local_only=True)
        cls.server = bunko.Server(("127.0.0.1", 0), handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json", "X-Bunko-Request": "1"}
        conn.request(method, path, body=json.dumps(body) if body else None, headers=headers)
        response = conn.getresponse()
        raw = response.read()
        location = response.getheader("Location")
        conn.close()
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        return response.status, data, location

    def projects(self):
        _, data, _ = self.request("GET", "/__bunko/api/library")
        return {project["name"]: project for project in data["projects"]}

    def test_projects_show_their_folders_and_sections(self):
        found = self.projects()
        new, old = found["new"], found["old"]
        self.assertEqual(
            [(f["name"], f["path"], f["section"]) for f in new["folders"]],
            [
                ("clips", "_projects/new/folders/clips", None),
                ("docs", "_projects/new/folders/docs", None),
                ("experiments", "_projects/new/folders/experiments", "flask"),
            ],
        )
        self.assertFalse(new["has_documents"])
        self.assertEqual((old["folders"], old["has_documents"]), ([], True))
        status, _, _ = self.request("GET", "/_projects/new/folders/docs/plan.html")
        self.assertEqual(status, 200)

    def test_the_page_makes_a_project_folder_a_section(self):
        status, data, _ = self.request(
            "POST",
            "/__bunko/api/library",
            {"op": "section", "project": "new", "folder": "clips", "icon": "database"},
        )
        self.assertEqual(status, 200)
        new = next(project for project in data["projects"] if project["name"] == "new")
        self.assertEqual({f["name"]: f["section"] for f in new["folders"]}["clips"], "database")
        self.request(
            "POST",
            "/__bunko/api/library",
            {"op": "section", "project": "new", "folder": "clips", "icon": None},
        )
        status, _, _ = self.request(
            "POST",
            "/__bunko/api/library",
            {"op": "section", "project": "nobody", "folder": "clips", "icon": "docs"},
        )
        self.assertEqual(status, 400)

    def test_old_links_follow_a_moved_project(self):
        from bunko.doc import library

        status, _, _ = self.request(
            "GET", "/__bunko/api/stat?path=_projects/old/documents/docs/notes.html"
        )
        self.assertEqual(status, 200)
        library.to_folders(str(self.old))
        try:
            self.catalog.refresh()
            status, data, _ = self.request(
                "GET", "/__bunko/api/stat?path=_projects/old/documents/docs/notes.html"
            )
            self.assertEqual(
                (status, data["moved"]), (404, "_projects/old/folders/docs/notes.html")
            )
            status, _, location = self.request("GET", "/_projects/old/documents/docs/notes.html")
            self.assertEqual((status, location), (302, "/_projects/old/folders/docs/notes.html"))
            status, data, _ = self.request(
                "GET", "/__bunko/api/stat?path=_projects/old/documents/nothing"
            )
            self.assertNotIn("moved", data)
        finally:
            for name in os.listdir(self.old / "folders"):
                os.rename(self.old / "folders" / name, self.old / name)
            os.rmdir(self.old / "folders")
            self.catalog.refresh()


class WorkspaceFolders(unittest.TestCase):
    """A workspace whose folders/ holds a folder of its own and a link to one elsewhere, which is a section; the
    served folder links to the same place."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(os.path.realpath(cls.tmp.name))
        (base / "results").mkdir()
        (base / "results" / "run.csv").write_text("a,b\n")
        (base / "served").mkdir()
        (base / "served" / "results").symlink_to(base / "results")
        lib = base / "Bunko"
        team = lib / "workspaces" / "team"
        write(team / "bunko.json", {"sections": {"results": "flask", "gone": "chart"}})
        (team / "styles" / "house").mkdir(parents=True)
        (team / "folders" / "reports").mkdir(parents=True)
        (team / "folders" / "reports" / "week.html").write_text("<h1>Week</h1>")
        (team / "folders" / "results").symlink_to(base / "results")
        cls.team = team
        cls.catalog = Catalog(str(lib))
        cls.catalog.refresh()
        roots = Workspaces([("served", str(base / "served"))], catalog=cls.catalog)
        index = SearchIndex(roots)
        cls.index = index
        handler = bunko.make_handler(roots, index, server_name="t", local_only=True)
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

    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json", "X-Bunko-Request": "1"}
        conn.request(method, path, body=json.dumps(body) if body else None, headers=headers)
        response = conn.getresponse()
        data = json.loads(response.read() or b"{}")
        conn.close()
        return response.status, data

    def team_view(self):
        _, data = self.request("GET", "/__bunko/api/library")
        return data["workspaces"][0]

    def test_folders_and_sections(self):
        team = self.team_view()
        self.assertEqual(
            [(f["name"], f["path"], f["section"]) for f in team["folders"]],
            [
                ("reports", "_workspaces/team/folders/reports", None),
                ("results", "_workspaces/team/folders/results", "flask"),
            ],
        )
        self.assertFalse(team["has_documents"])  # only settings and folders/ in its own folder
        _, listing = self.request("GET", "/__bunko/api/list?path=_workspaces/team/documents")
        self.assertEqual(listing["entries"], [])
        _, listing = self.request("GET", "/__bunko/api/list?path=_workspaces/team/folders/reports")
        self.assertEqual([e["name"] for e in listing["entries"]], ["week.html"])

    def test_a_folder_reached_through_a_served_link_is_searched_once(self):
        _, found = self.request("GET", "/__bunko/api/search?q=run.csv")
        self.assertEqual(found["results"], ["served/results/run.csv"])
        _, found = self.request("GET", "/__bunko/api/search?q=week")
        self.assertEqual(
            found["results"],
            ["_workspaces/team/folders/reports/week.html"],
        )

    def test_the_page_makes_a_folder_a_section_and_back(self):
        record = self.team / "bunko.json"
        before = record.read_text()
        try:
            status, data = self.request(
                "POST",
                "/__bunko/api/library",
                {"op": "section", "workspace": "team", "folder": "reports", "icon": "docs"},
            )
            self.assertEqual(status, 200)
            sections = {f["name"]: f["section"] for f in data["workspaces"][0]["folders"]}
            self.assertEqual(sections, {"reports": "docs", "results": "flask"})
            self.request(
                "POST",
                "/__bunko/api/library",
                {"op": "section", "workspace": "team", "folder": "results", "icon": None},
            )
            self.assertEqual(
                json.loads(record.read_text())["sections"], {"gone": "chart", "reports": "docs"}
            )
            for bad in (
                {"op": "section", "workspace": "team", "folder": "nothing", "icon": "docs"},
                {"op": "section", "workspace": "team", "folder": "reports", "icon": "rocket"},
                {"op": "section", "workspace": "nobody", "folder": "reports", "icon": "docs"},
                {"op": "delete", "workspace": "team", "folder": "reports"},
            ):
                status, _ = self.request("POST", "/__bunko/api/library", bad)
                self.assertEqual(status, 400, bad)
        finally:
            record.write_text(before)
            self.catalog.refresh()

    def test_only_a_manager_changes_sections(self):
        handler = bunko.make_handler(self.catalog_roots(), self.index)
        server = bunko.Server(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
            body = {"op": "section", "workspace": "team", "folder": "reports", "icon": "docs"}
            conn.request(
                "POST",
                "/__bunko/api/library",
                body=json.dumps(body),
                headers={"Content-Type": "application/json", "X-Bunko-Request": "1"},
            )
            self.assertEqual(conn.getresponse().status, 403)
            conn.close()
        finally:
            server.shutdown()
            server.server_close()

    def catalog_roots(self):
        return Workspaces(
            [("served", str(pathlib.Path(self.team).parents[3] / "served"))], catalog=self.catalog
        )
