"""Workspaces on a running server: `bunko FOLDER` adds to it, `bunko remove` takes away, `bunko up` restarts.

These start real servers in subprocesses, with their own config and runtime folders.
Run with: python3 -m unittest discover -s tests
"""

import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

REPO = pathlib.Path(__file__).resolve().parent.parent


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Servers(unittest.TestCase):
    """Starts servers with their own config and runtime folders, and talks to them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(os.path.realpath(self.tmp.name))
        self.env = dict(
            os.environ,
            HOME=str(self.dir / "home"),
            XDG_CONFIG_HOME=str(self.dir / "config"),
            XDG_RUNTIME_DIR=str(self.dir / "run"),
            XDG_CACHE_HOME=str(self.dir / "cache"),
            PYTHONPATH=str(REPO),
        )
        self.env.pop("BUNKO_SERVER", None)
        for name in ("notes", "work", "scratch"):
            (self.dir / name).mkdir()
            (self.dir / name / "a.txt").write_text(name)
        self.servers = []

    def tearDown(self):
        for proc in self.servers:
            proc.terminate()
            proc.wait(timeout=10)
        self.tmp.cleanup()

    def bunko(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-m", "bunko", *args],
            cwd=cwd or self.dir,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def start(self, *args):
        port = free_port()
        proc = subprocess.Popen(
            [sys.executable, "-m", "bunko", str(port), *args],
            cwd=self.dir,
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.servers.append(proc)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/__bunko/api/config", timeout=1)
                return proc, port
            except urllib.error.HTTPError:
                return proc, port  # up, and asking who's there
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.05)
        raise self.failureException("server didn't start: " + proc.stderr.read())

    def names(self, port):
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/__bunko/api/config") as response:
            return [w["name"] for w in json.load(response)["workspaces"]]

    def status(self, port, path):
        request = urllib.request.Request(f"http://127.0.0.1:{port}{path}")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, ""
        except (urllib.error.URLError, ConnectionError):
            return 0, ""  # not listening yet

    def wait_for(self, check):
        for _ in range(60):
            if check():
                return True
            time.sleep(0.1)
        return False


class RunningServer(Servers):
    def test_bunko_in_another_folder_adds_it_to_the_running_server(self):
        _proc, port = self.start(str(self.dir / "notes"))
        added = self.bunko(cwd=self.dir / "work")
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(added.stdout.strip(), f"http://localhost:{port}/#/work")
        self.assertEqual(self.names(port), ["notes", "work"])
        self.assertEqual(self.status(port, "/work/a.txt"), (200, "work"))
        again = self.bunko(str(self.dir / "work"))  # already served: same link, no duplicate
        self.assertEqual(again.stdout.strip(), f"http://localhost:{port}/#/work")
        self.assertEqual(self.names(port), ["notes", "work"])
        listed = self.bunko("workspaces").stdout
        self.assertIn(f"running at http://localhost:{port}/", listed)
        self.assertIn(str(self.dir / "work"), listed)

    def test_remove_stops_serving_and_nothing_on_disk_changes(self):
        _proc, port = self.start(str(self.dir / "notes"), str(self.dir / "work"))
        removed = self.bunko("remove", "work")
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertTrue(self.wait_for(lambda: self.names(port) == ["notes"]))
        self.assertTrue((self.dir / "work" / "a.txt").exists())
        last = self.bunko("remove", "notes")
        self.assertNotEqual(last.returncode, 0)
        self.assertIn("only workspace", last.stderr)

    def test_temp_workspaces_go_when_the_server_stops_and_up_brings_back_the_rest(self):
        proc, port = self.start(str(self.dir / "notes"))
        self.bunko("--temp", str(self.dir / "scratch"))
        self.assertIn("scratch", self.names(port))
        self.assertIn("until it stops", self.bunko("workspaces").stdout)
        already = self.bunko("up")
        self.assertIn("already running", already.stdout)
        proc.terminate()
        proc.wait(timeout=10)
        saved = json.loads((self.dir / "config" / "bunko" / "workspaces.json").read_text())
        self.assertEqual([entry["name"] for entry in saved["workspaces"]], ["notes"])
        port2 = free_port()
        up = subprocess.Popen(
            [sys.executable, "-m", "bunko", "up", "-p", str(port2)],
            cwd=self.dir / "work",  # up adds nothing, wherever it runs
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.servers.append(up)
        self.assertTrue(self.wait_for(lambda: self.status(port2, "/notes/a.txt")[0] == 200))
        self.assertEqual(self.names(port2), ["notes"])

    def test_a_named_server_is_separate(self):
        _proc, port = self.start(str(self.dir / "notes"))
        _team, team_port = self.start("--server", "team", str(self.dir / "work"))
        self.assertEqual(self.names(port), ["notes"])
        self.assertEqual(self.names(team_port), ["work"])
        added = self.bunko("--server", "team", str(self.dir / "scratch"))
        self.assertEqual(added.stdout.strip(), f"http://localhost:{team_port}/#/scratch")
        self.assertEqual(self.names(port), ["notes"])
        self.assertTrue((self.dir / "config" / "bunko" / "servers" / "team.json").exists())

    def test_names_can_be_chosen_and_collide_safely(self):
        _proc, port = self.start(str(self.dir / "notes"))
        other = self.dir / "elsewhere" / "notes"
        other.mkdir(parents=True)
        self.assertEqual(
            self.bunko(str(other)).stdout.strip(), f"http://localhost:{port}/#/notes-2"
        )
        self.assertEqual(
            self.bunko("--name", "w", str(self.dir / "work")).stdout.strip(),
            f"http://localhost:{port}/#/w",
        )

    def test_an_older_running_server_is_explained(self):
        folder = self.dir / "run" / "bunko" / "servers"
        folder.mkdir(parents=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            record = {"pid": os.getpid(), "root": str(self.dir / "notes"), "hidden": False}
            record.update(bind="127.0.0.1", port=port, url=f"http://127.0.0.1:{port}/")
            (folder / f"{os.getpid()}.json").write_text(json.dumps(record))
            result = self.bunko(str(self.dir / "work"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("before workspaces", result.stderr)


class StopServingFromThePage(Servers):
    def post(self, port, body, headers=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/__bunko/api/workspaces",
            data=json.dumps(body).encode(),
            method="POST",
            headers={"Content-Type": "application/json", "X-Bunko-Request": "1", **(headers or {})},
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    def test_a_local_server_lets_the_page_stop_serving_a_workspace(self):
        _proc, port = self.start(str(self.dir / "notes"), str(self.dir / "work"))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/__bunko/api/config") as response:
            self.assertTrue(json.load(response)["manage"])
        status, data = self.post(port, {"op": "remove", "name": "work"})
        self.assertEqual((status, data["workspaces"]), (200, ["notes"]))
        self.assertEqual(self.names(port), ["notes"])
        self.assertTrue((self.dir / "work" / "a.txt").exists())
        listed = self.bunko("workspaces").stdout
        self.assertNotIn(str(self.dir / "work"), listed)
        self.assertEqual(
            self.post(port, {"op": "remove", "name": "notes"})[0], 400
        )  # the last one stays
        self.assertEqual(self.post(port, {"op": "remove", "name": "nope"})[0], 400)
        refused = self.post(port, {"op": "remove", "name": "notes"}, {"X-Bunko-Request": "0"})
        self.assertEqual(refused[0], 403)

    def test_behind_tailscale_only_the_owner_may(self):
        _proc, port = self.start(
            str(self.dir / "notes"),
            str(self.dir / "work"),
            "--allow-user",
            "me@example.com",
            "--allow-user",
            "you@example.com",
            "--owner",
            "me@example.com",
        )
        you = {"Tailscale-User-Login": "you@example.com"}
        self.assertEqual(self.post(port, {"op": "remove", "name": "work"}, you)[0], 403)
        me = {"Tailscale-User-Login": "ME@example.com"}
        self.assertEqual(self.post(port, {"op": "remove", "name": "work"}, me)[0], 200)
